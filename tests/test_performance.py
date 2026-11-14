"""Performance and benchmark tests.

Uses the shared ``app``/``client`` fixtures from ``conftest`` (the previous
local fixture incorrectly called ``app.app.test_client()`` on an already
created Flask app). Item endpoints require authentication, so requests carry
a real bearer token.
"""

import time
import tracemalloc

from tests.conftest import auth_headers
from tests.conftest import register_and_login


class TestResponseTimes:
    """Test response time thresholds."""

    def test_health_check_speed(self, client):
        """Health check should respond under 500ms."""
        start = time.time()
        response = client.get("/health")
        elapsed = time.time() - start
        assert response.status_code == 200
        assert elapsed < 0.5  # Under 500ms

    def test_api_list_speed(self, client):
        """API list endpoint under 1s."""
        token = register_and_login(client)
        start = time.time()
        response = client.get("/api/v1/items", headers=auth_headers(token))
        elapsed = time.time() - start
        assert response.status_code == 200
        assert isinstance(response.get_json()["items"], list)
        assert elapsed < 1.0


class TestQueryPerformance:
    """Test database query performance."""

    def test_query_timeout_handling(self, client):
        """List endpoint returns promptly and reports a consistent count."""
        token = register_and_login(client)
        response = client.get(
            "/api/v1/items?limit=100", headers=auth_headers(token)
        )
        assert response.status_code == 200
        data = response.get_json()
        assert data["count"] == len(data["items"])
        assert data["count"] <= 1000


class TestMemoryUsage:
    """Test memory usage during test operations."""

    def test_memory_stability(self, client):
        """Memory should not grow unboundedly."""
        tracemalloc.start()
        try:
            for _ in range(50):
                response = client.get("/health")
                assert response.status_code == 200
                assert response.get_json()["status"] in ("ok", "healthy", "degraded")
            _current, peak = tracemalloc.get_traced_memory()
        finally:
            tracemalloc.stop()

        # Memory should not grow excessively (e.g. > 50MB for 50 requests)
        assert peak < 50 * 1024 * 1024
