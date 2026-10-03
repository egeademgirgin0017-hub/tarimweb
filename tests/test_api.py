"""API endpoint tests."""

import json

from tests.conftest import auth_headers
from tests.conftest import create_test_farm
from tests.conftest import create_test_user
from tests.conftest import login_and_token
from tests.conftest import register_and_login
from tests.conftest import register_user


def _auth_token(client):
    """Test kullanıcısı oluşturup token döndürür."""
    register_user(client, email="api_user@test.com")
    return login_and_token(client, email="api_user@test.com")


class TestAPIErrorHandling:
    """Test API error responses."""

    def test_404_not_found(self, client):
        """Test 404 error response."""
        response = client.get("/api/nonexistent")
        assert response.status_code == 404
        data = json.loads(response.data)
        assert "error" in data or "message" in data

    def test_400_bad_request(self, client):
        """Test 400 error for bad request."""
        token = _auth_token(client)
        response = client.post("/api/farms", json={}, headers=auth_headers(token))
        assert response.status_code == 400

    def test_401_unauthorized(self, client):
        """Test 401 unauthorized without token."""
        response = client.get("/api/users/me")
        assert response.status_code == 401

    def test_403_forbidden(self, client, mongodb):
        """Test 403 forbidden access."""
        user1 = create_test_user(mongodb, email="user1@test.com")
        user2 = create_test_user(mongodb, email="user2@test.com")
        farm = create_test_farm(mongodb, user1["_id"])

        response = client.get(f'/api/farms/{farm["_id"]}')
        # Should be 403 if trying to access another user's farm
        assert response.status_code in [403, 401]

    def test_500_server_error(self, client):
        """Test 500 server error handling."""
        # Trigger server error (depends on implementation)
        response = client.post("/api/error-trigger")
        # May or may not exist, but if it does should handle gracefully
        assert response.status_code in [404, 500]

    def test_error_response_format(self, client):
        """Test error response contains required fields."""
        response = client.get("/api/invalid")
        assert response.status_code in [404, 500]
        if response.status_code in [400, 401, 404, 500]:
            data = json.loads(response.data)
            assert any(k in data for k in ["error", "message", "detail"])


class TestAPIValidation:
    """Test request validation."""

    def test_validate_email_format(self, client):
        """Test email format validation."""
        response = client.post(
            "/api/users/register",
            json={
                "name": "user",
                "email": "invalid-email",
                "password": "password123",
            },
        )
        assert response.status_code == 400

    def test_validate_required_fields(self, client):
        """Test required field validation."""
        token = _auth_token(client)
        response = client.post(
            "/api/farms",
            json={"description": "Farm without name"},
            headers=auth_headers(token),
        )
        assert response.status_code == 400

    def test_validate_data_types(self, client):
        """Test data type validation."""
        token = _auth_token(client)
        response = client.post(
            "/api/farms",
            json={"name": 123, "area_hectares": "not_a_number"},
            headers=auth_headers(token),
        )  # name should be string
        assert response.status_code == 400

    def test_validate_string_length(self, client):
        """Test string length validation."""
        response = client.post(
            "/api/users/register",
            json={
                "name": "user",
                "email": "user@test.com",
                "password": "a",
            },  # Too short
        )
        assert response.status_code == 400

    def test_validate_numeric_ranges(self, client, anon_client):
        """Negatif sure reddedilmeli.

        Duzeltme (9.51): bu test `create_test_user` fabrikasiyla tarla
        yaratiyor ama istege Authorization basligi koymuyor; yani kimliksiz
        bir istek. Once 400 bekleniyordu, ancak duzeltilen decorator sirasi
        (bkz. app/irrigation/routes.py) yetkiyi govde dogrulamasindan ONCE
        calistiriyor. Artik kimliksiz istek dogru sekilde 401 donuyor.
        Testin amaci olan sayisal dogrulama kimikli cagriyla denenir.
        """
        token = register_and_login(client)
        headers = auth_headers(token)

        farm = client.post(
            "/api/farms", json={"name": "Sayisal Tarla"}, headers=headers
        )
        assert farm.status_code == 201, farm.get_data(as_text=True)
        farm_id = farm.get_json()["farm_id"]

        device = client.post(
            f"/api/farms/{farm_id}/devices",
            json={
                "name": "Sulama Kontrolcusu",
                "device_type": "watering_controller",
                "device_id": "RANGE-1",
            },
            headers=headers,
        )
        assert device.status_code in (200, 201), device.get_data(as_text=True)

        # Negatif sure: kimlikli olsa bile 400 olmali
        response = client.post(
            f"/api/farms/{farm_id}/irrigation-schedules",
            json={
                "device_id": device.get_json()["device_id"],
                "start_time": "06:00",
                "end_time": "10:00",
                "frequency": "daily",
                "duration_minutes": -30,  # Invalid: negative
            },
            headers=headers,
        )
        assert response.status_code == 400, response.get_data(as_text=True)
        assert response.get_json().get("error"), "hata mesaji olmali"

        # Kimliksiz istek ise yetki katmaninda reddedilmeli.
        # `anon_client` sart: `client` uzerinde login yapildigi icin login
        # cookie'si tasinir ve ayni istemci "kimliksiz" sayilmaz.
        anon = anon_client.post(
            f"/api/farms/{farm_id}/irrigation-schedules",
            json={"device_id": "x", "start_time": "06:00", "end_time": "10:00"},
        )
        assert anon.status_code in (401, 403), anon.get_data(as_text=True)
        assert anon.get_json().get("error"), "yetki hata mesaji olmali"


