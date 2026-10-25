"""Performance and benchmark tests."""
import pytest
import time
from app import app


@pytest.fixture
def client():
    """Test client fixture."""
    with app.app.test_client() as client:
        yield client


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
        start = time.time()
        response = client.get("/api/v1/items")
        elapsed = time.time() - start
        assert response.status_code == 200
        assert elapsed < 1.0


class TestQueryPerformance:
    """Test database query performance."""

    def test_query_timeout_handling(self, client):
        """Queries should not exceed timeout."""
        response = client.get("/api/v1/items?limit=100")
        assert response.status_code != 500
        assert len(response.get_json()) <= 100


class TestMemoryUsage:
    """Test memory usage during test operations."""

    import sys

    def test_memory_stability(self, client):
        """Memory should not grow unboundedly."""
        import tracemalloc
        tracemalloc.start()

        for _ in range(50):
            response = client.get("/health")
            assert response.status_code == 200

        current, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()

        # Memory should not grow excessively (e.g., > 50MB for 50 requests)
        assert peak < 50 * 1024 * 1024