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
