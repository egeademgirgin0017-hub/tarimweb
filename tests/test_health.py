"""
Tests for health check and monitoring endpoints.
"""

import pytest

from app import create_app


@pytest.fixture
def app():
    """Create application for testing."""
    app = create_app()
    app.config["TESTING"] = True
    yield app


@pytest.fixture
def client(app):
    """Create test client."""
    return app.test_client()


class TestHealthEndpoint:
    """Tests for /health endpoint."""

    def test_health_check_returns_200(self, client):
        """Sağlık ucu servis durumunu GERÇEKTEN bildirmeli."""
        response = client.get("/health")
        assert response.status_code == 200, response.get_data(as_text=True)
        body = response.get_json()
        assert body["status"] in ("healthy", "degraded"), body
        assert body["mongo"]["status"] in ("healthy", "down"), body
        assert body["redis"]["status"] in ("healthy", "down"), body
        assert isinstance(body["websocket"], bool), body

    def test_health_check_returns_json(self, client):
        """Health check should return JSON response."""
        response = client.get("/health")
        data = response.get_json()
        assert data is not None
        assert "status" in data

    def test_health_check_includes_mongo_status(self, client):
        """Health check should include MongoDB status."""
        response = client.get("/health")
        data = response.get_json()
        assert "mongo" in data

    def test_health_check_includes_redis_status(self, client):
        """Health check should include Redis status."""
        response = client.get("/health")
        data = response.get_json()
        assert "redis" in data


class TestMonitoringEndpoints:
    """Tests for monitoring endpoints."""

    def test_health_endpoint_no_rate_limit(self, client):
        """Sağlık ucu limiter DIŞINDA olmalı (sistem izleme aracı)."""
        for _ in range(60):
            response = client.get("/health")
            assert response.status_code == 200, f"{response.status_code} @ istek"
        assert response.get_json()["status"], "son yanıt da sağlık verisi taşımalı"

    def test_monitoring_health_public(self, client):
        """Public health endpoint should be accessible."""
        response = client.get("/api/monitoring/health")
        assert response.status_code == 200
        data = response.get_json()
        assert data["status"] == "ok"


class TestSecurityHeaders:
    """Tests for security headers."""

    def test_x_content_type_options(self, client):
        """Response should include X-Content-Type-Options header."""
        response = client.get("/health")
        assert response.headers.get("X-Content-Type-Options") == "nosniff"

    def test_x_frame_options(self, client):
        """Response should include X-Frame-Options header."""
        response = client.get("/health")
        assert response.headers.get("X-Frame-Options") == "DENY"

    def test_referrer_policy(self, client):
        """Response should include Referrer-Policy header."""
        response = client.get("/health")
        assert response.headers.get("Referrer-Policy") == "no-referrer"


class TestHealthFailurePaths:
    """/health hata ve bozulma dalları (mongo unhealthy / redis degraded)."""

    def test_health_critical_when_mongo_unhealthy(self, client, monkeypatch):
        """Mongo ping hatası (PyMongoError) → overall=critical, mongo=unhealthy."""
        from pymongo.errors import PyMongoError

        from app.database import db_instance

        monkeypatch.setattr(
            db_instance,
            "command",
            lambda *a, **k: (_ for _ in ()).throw(PyMongoError("down")),
        )

        response = client.get("/health")
        body = response.get_json()
        assert response.status_code == 200
        assert body["mongo"]["status"] == "unhealthy"
        assert "down" in body["mongo"]["error"]
        assert body["status"] == "critical"

    def test_health_degraded_when_redis_down(self, client, monkeypatch):
        """Mongo sağlıklı ama Redis yoksa overall=degraded."""
        from app.services.monitoring import HealthChecker

        monkeypatch.setattr(
            HealthChecker,
            "check_redis",
            staticmethod(lambda: {"status": "down"}),
        )

        response = client.get("/health")
        body = response.get_json()
        assert response.status_code == 200
        assert body["redis"]["status"] == "down"
        assert body["status"] == "degraded"

    def test_health_healthy_when_all_ok(self, client, monkeypatch):
        """Mongo + Redis sağlıklıysa overall=healthy."""
        from app.services.monitoring import HealthChecker

        monkeypatch.setattr(
            HealthChecker,
            "check_redis",
            staticmethod(lambda: {"status": "healthy"}),
        )

        response = client.get("/health")
        body = response.get_json()
        assert body["status"] == "healthy"


class TestHealthDetailedEndpoint:
    """/health/detailed endpoint (uptime + cache durumu dahil)."""

    def test_health_detailed_returns_200_and_full_payload(self, client, monkeypatch):
        """Detaylı sağlık; full_check çıktısı + cache + uptime_seconds eklenir."""
        from app.services.monitoring import HealthChecker

        monkeypatch.setattr(
            HealthChecker,
            "full_check",
            staticmethod(lambda: {"status": "ok", "services": {}}),
        )

        response = client.get("/health/detailed")
        body = response.get_json()
        assert response.status_code == 200
        assert body["status"] == "ok"
        assert body["services"] == {}
        assert body["cache"]["status"] in ("healthy", "disabled")
        assert isinstance(body["uptime_seconds"], (int, float))
        assert body["uptime_seconds"] >= 0

    def test_health_detailed_reports_cache_disabled(self, client, monkeypatch):
        """Cache kapalıysa cache.status='disabled'."""
        from app.services.cache import cache
        from app.services.monitoring import HealthChecker

        monkeypatch.setattr(
            HealthChecker, "full_check", staticmethod(lambda: {"status": "ok"})
        )
        monkeypatch.setattr(cache, "_enabled", False)

        response = client.get("/health/detailed")
        body = response.get_json()
        assert body["cache"]["status"] == "disabled"

    def test_health_detailed_reports_cache_healthy(self, client, monkeypatch):
        """Cache açıksa cache.status='healthy'."""
        from app.services.cache import cache
        from app.services.monitoring import HealthChecker

        monkeypatch.setattr(
            HealthChecker, "full_check", staticmethod(lambda: {"status": "ok"})
        )
        monkeypatch.setattr(cache, "_enabled", True)

        response = client.get("/health/detailed")
        body = response.get_json()
        assert body["cache"]["status"] == "healthy"

    def test_health_detailed_no_rate_limit(self, client, monkeypatch):
        """/health/detailed de limiter dışındalı."""
        from app.services.monitoring import HealthChecker

        monkeypatch.setattr(
            HealthChecker, "full_check", staticmethod(lambda: {"status": "ok"})
        )

        for _ in range(60):
            response = client.get("/health/detailed")
            assert response.status_code == 200
        # Yalnız kod değil gövde de doğrulanır: limiter döngüsü yanıtı
        # bozmadan (full_check + uptime) ulaştırır.
        body = response.get_json()
        assert body["status"] == "ok"
        assert "uptime_seconds" in body
