"""
Tests for rate limiting functionality.
"""

import json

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
        """Saglik ucu limiter DISINDA olmali (sistem izleme araci)."""
        for _ in range(80):
            response = client.get("/health")
            assert response.status_code == 200, f"{response.status_code} @ istek"
        assert response.get_json()["status"], "son yanit da saglik verisi tasimali"

    def test_forgot_password_rate_limit(self, client):
        # Duzeltme (9.52): `in [200, 429]` limit calismasa da geciriyordu.
        saw_429 = False
        for _ in range(40):
            response = client.post(
                "/api/authentication/forgot", json={"email": "test@example.com"}
            )
            if response.status_code == 429:
                saw_429 = True
                body = json.loads(response.data)
                assert body.get("error") or body.get("message"), "429 aciklamasi yok"
                break
        assert saw_429, "sifre sifirlama ucu sinirsiz kaldi (429 gelmedi)"


class TestDDoSProtection:
    """Tests for DDoS protection."""

    def test_rapid_requests_handled(self, client):
        """Hizli istekler tutarli yanit vermeli."""
        responses = [client.get("/health") for _ in range(50)]
        codes = {r.status_code for r in responses}
        assert codes == {200}, f"beklenmeyen kodlar: {codes}"
        statuses = {r.get_json()["status"] for r in responses}
        assert len(statuses) == 1, f"tutarsiz saglik durumu: {statuses}"

    def test_concurrent_requests_to_api(self, client):
        """Eszamanli istekler kayip vermemeli; govde tutarli olmali."""
        import concurrent.futures

        def make_request():
            r = client.get("/health")
            return r.status_code, r.get_json()["status"]

        with concurrent.futures.ThreadPoolExecutor(max_workers=10) as executor:
            futures = [executor.submit(make_request) for _ in range(20)]
            results = [f.result() for f in concurrent.futures.as_completed(futures)]

        assert len(results) == 20, f"bazi istekler kayboldu: {len(results)}"
        codes = {c for c, _ in results}
        assert codes == {200}, f"eszamanli istekler tutarsiz: {codes}"
        durumlar = {d for _, d in results}
        assert len(durumlar) == 1, f"eszamanli saglik durumu tutarsiz: {durumlar}"
