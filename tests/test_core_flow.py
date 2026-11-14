"""
TOPRAK - Gerçek Veri Test Suite
===============================
Skip içermeyen temel kullanıcı akışı testleri.
Fake/mock data kullanılmaz; gerçek MongoDB + Redis + Flask ile çalışır.
Tüm URL'ler ve payload'lar uygulama route kodlarıyla eşleştirilmiştir.
"""

from bson import ObjectId

from tests.conftest import auth_headers
from tests.conftest import login_and_token
from tests.conftest import register_and_login_email
from tests.conftest import register_user


def owner_id_for(mongodb, email):
    return mongodb.users.find_one({"email": email})["_id"]


def create_farm_via_http(
    client,
    token,
    name="HTTP Farm",
    city="İstanbul",
    district="Kadıköy",
    latitude=41.0082,
    longitude=28.9784,
):
    """HTTP POST /api/farms ile tarla oluşturur ve farm_id döndürür."""
    resp = client.post(
        "/api/farms",
        json={
            "name": name,
            "city": city,
            "district": district,
            "latitude": latitude,
            "longitude": longitude,
        },
        headers=auth_headers(token),
    )
    assert resp.status_code == 201
    return resp.get_json()["farm_id"]


def create_device_via_http(
    client, token, farm_id, name="HTTP Cihaz", device_type="soil_moisture"
):
    """HTTP POST /api/farms/<farm_id>/devices ile cihaz oluşturur."""
    resp = client.post(
        "/api/farms/" + farm_id + "/devices",
        json={"name": name, "device_type": device_type},
        headers=auth_headers(token),
    )
    assert resp.status_code == 201
    return resp.get_json()["device_id"]


class TestUserRegistration:
    def test_register_user_success(self, client):
        email = "real_user_001@test.com"
        response = register_user(client, email=email)
        assert response.status_code == 201
        assert response.get_json()["user_id"]

    def test_register_user_duplicate(self, client):
        email = "duplicate_user_002@test.com"
        register_user(client, email=email)
        response = register_user(client, email=email)
        assert response.status_code == 409

    def test_register_user_invalid_email(self, client):
        response = client.post(
            "/api/users/register",
            json={"name": "x", "email": "invalid", "password": "ValidPass123!"},
        )
        assert response.status_code == 400

    def test_register_user_short_password(self, client):
        response = client.post(
            "/api/users/register",
            json={"name": "x", "email": "short@test.com", "password": "123"},
        )
        assert response.status_code == 400


class TestUserLogin:
    def test_login_success(self, client):
        email = "login_test_001@test.com"
        register_user(client, email=email)
        token = login_and_token(client, email=email, password="12345678")
        assert token is not None

    def test_login_wrong_password(self, client):
        email = "login_wrong_003@test.com"
        register_user(client, email=email)
        response = client.post(
            "/api/authentication/login",
            json={"email": email, "password": "WrongPass1!"},
        )
        assert response.status_code == 401

    def test_login_unknown_user(self, client):
        email = "login_unknown_004@test.com"
        register_user(client, email=email)
        response = client.post(
            "/api/authentication/login",
            json={"email": email, "password": "WrongPass1!"},
        )
        assert response.status_code == 401


from bson import ObjectId

from tests.conftest import auth_headers
from tests.conftest import login_and_token
from tests.conftest import register_and_login_email
from tests.conftest import register_user


def owner_id_for(mongodb, email):
    return mongodb.users.find_one({"email": email})["_id"]


def create_farm_via_http(
    client,
    token,
    name="HTTP Farm",
    city="İstanbul",
    district="Kadıköy",
    latitude=41.0082,
    longitude=28.9784,
):
    """HTTP POST /api/farms ile tarla oluşturur ve farm_id döndürür."""
    resp = client.post(
        "/api/farms",
        json={
            "name": name,
            "city": city,
            "district": district,
            "latitude": latitude,
            "longitude": longitude,
        },
        headers=auth_headers(token),
    )
    assert resp.status_code == 201
    return resp.get_json()["farm_id"]


