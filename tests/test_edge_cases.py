"""Edge case and boundary value tests.

Item endpoints are authenticated (Round 9 hardening), so every request carries
a real bearer token. Concurrency uses one Flask test client per thread because
a single test client is not thread-safe and caused app-context teardown errors.
"""

import concurrent.futures

from tests.conftest import auth_headers
from tests.conftest import register_and_login


class TestEmptyInputs:
    """Test handling of empty inputs."""

    def test_empty_string_field(self, client):
        """Endpoint should handle empty strings gracefully."""
        token = register_and_login(client)
        response = client.post(
            "/api/v1/items",
            json={"name": ""},
            headers=auth_headers(token),
        )
        # Should return 422 validation error, not 500 crash
        assert response.status_code in [400, 422, 200]  # Not 500
        assert isinstance(response.get_json(), dict)

    def test_none_payload(self, client):
        """POST with None payload."""
        token = register_and_login(client)
        response = client.post(
            "/api/v1/items",
            json=None,
            headers=auth_headers(token),
        )
        assert response.status_code in [400, 422, 404]


class TestSpecialCharacters:
    """Test special characters in inputs."""

    def test_sql_special_chars(self, client):
        """Special chars should not cause SQL injection issues."""
        token = register_and_login(client)
        response = client.post(
            "/api/v1/items",
            json={"name": "O'Reilly; DROP TABLE items;--"},
            headers=auth_headers(token),
        )
        # Should not crash, should validate properly
        assert response.status_code != 500  # No server crash

    def test_unicode_handling(self, client):
        """Unicode characters in names."""
        token = register_and_login(client)
        response = client.post(
            "/api/v1/items",
            json={"name": "Тест кейс 日本語 العربية"},
            headers=auth_headers(token),
        )
        assert response.status_code != 500


class TestLargeInputs:
    """Test handling of large inputs."""

    def test_very_long_name(self, client):
        """Very long item name should be handled."""
        token = register_and_login(client)
        long_name = "A" * 10000
        response = client.post(
            "/api/v1/items",
            json={"name": long_name},
            headers=auth_headers(token),
        )
        # Should either accept or reject gracefully, not crash
        assert response.status_code != 500


class TestConcurrentRequests:
    """Test handling of concurrent requests."""

    def test_concurrent_item_creation(self, app, client):
        """Multiple concurrent item creation requests get unique IDs."""
        token = register_and_login(client)
        headers = auth_headers(token)

        def create_item(idx):
            thread_client = app.test_client()
            return thread_client.post(
                "/api/v1/items",
                json={"name": f"concurrent-{idx}"},
                headers=headers,
            )

        with concurrent.futures.ThreadPoolExecutor(max_workers=10) as executor:
            results = list(executor.map(create_item, range(10)))

        for result in results:
            assert result.status_code == 201, result.get_data(as_text=True)

        ids = [result.get_json()["item"]["id"] for result in results]
        names = [result.get_json()["item"]["name"] for result in results]
        assert len(set(ids)) == 10
        assert len(set(names)) == 10


class TestTimeboundaryConditions:
    """Test time-related boundary conditions."""

    def test_future_dates(self, client):
        """Future dates should be handled."""
        token = register_and_login(client)
        response = client.post(
            "/api/v1/items",
            json={"expires_at": "2099-12-31T23:59:59Z"},
            headers=auth_headers(token),
        )
        assert response.status_code != 500

    def test_past_dates(self, client):
        """Past dates should be handled."""
        token = register_and_login(client)
        response = client.post(
            "/api/v1/items",
            json={"expires_at": "2000-01-01T00:00:00Z"},
            headers=auth_headers(token),
        )
        assert response.status_code != 500