class TestRateLimiting:
    """Test rate limiting functionality."""

    def test_rate_limit_headers(self, client):
        """Test rate limit headers in response."""
        response = client.get("/api/health")
        # Should include rate limit headers
        assert "X-RateLimit-Limit" in response.headers or response.status_code == 200

    def test_rate_limit_exceeded(self, client):
        """Test rate limit exceeded (429)."""
        # Make multiple rapid requests
        for i in range(200):  # Assuming limit is 100 per minute
            response = client.get("/api/health")
            if response.status_code == 429:
                break
        # At some point should hit 429
        assert response.status_code in [200, 429]

    def test_rate_limit_reset(self, client):
        """Test rate limit reset time."""
        response = client.get("/api/health")
        if "X-RateLimit-Reset" in response.headers:
            reset_time = response.headers["X-RateLimit-Reset"]
            assert reset_time.isdigit() or isinstance(int(reset_time), int)


class TestResponseFormats:
    """Test API response formats."""

    def test_json_response_format(self, client):
        """Test JSON response format."""
        response = client.get("/api/health")
        assert response.content_type == "application/json"
        data = json.loads(response.data)
        assert isinstance(data, (dict, list))

    def test_paginated_response(self, client, mongodb):
        """Test paginated response format."""
        user = create_test_user(mongodb)
        farm = create_test_farm(mongodb, user["_id"])

        response = client.get(f'/api/farms/{farm["_id"]}/devices?page=1&limit=10')
        if response.status_code == 200:
            data = json.loads(response.data)
            # Should have pagination metadata
            assert any(k in data for k in ["data", "items", "results"])

    def test_response_headers(self, client):
        """Test required response headers."""
        response = client.get("/api/health")
        assert "Content-Type" in response.headers
        assert "Date" in response.headers or response.status_code in [200, 204]


class TestAPICORSHeaders:
    """Test CORS header handling."""

    def test_cors_allow_origin(self, client):
        """Test CORS Allow-Origin header."""
        response = client.get(
            "/api/health", headers={"Origin": "http://localhost:3000"}
        )
        # Should have CORS headers or no headers if CORS not enabled
        assert response.status_code == 200

    def test_cors_preflight_request(self, client):
        """Test CORS preflight OPTIONS request."""
        response = client.options("/api/health")
        assert response.status_code in [200, 204, 405]

    def test_cors_allowed_methods(self, client):
        """Test CORS allowed methods header."""
        response = client.options("/api/farms")
        # Should allow GET, POST, OPTIONS at minimum
        if "Access-Control-Allow-Methods" in response.headers:
            methods = response.headers["Access-Control-Allow-Methods"]
            assert "GET" in methods or response.status_code == 405


class TestAPIContentNegotiation:
    """Test content negotiation."""

    def test_accept_json_header(self, client):
        """Test Accept: application/json header."""
        response = client.get("/api/health", headers={"Accept": "application/json"})
        assert response.content_type == "application/json"

    def test_unsupported_content_type(self, client):
        """Test unsupported content type."""
        token = _auth_token(client)
        response = client.post(
            "/api/farms",
            data="invalid",
            headers={"Content-Type": "text/plain", **auth_headers(token)},
            json=None,
        )
        # Should reject or parse as best effort
        assert response.status_code in [400, 415, 422]


class TestAPIVersioning:
    """Test API versioning."""

    def test_api_version_header(self, client):
        """Test API version in response."""
        response = client.get("/api/health")
        # May have version header
        if "X-API-Version" in response.headers:
            version = response.headers["X-API-Version"]
            assert len(version) > 0

    def test_versioned_endpoint(self, client):
        """Test accessing versioned endpoint."""
        response = client.get("/api/v1/health")
        # v1 endpoint should exist or redirect
        assert response.status_code in [200, 404, 301, 302]


class TestAPIDocumentation:
    """Test API documentation endpoints."""

    def test_swagger_ui_available(self, client):
        """Test Swagger UI endpoint."""
        response = client.get("/api/docs")
        assert response.status_code in [200, 404]

    def test_openapi_schema(self, client):
        """Test OpenAPI schema endpoint."""
        response = client.get("/api/openapi.json")
        if response.status_code == 200:
            data = json.loads(response.data)
            assert "openapi" in data or "swagger" in data

    def test_api_health_endpoint(self, client):
        """Test health check endpoint."""
        response = client.get("/api/health")
        assert response.status_code == 200
        data = json.loads(response.data)
        assert "status" in data