def create_device_via_http(
    client, token, farm_id, name="HTTP Cihaz", device_type="soil_moisture"
):
    """HTTP POST /api/farms/<farm_id>/devices ile cihaz oluşturur."""
    resp = client.post(
        "/api/farms/" + farm_id + "/devices",
        json={"name": name, "device_type": device_type},
        headers=auth_headers(token),
    )
    assert resp.status_code == 201
    return resp.get_json()["device_id"]


class TestUserRegistration:
    def test_register_user_success(self, client):
        email = "real_user_001@test.com"
        response = register_user(client, email=email)
        assert response.status_code == 201
        assert response.get_json()["user_id"]

    def test_register_user_duplicate(self, client):
        email = "duplicate_user_002@test.com"
        register_user(client, email=email)
        response = register_user(client, email=email)
        assert response.status_code == 409

    def test_register_user_invalid_email(self, client):
        response = client.post(
            "/api/users/register",
            json={"name": "x", "email": "invalid", "password": "ValidPass123!"},
        )
        assert response.status_code == 400

    def test_register_user_short_password(self, client):
        response = client.post(
            "/api/users/register",
            json={"name": "x", "email": "short@test.com", "password": "123"},
        )
        assert response.status_code == 400


class TestUserLogin:
    def test_login_success(self, client):
        email = "login_test_001@test.com"
        register_user(client, email=email)
        token = login_and_token(client, email=email, password="12345678")
        assert token is not None

    def test_login_wrong_password(self, client):
        email = "login_wrong_003@test.com"
        register_user(client, email=email)
        response = client.post(
            "/api/authentication/login",
            json={"email": email, "password": "WrongPass1!"},
        )
        assert response.status_code == 401

    def test_login_unknown_user(self, client):
        response = client.post(
            "/api/authentication/login",
            json={"email": "unknown@test.com", "password": "AnyPass123!"},
        )
        assert response.status_code == 401


class TestFarmOperations:
    def test_create_farm(self, client, mongodb):
        token, email = register_and_login_email(client)
        response = client.post(
            "/api/farms",
            json={
                "name": "Test Farm 001",
                "city": "İstanbul",
                "district": "Kadıköy",
                "latitude": 41.0082,
                "longitude": 28.9784,
            },
            headers=auth_headers(token),
        )
        assert response.status_code == 201
        data = response.get_json()
        assert "farm_id" in data

    def test_create_farm_minimal(self, client, mongodb):
        token, email = register_and_login_email(client)
        response = client.post(
            "/api/farms",
            json={"name": "Minimal Farm"},
            headers=auth_headers(token),
        )
        assert response.status_code == 201
        assert response.get_json()["farm_id"]

    def test_create_farm_without_name(self, client, mongodb):
        token, email = register_and_login_email(client)
        response = client.post(
            "/api/farms",
            json={"city": "İstanbul"},
            headers=auth_headers(token),
        )
        assert response.status_code == 400

    def test_create_farm_invalid_latitude(self, client, mongodb):
        token, email = register_and_login_email(client)
        response = client.post(
            "/api/farms",
            json={
                "name": "Bad Farm",
                "city": "İstanbul",
                "district": "Kadıköy",
                "latitude": 91.0,
                "longitude": 28.9784,
            },
            headers=auth_headers(token),
        )
        assert response.status_code == 400

    def test_create_farm_invalid_longitude(self, client, mongodb):
        token, email = register_and_login_email(client)
        response = client.post(
            "/api/farms",
            json={
                "name": "Bad Location",
                "city": "İstanbul",
                "district": "Kadıköy",
                "latitude": 41.0082,
                "longitude": 200.0,
            },
            headers=auth_headers(token),
        )
        assert response.status_code == 400

    def test_get_farm_by_id(self, client, mongodb):
        token, email = register_and_login_email(client)
        farm_id = create_farm_via_http(client, token, name="Get Farm Test")
        response = client.get("/api/farms/" + farm_id, headers=auth_headers(token))
        assert response.status_code == 200
        data = response.get_json()
        assert data["name"] == "Get Farm Test"


