"""System and info endpoint tests.

:module: tests.test_system

Tests for :file:`app/api/system.py` endpoints, particularly
:func:`~app.api.system.system_info` and related health checks.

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


class TestSystemInfo:
    """Tests for ``/api/system/info`` endpoint."""

    def test_system_info_returns_200(self, client):
        """System info should be publicly accessible and return JSON."""
        response = client.get("/api/system/info")
        assert response.status_code == 200, response.get_data(as_text=True)
        data = response.get_json()
        assert data is not None
        assert "data" in data
        assert "name" in data["data"]
        assert "version" in data["data"]
        assert "python_version" in data["data"]

    def test_system_info_returns_json(self, client):
        """System info must return a JSON response with required fields."""
        response = client.get("/api/system/info")
        data = response.get_json()
        assert data is not None
        assert "data" in data
        assert "name" in data["data"]
        assert "version" in data["data"]
        assert isinstance(data["data"]["python_version"], str)

    def test_system_info_includes_endpoints(self, client):
        """System info should list available API endpoints."""
        response = client.get("/api/system/info")
        data = response.get_json()
        assert data is not None
        assert "data" in data
        endpoints = data["data"]["endpoints"]
        assert "health" in endpoints
        assert "docs" in endpoints
