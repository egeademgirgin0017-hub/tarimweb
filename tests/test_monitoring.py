"""
Monitoring service tests - mevcut Prometheus tabanlı API'ye göre.
"""

from datetime import datetime
from unittest.mock import MagicMock
from unittest.mock import patch

from pymongo.errors import PyMongoError
from redis.exceptions import RedisError

from app.services.monitoring import HealthChecker
from app.services.monitoring import MetricsService


class TestMetricsService:
    """Test metrics service"""

    def test_initialization(self):
        service = MetricsService()
        assert service._enabled is False
        assert isinstance(service._counters, dict)
        assert isinstance(service._gauges, dict)

    def test_increment_disabled(self):
        """Devre dışıyken increment **hiçbir sayaç oluşturmamalı**.

        Önce yalnız çağrılıyordu, hiçbir şey ölçülmüyordu — "hata vermedi"
        yeşili, oysa doğrulanacak davranış "sayaç YOK".
        """
        service = MetricsService()
        service._counters["http_requests_total"] = MagicMock()
        service.increment(
            "http_requests_total", {"method": "GET", "endpoint": "/", "status": "200"}
        )
        service._counters["http_requests_total"].inc.assert_not_called()

    def test_increment_enabled(self):
        service = MetricsService()
        service._enabled = True
        mock_counter = MagicMock()
        service._counters["http_requests_total"] = mock_counter

        service.increment(
            "http_requests_total",
            {"method": "GET", "endpoint": "/", "status": "200"},
            value=2,
        )
        mock_counter.labels.assert_called_once_with(
            method="GET", endpoint="/", status="200"
        )

    def test_increment_unknown_metric(self):
        """Bilinmeyen metrik **hata fırlatmamalı** ve hiçbir şeye dokunmamalı.

        Önce yalnız çağrılıyordu — istisna atılmadığı doğrulanmıyordu.
        """
        service = MetricsService()
        service._enabled = True
        service.increment("unknown_metric", {})  # istisna atmamalı
        # Bilinmeyen metrik için sayaç YARATILMAMALI (sessizce büyümemeli)
        assert "unknown_metric" not in service._counters

    def test_track_db_query_returns_timer(self):
        service = MetricsService()
        with service.track_db_query("sensors", "find") as timer:
            pass
        assert timer.start is not None


class TestHealthChecker:
    """Test health checker"""

    def test_check_redis_healthy(self):
        from flask import Flask

        mock_redis = MagicMock()
        mock_redis.ping.return_value = True
        mock_redis.info.return_value = {
            "redis_version": "7.0",
            "used_memory_human": "1.5M",
        }

        app = Flask("test")
        app.config["REDIS_URL"] = "redis://localhost:6379/0"

        with app.app_context(), patch("redis.from_url", return_value=mock_redis):
            result = HealthChecker.check_redis()
            assert result["status"] == "healthy"
            assert result["version"] == "7.0"

    def test_check_redis_unhealthy(self):
        from flask import Flask

        app = Flask("test")
        app.config["REDIS_URL"] = "redis://localhost:6379/0"

        with (
            app.app_context(),
            patch("redis.from_url", side_effect=RedisError("Connection refused")),
        ):
            result = HealthChecker.check_redis()
            assert result["status"] == "unhealthy"

    def test_check_mongodb_healthy(self):
        mock_db = MagicMock()
        mock_db.command.side_effect = [
            {"ok": 1},
            {"connections": {"current": 5}, "uptime": 100},
        ]

        with patch("app.database.db_instance", mock_db):
            result = HealthChecker.check_mongodb()
            assert result["status"] == "healthy"
            assert "latency_ms" in result

    def test_check_mongodb_unhealthy(self):
        mock_db = MagicMock()
        mock_db.command.side_effect = PyMongoError("Connection refused")

        with patch("app.database.db_instance", mock_db):
            result = HealthChecker.check_mongodb()
            assert result["status"] == "unhealthy"

    def test_full_check_contains_all(self):
        with (
            patch.object(
                HealthChecker, "check_redis", return_value={"status": "healthy"}
            ),
            patch.object(
                HealthChecker, "check_mongodb", return_value={"status": "healthy"}
            ),
        ):
            result = HealthChecker.full_check()
            assert "redis" in result
            assert "mongodb" in result
            assert "timestamp" in result


class TestConnectionMonitorTransmissionMetrics:
    """§18 gönderim sağlığı metrikleri (app/monitoring/connection_monitor.py).

    `transmission_metrics`, kalıcı kuyruğun (`local_buffer`) kendi durumlarından
    türetilir; sahte DB ile çalışır (gerçek MongoDB gerektirmez).
    """

    @patch("app.monitoring.connection_monitor.db")
    def test_transmission_metrics_from_queue_states(self, mock_db):
        from app.monitoring.connection_monitor import ConnectionMonitor

        mock_db.local_buffer.aggregate.return_value = [
            {"_id": "acknowledged", "count": 3},
            {"_id": "dead_letter", "count": 1},
            {"_id": "retry_wait", "count": 2},
            {"_id": "in_flight", "count": 1},
        ]
        mock_db.devices.find_one.return_value = {"profile_id": "p1", "status": "active"}
        mock_db.critical_events.count_documents.return_value = 0
        mock_db.local_buffer.count_documents.return_value = 5  # retried
        mock_db.local_buffer.find_one.return_value = None  # bekleyen mesaj yok

        monitor = ConnectionMonitor()
        status = monitor.get_status("dev-1")

        metrics = status["transmission_metrics"]
        assert metrics["successful"] == 3
        assert metrics["failed"] == 1
        assert metrics["pending_retry"] == 2
        assert metrics["in_flight"] == 1
        assert metrics["retried"] == 5
        # Bekleyen mesaj yok -> yaş None.
        assert metrics["oldest_pending_age_seconds"] is None

    @patch("app.monitoring.connection_monitor.db")
    def test_oldest_pending_age_computed(self, mock_db):
        from datetime import timedelta

        from app.monitoring.connection_monitor import ConnectionMonitor

        mock_db.local_buffer.aggregate.return_value = [{"_id": "pending", "count": 1}]
        mock_db.devices.find_one.return_value = {"profile_id": "p1", "status": "active"}
        mock_db.critical_events.count_documents.return_value = 0
        mock_db.local_buffer.count_documents.return_value = 0
        # 30 saniye önce oluşturulmuş bekleyen mesaj.
        mock_db.local_buffer.find_one.return_value = {
            "created_at": datetime.utcnow() - timedelta(seconds=30)
        }

        monitor = ConnectionMonitor()
        status = monitor.get_status("dev-1")
        age = status["transmission_metrics"]["oldest_pending_age_seconds"]
        assert age is not None
        assert 25 <= age <= 35  # tolerans

    @patch("app.monitoring.connection_monitor.db")
    def test_transmission_metrics_present_in_report(self, mock_db):
        from app.monitoring.connection_monitor import ConnectionMonitor

        mock_db.local_buffer.aggregate.return_value = [{"_id": "pending", "count": 0}]
        mock_db.devices.find_one.return_value = {
            "profile_id": "p1",
            "status": "active",
            "communication_method": "wifi",
        }
        mock_db.critical_events.count_documents.return_value = 0
        mock_db.local_buffer.count_documents.return_value = 0
        mock_db.local_buffer.find_one.return_value = None

        monitor = ConnectionMonitor()
        status = monitor.get_status("dev-1")
        assert "transmission_metrics" in status
