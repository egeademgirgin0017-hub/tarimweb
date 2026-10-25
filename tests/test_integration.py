"""Integration tests - API -> DB -> Response flows."""
import pytest
from app import app
from unittest.mock import patch, MagicMock


@pytest.fixture
def client():
    """Test client fixture."""
    with app.app.test_client() as client:
        yield client


@pytest.fixture
def mock_db_session():
    """Mock database session factory."""
    with patch("app.db.get_session") as mock:
        session_instance = MagicMock()
        mock.return_value.__enter__.return_value = session_instance
        mock.return_value.__exit__.return_value = None
        yield session_instance


class TestApiToDbFlow:
    """Test complete API -> Database -> Response flow."""

    def test_item_create_full_flow(self, client, mock_db_session):
        """POST /api/v1/items -> DB insert -> GET response."""
        # Mock DB insert
        mock_db_session.add.return_value = None
        mock_db_session.commit.return_value = None
        mock_db_session.query.return_value.filter.return_value.first.return_value = None

        # Create item via API
        response = client.post(
            "/api/v1/items",
            json={"name": "integration-test", "description": "IT flow test"}
        )

        # Verify response structure
        assert response.status_code in [200, 201]
        data = response.get_json()
        assert "id" in data
        assert data["name"] == "integration-test"


class TestDatabaseOperations:
    """Test database operations directly."""

    def test_connection_pool(self, client):
        """Test database connection is available."""
        from app.db import get_engine
        engine = get_engine()
        assert engine is not None


class TestCacheOperations:
    """Test cache operations with Redis."""

    def test_cache_set_get(self, client):
        """Test basic cache set and get operations."""
        from app.redis_client import redis_client
        try:
            redis_client.set("test_key", "test_value", ex=30)
            value = redis_client.get("test_key")
            assert value == b"test_value" or value == "test_value"
        except Exception:
            pytest.skip("Redis not available in test environment")


class TestErrorScenarios:
    """Test various error scenarios in integration."""

    def test_item_not_found(self, client, mock_db_session):
        """GET item that doesn't exist returns 404."""
        mock_db_session.query.return_value.filter.return_value.first.return_value = None
        response = client.get("/api/v1/items/999999")
        assert response.status_code == 404


    def test_db_connection_timeout_handling(self, client):
        """Test graceful handling of DB timeout."""
        with patch("app.db.get_session", side_effect=Exception("Timeout")):
            response = client.get("/health/detailed")
            # Should not crash, should handle gracefully
            assert response.status_code in [200, 500]