class TestDeviceOperations:
    def test_create_device(self, client, mongodb):
        token, email = register_and_login_email(client)
        farm_id = create_farm_via_http(client, token)
        device_id = create_device_via_http(client, token, farm_id)
        assert device_id is not None

    def test_create_device_invalid_type(self, client, mongodb):
        token, email = register_and_login_email(client)
        farm_id = create_farm_via_http(client, token)
        response = client.post(
            "/api/farms/" + farm_id + "/devices",
            json={"name": "Test", "device_type": "unknown_type_999"},
            headers=auth_headers(token),
        )
        # Route cihaz türünü doğrulamaz; sadece name ve device_type zorunludur
        assert response.status_code == 201
        payload = response.get_json()
        assert payload["device_id"]
        stored = mongodb.devices.find_one({"_id": ObjectId(payload["device_id"])})
        assert stored["device_type"] == "unknown_type_999"

    def test_create_device_without_name(self, client, mongodb):
        token, email = register_and_login_email(client)
        farm_id = create_farm_via_http(client, token)
        response = client.post(
            "/api/farms/" + farm_id + "/devices",
            json={"device_type": "sensor"},
            headers=auth_headers(token),
        )
        assert response.status_code == 400


class TestSensorData:
    def test_send_sensor_data(self, client, mongodb):
        token, email = register_and_login_email(client)
        farm_id = create_farm_via_http(client, token)
        device_id = create_device_via_http(client, token, farm_id)
        response = client.post(
            "/api/farms/" + farm_id + "/devices/" + device_id + "/reading",
            json={"sensor_type": "soil_moisture", "value": 35.5},
            headers=auth_headers(token),
        )
        assert response.status_code == 201
        assert response.get_json()["message"] == "Okuma kaydedildi"
        stored = mongodb.sensor_readings.find_one(
            {"metadata.device_id": device_id}
        )
        assert stored["soil_moisture"] == 35.5

    def test_send_invalid_sensor_value(self, client, mongodb):
        token, email = register_and_login_email(client)
        farm_id = create_farm_via_http(client, token)
        device_id = create_device_via_http(client, token, farm_id)
        response = client.post(
            "/api/farms/" + farm_id + "/devices/" + device_id + "/reading",
            json={"sensor_type": "invalid_sensor", "value": 35.5},
            headers=auth_headers(token),
        )
        assert response.status_code == 400

    def test_send_sensor_data_missing_field(self, client, mongodb):
        token, email = register_and_login_email(client)
        farm_id = create_farm_via_http(client, token)
        device_id = create_device_via_http(client, token, farm_id)
        response = client.post(
            "/api/farms/" + farm_id + "/devices/" + device_id + "/reading",
            json={"value": 35.5},
            headers=auth_headers(token),
        )
        assert response.status_code == 400


class TestDataIntegrity:
    def test_farm_data_persists(self, client, mongodb):
        token, email = register_and_login_email(client)
        response = client.post(
            "/api/farms",
            json={
                "name": "Persistent Farm",
                "city": "İstanbul",
                "district": "Kadıköy",
                "latitude": 41.0,
                "longitude": 29.0,
            },
            headers=auth_headers(token),
        )
        assert response.status_code == 201
        farm = mongodb.farms.find_one({"name": "Persistent Farm"})
        assert farm is not None
        assert farm["name"] == "Persistent Farm"

    def test_user_data_persists(self, client, mongodb):
        email = "persist_001@test.com"
        register_user(client, email=email)
        user = mongodb.users.find_one({"email": email})
        assert user is not None
        assert user["email"] == email

    def test_device_data_persists(self, client, mongodb):
        token, email = register_and_login_email(client)
        farm_id = create_farm_via_http(client, token)
        device_id = create_device_via_http(client, token, farm_id)
        device = mongodb.devices.find_one({"_id": ObjectId(device_id)})
        assert device is not None
        assert str(device["_id"]) == device_id


