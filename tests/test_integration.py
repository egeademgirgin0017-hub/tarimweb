"""Integration tests - API -> DB -> Response flows (real architecture).

Earlier versions mocked SQLAlchemy (``app.db.get_session`` / ``app.redis_client``)
which no longer exists: the app uses MongoDB via ``app.database.db_instance``
and the Redis cache via ``app.services.cache.cache``. These tests exercise the
real integrations instead of a dropped ORM contract.
"""

import uuid

from bson import ObjectId
from pymongo.errors import ConnectionFailure

from app.database import db
from app.database import db_instance
from app.services.cache import cache
from tests.conftest import auth_headers
from tests.conftest import register_and_login


class TestApiToDbFlow:
    """Test complete API -> storage -> Response flow."""

    def test_item_create_full_flow(self, client):
        """POST /api/v1/items -> stored -> visible in GET list."""
        token = register_and_login(client)
        name = f"integration-{uuid.uuid4().hex[:8]}"

        created = client.post(
            "/api/v1/items", json={"name": name}, headers=auth_headers(token)
        )
        assert created.status_code == 201
        body = created.get_json()
        assert body["success"] is True
        assert body["item"]["name"] == name
        assert isinstance(body["item"]["id"], int)

        listed = client.get("/api/v1/items", headers=auth_headers(token))
        assert listed.status_code == 200
        payload = listed.get_json()
        assert any(item["name"] == name for item in payload["items"])


class TestDatabaseOperations:
    """Test database operations directly."""

    def test_connection_pool(self, client):
        """MongoDB client/database are initialized and reachable."""
        assert db_instance.client is not None
        assert db_instance.db is not None
        assert db_instance.command("ping").get("ok") == 1
        assert db.farms is not None


class TestCacheOperations:
    """Test cache operations with Redis."""

    def test_cache_set_get(self, client):
        """Basic namespaced cache round-trip."""
        key = f"{cache.namespace}:integration:{uuid.uuid4().hex}"
        try:
            assert cache.set(key, {"value": 42}, ttl=30) is True
            assert cache.get(key) == {"value": 42}
        finally:
            cache.delete(key)


class TestErrorScenarios:
    """Test various error scenarios in integration."""

    def test_item_not_found(self, client):
        """GET a missing farm returns 404 (authenticated, real route)."""
        token = register_and_login(client)
        missing_id = str(ObjectId())
        response = client.get(
            f"/api/farms/{missing_id}", headers=auth_headers(token)
        )
        assert response.status_code == 404

    def test_db_connection_timeout_handling(self, client, monkeypatch):
        """DB timeout must degrade health, not crash the endpoint."""
        def _timeout(*_args, **_kwargs):
            raise ConnectionFailure("Timeout")

        monkeypatch.setattr(db_instance, "command", _timeout)
        response = client.get("/health")
        assert response.status_code == 200
        body = response.get_json()
        assert body["mongo"]["status"] == "unhealthy"
        assert body["status"] == "critical"
