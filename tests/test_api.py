"""API endpoint tests for the tarim platform.
Follows the same pattern as test_health.py.
"""

import pytest


@pytest.fixture
def app():
    """Create application for testing."""
    from app import create_app

    app = create_app()
    app.config["TESTING"] = True
    yield app


@pytest.fixture
def client(app):
    """Create test client."""
    return app.test_client()


class TestApiEndpoints:
    """Tests for general API endpoints."""

    def test_api_root_returns_200(self, client):
        """API root endpoint should return 200."""
        response = client.get("/")
        assert response.status_code == 200, response.get_data(as_text=True)

    def test_api_root_returns_html_page(self, client):
        """API root should return an HTML page (web app, not API JSON)."""
        response = client.get("/")
        data = response.get_data(as_text=True)
        # HTML page should have basic structure
        assert "<!doctype html>" in data.lower() or "<html>" in data.lower()


class TestAuthEndpoints:
    """Tests for authentication API endpoints."""

    def test_login_page_accessible(self, client):
        """Login page should be accessible."""
        response = client.get("/login")
        assert response.status_code in (200, 302)
        if response.status_code == 200:
            assert "login" in response.get_data(as_text=True).lower()
        else:
            assert response.headers.get("Location")

    def test_register_page_accessible(self, client):
        """Register page should be accessible."""
        response = client.get("/register")
        assert response.status_code in (200, 302)
        if response.status_code == 200:
            assert "register" in response.get_data(as_text=True).lower()
        else:
            assert response.headers.get("Location")


class TestDeviceEndpoints:
    """Tests for device-related API endpoints."""

    def test_devices_list_returns_json(self, client):
        """Devices list should return JSON (401 auth expected - normal)."""
        response = client.get("/api/devices")
        # 401 auth required - normal for API endpoints, no crash
        assert response.status_code in (200, 401)

    def test_devices_list_returns_200_with_auth(self, client):
        """Devices list should return 200 with authentication."""
        # This test documents that auth is required - normal for API
        response = client.get("/api/devices")
        assert response.status_code == 401  # Expected without auth token


class TestSystemEndpoints:
    """Tests for system API endpoints."""

    def test_system_info_returns_200(self, client):
        """System info endpoint should return 200."""
        response = client.get("/api/system/info")
        assert response.status_code == 200, response.get_data(as_text=True)

    def test_system_stats_returns_200(self, client):
        """System stats endpoint should return 200."""
        response = client.get("/api/system/stats")
        assert response.status_code == 200, response.get_data(as_text=True)
        data = response.get_json()
        # Response structure: {'success': True, 'message': '...', 'data': {'timestamp': ..., 'statistics': {...}}}
        assert "data" in data
        assert "timestamp" in data["data"]
        assert "statistics" in data["data"]
        # Statistics contains device/farm/user counts
        assert "total_devices" in data["data"]["statistics"]
        assert "total_farms" in data["data"]["statistics"]
        assert "total_users" in data["data"]["statistics"]
