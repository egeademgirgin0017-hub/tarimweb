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
        """Yanıt güvenlik ve CORS başlıklarını taşımalı.

        Düzeltme (9.52): `or response.status_code == 200` klanaşı, başlıklar
        hiç gelmese bile testi geçiriyordu.
        """
        response = client.get(
            "/api/health", headers={"Origin": "http://localhost:8090"}
        )
        assert response.status_code == 200, response.get_data(as_text=True)
        for header in (
            "Content-Type",
            "X-Content-Type-Options",
            "Access-Control-Allow-Origin",
            "Access-Control-Allow-Credentials",
        ):
            assert header in response.headers, f"eksik başlık: {header}"

    def test_rate_limit_exceeded(self, client):
        """Sınırlı uçta 429 gerçekten dönmeli ve nedeni açıklanmalı.

        Düzeltme (9.52): `assert ... in [200, 429]` her iki durumu da
        kabul ediyordu — limit hiç çalışmasa bile test geçiyordu. Ayrıca
        `/api/health` limiter KAPSAMI DIŞINDA olduğu için deneme 200'de
        takılıp kalıyordu; sınırlı (login) bir uç kullanılır.
        """
        last = None
        for _ in range(60):
            last = client.post(
                "/api/authentication/login",
                json={"email": "yok@boyle.bir.adres", "password": "yanlis"},
            )
            if last.status_code == 429:
                break
        assert last is not None
        assert last.status_code == 429, f"limit tetiklenmedi: {last.status_code}"
        body = json.loads(last.data)
        # 429'un iki kaynağı vardır: (a) uç sınırlı (limiter) ve
        # (b) hesap kilidi (login servisi). İkisi de "429 + açıklama"
        # sözleşmesini paylaşır; istemci hangisinin olduğunu anlamalı.
        # Zaman bilgisi ya sayisal alanda ya da metinde dakika olarak verilir
        # (encoding sorununa girmemek icin ASCII anahtar aranir).
        error_text = body.get("error", "")
        assert (
            body.get("retry_after")
            or "retry" in error_text.lower()
            or "dk" in error_text.lower()
            or "15" in error_text
        ), f"429 nedeni/zamani belirtilmeli: {body}"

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
        """Sayfalama zarfı gerçekten uygulanmalı.

        Düzeltme (9.52): `if response.status_code == 200:` kalkanıyla liste
        ucu 401 dönse bile test sessizce geçiyordu.
        """
        token = register_and_login(client)
        headers = auth_headers(token)
        for i in range(3):
            client.post("/api/farms", json={"name": f"Sayfa {i}"}, headers=headers)

        response = client.get("/api/farms?page=1&limit=2", headers=headers)
        assert response.status_code == 200, response.get_data(as_text=True)
        body = json.loads(response.data)
        for key in ("farms", "count", "total", "page", "limit"):
            assert key in body, f"sayfalama zarfı eksik: {key}"
        assert body["limit"] == 2, body
        assert len(body["farms"]) <= 2, f"limit uygulanmadı: {len(body['farms'])}"
        assert body["total"] >= 3, body

    def test_response_headers(self, client):
        """Güvenlik başlıkları ayarlanmış olmalı."""
        response = client.get("/api/health")
        assert response.status_code == 200
        headers = response.headers
        assert headers["Content-Type"].startswith("application/json"), headers[
            "Content-Type"
        ]
        for header in (
            "Content-Security-Policy",
            "X-Frame-Options",
            "X-Content-Type-Options",
            "Permissions-Policy",
            "X-Correlation-ID",
        ):
            assert header in headers, f"eksik güvenlik başlığı: {header}"


class TestAPICORSHeaders:
    """Test CORS header handling."""

    def test_cors_allow_origin(self, client):
        """İZİNLİ origin için Access-Control-Allow-Origin yansıtılmalı.

        Düzeltme (9.52): test `http://localhost:3000` gönderiyordu; bu adres
        CORS_ORIGINS listesinde YOK ve başlık bilinçli olarak dönülmüyordu.
        Test artık gerçekten izinli bir origin kullanıyor.
        """
        allowed = "http://localhost:8090"  # CORS_ORIGINS listesinde
        response = client.get("/api/health", headers={"Origin": allowed})
        assert response.status_code == 200
        assert (
            response.headers.get("Access-Control-Allow-Origin") == allowed
        ), "izinli origin yansıtılmadı"
        assert response.headers["Access-Control-Allow-Credentials"] in (
            "true",
            "True",
        ), "cookie tabanlı kimlik doğrulama için credentials gerekir"

    def test_cors_preflight_request(self, client):
        """OPTIONS ön kontrolü izinli yöntemleri bildirmeli."""
        response = client.options(
            "/api/health",
            headers={
                "Origin": "http://localhost:8090",
                "Access-Control-Request-Method": "GET",
            },
        )
        assert response.status_code in (200, 204), response.status_code
        assert response.headers.get(
            "Access-Control-Allow-Origin"
        ), "Origin yansıtılmadı"
        methods = response.headers.get("Access-Control-Allow-Methods", "")
        assert "GET" in methods, f"GET ön kontrolünde yok: {methods!r}"
        assert "OPTIONS" in methods, f"OPTIONS kendisi bildirilmeli: {methods!r}"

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
        """Sürümlenmiş `/api/v1` öneki tanımlı DEĞİL; 404 gövdesi anlamlı olmalı.

        Düzeltme (9.52): `in [200, 404, 301, 302]` hiçbir şey doğrulamıyordu.
        """
        response = client.get("/api/v1/health")
        assert response.status_code == 404, response.get_data(as_text=True)
        body = json.loads(response.data)
        assert body.get("error"), "404 gövdesi hata mesajı taşımalı"


class TestAPIDocumentation:
    """Test API documentation endpoints."""

    def test_swagger_ui_available(self, client):
        """Swagger UI gerçekten HTML dokümanı dönmeli."""
        response = client.get("/api/docs")
        assert response.status_code == 200, response.status_code
        body = response.get_data(as_text=True)
        assert "<!DOCTYPE html>" in body[:40] or "<!doctype html>" in body[:40].lower()
        assert "API Documentation" in body, "Swagger başlığı yok"

    def test_openapi_schema(self, client):
        """OpenAPI şeması `/apispec.json` üzerinden sunulur.

        Düzeltme (9.52): test `/api/openapi.json` arıyordu; bu yol 404 dönüyor
        ve `if` kalkanıyla hiçbir şey doğrulamadan geçiyordu. Gerçek uç
        `/apispec.json`.
        """
        response = client.get("/apispec.json")
        assert response.status_code == 200, response.get_data(as_text=True)
        data = json.loads(response.data)
        assert "info" in data, f"OpenAPI 'info' bloğu eksik: {sorted(data)}"
        assert data["info"].get("title"), "şemada başlık yok"

    def test_api_health_endpoint(self, client):
        """Test health check endpoint."""
        response = client.get("/api/health")
        assert response.status_code == 200
        data = json.loads(response.data)
        assert "status" in data
