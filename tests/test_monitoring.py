"""
Monitoring service tests - mevcut Prometheus tabanlı API'ye göre.
"""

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