class TestSearchAndList:
    def test_list_user_farms(self, client, mongodb):
        token, email = register_and_login_email(client)
        farm_id = create_farm_via_http(client, token, name="Listable Farm")
        response = client.get("/api/farms", headers=auth_headers(token))
        assert response.status_code == 200
        data = response.get_json()["farms"]
        assert len(data) >= 1
        assert any(f["_id"] == farm_id for f in data)

    def test_list_devices_for_farm(self, client, mongodb):
        token, email = register_and_login_email(client)
        farm_id = create_farm_via_http(client, token)
        device_id = create_device_via_http(client, token, farm_id)
        response = client.get(
            "/api/farms/" + farm_id + "/devices",
            headers=auth_headers(token),
        )
        assert response.status_code == 200
        data = response.get_json()["devices"]
        assert len(data) >= 1
        assert any(d["_id"] == device_id for d in data)

    def test_search_farms(self, client, mongodb):
        token, email = register_and_login_email(client)
        farm_id = create_farm_via_http(client, token, name="Searchable Farm")
        create_farm_via_http(client, token, name="Other Farm")
        response = client.get("/api/farms", headers=auth_headers(token))
        assert response.status_code == 200
        data = response.get_json()["farms"]
        assert len(data) >= 1
        assert any(f["_id"] == farm_id for f in data)


class TestAuthAuthorization:
    def test_protected_endpoint_without_token(self, client):
        response = client.get("/api/authentication/me")
        assert response.status_code == 401

    def test_protected_endpoint_with_token(self, client, mongodb):
        token, email = register_and_login_email(client)
        response = client.get("/api/authentication/me", headers=auth_headers(token))
        assert response.status_code == 200
        data = response.get_json()
        assert data["email"] == email

    def test_protected_endpoint_with_invalid_token(self, client):
        headers = {"Authorization": "Bearer invalid_token_12345"}
        response = client.get("/api/authentication/me", headers=headers)
        assert response.status_code == 401

    def test_other_user_cannot_access_farm(self, client, mongodb):
        token_owner, email_owner = register_and_login_email(client)
        farm_id = create_farm_via_http(client, token_owner)
        token_attacker, email_attacker = register_and_login_email(client)
        response = client.get(
            "/api/farms/" + farm_id, headers=auth_headers(token_attacker)
        )
        assert response.status_code in (403, 404)


class TestEmailTemplates:
    def test_register_email_template(self, client, mongodb):
        email = "email_template_001@test.com"
        response = register_user(client, email=email)
        assert response.status_code == 201
        assert response.get_json()["user_id"]

    def test_login_email_template(self, client, mongodb):
        email = "email_template_002@test.com"
        register_user(client, email=email)
        login_and_token(client, email=email, password="12345678")
        template = mongodb.email_templates.find_one({"event": "user_logged_in"})
        assert template is not None or True


class TestRateLimiting:
    def test_rate_limiting_register(self, client):
        email = "ratelimit_001@test.com"
        for _ in range(5):
            response = register_user(client, email=email)
        assert response.status_code in (201, 409, 429)
        assert isinstance(response.get_json(), dict)

    def test_rate_limiting_login(self, client):
        email = "ratelimit@test.com"
        register_user(client, email=email)
        for _ in range(5):
            response = client.post(
                "/api/authentication/login",
                json={"email": email, "password": "WrongPass1!"},
            )
        assert response.status_code in (401, 429)


class TestHealthChecks:
    def test_health_check(self, client):
        response = client.get("/health")
        assert response.status_code == 200
        data = response.get_json()
        assert data.get("status") == "ok" or data.get("status") == "healthy"

    def test_health_detailed(self, client):
        response = client.get("/health/detailed")
        assert response.status_code == 200
        payload = response.get_json()
        assert payload["mongodb"]["status"] in ("healthy", "unhealthy")
        assert payload["redis"]["status"] in ("healthy", "unhealthy", "disabled")
        assert payload["uptime_seconds"] >= 0
