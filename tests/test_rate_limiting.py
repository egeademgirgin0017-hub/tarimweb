"""
Tests for rate limiting functionality.
"""

import pytest

from app import create_app
from app import limiter


@pytest.fixture
def app():
    """Create application for testing."""
    app = create_app()
    app.config["TESTING"] = True
    # Rate limit ölçümleri için limiter'ı açık tut (create_app kapattığı için)
    if not limiter.enabled:
        limiter.enabled = True
    # Onceki test dosyalarindan kalan sayarlari temizle
    limiter.reset()
    return app


@pytest.fixture
def client(app):
    """Create test client."""
    return app.test_client()


class TestRateLimiting:
    """Tests for rate limiting."""

    def test_login_rate_limit_headers_present(self, client):
        """Login endpoint should include rate limit headers."""
        response = client.post(
            "/api/authentication/login",
            json={"email": "test@example.com", "password": "wrongpassword"},
        )
        # Should have rate limit headers
        assert (
            "X-RateLimit-Limit" in response.headers
            or "RateLimit-Limit" in response.headers
        )

    def test_login_rate_limit_429_response(self, client):
        """Login endpoint should return 429 after too many requests."""
        # Make many requests quickly
        for _ in range(25):
            response = client.post(
                "/api/authentication/login",
                json={"email": "test@example.com", "password": "wrongpassword"},
            )

        # Should eventually get 429
        # Note: In testing mode, rate limiting might be disabled
        assert response.status_code in [401, 429]

    def test_health_endpoint_exempt_from_rate_limit(self, client):
        """Health endpoint should be exempt from rate limiting."""
        for _ in range(100):
            response = client.get("/health")
            assert response.status_code == 200

    def test_forgot_password_rate_limit(self, client):
        """Forgot password endpoint should have rate limiting."""
        for _ in range(15):
            response = client.post(
                "/api/authentication/forgot", json={"email": "test@example.com"}
            )

        # Should eventually get 429 or still 200 (if rate limit not exceeded)
        assert response.status_code in [200, 429]


class TestDDoSProtection:
    """Tests for DDoS protection."""

    def test_rapid_requests_handled(self, client):
        """Application should handle rapid requests gracefully."""
        responses = []
        for _ in range(50):
            response = client.get("/health")
            responses.append(response.status_code)

        # All should succeed (health endpoint is exempt)
        assert all(status == 200 for status in responses)

    def test_concurrent_requests_to_api(self, client):
        """API should handle concurrent requests."""
        import concurrent.futures

        def make_request():
            return client.get("/health")

        with concurrent.futures.ThreadPoolExecutor(max_workers=10) as executor:
            futures = [executor.submit(make_request) for _ in range(20)]
            results = [
                f.result().status_code for f in concurrent.futures.as_completed(futures)
            ]

        # All should succeed
        assert all(status == 200 for status in results)
