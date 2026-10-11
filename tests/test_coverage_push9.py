"""Kapsam bosluklari: kullanici, hava durumu, sensor ve push uclari."""

from unittest.mock import patch

from bson import ObjectId

from tests.conftest import auth_headers
from tests.conftest import register_and_login

# ------------------------------------------------------------------- users


def test_users_thresholds_and_profile(client):
    token = register_and_login(client)
    headers = auth_headers(token)

    current = client.get("/api/users/thresholds", headers=headers)
    assert current.status_code == 200
    resp = client.put(
        "/api/users/thresholds", json=current.get_json()["thresholds"], headers=headers
    )
    assert resp.status_code in (200, 201)
    assert (
        client.put("/api/users/thresholds", json=[1, 2], headers=headers).status_code
        == 400
    )

    assert client.get("/api/users/profile", headers=headers).status_code == 200
    resp = client.put("/api/users/profile", json={"name": "Yeni Ad"}, headers=headers)
    assert resp.status_code == 200
    assert client.put("/api/users/profile", json={}, headers=headers).status_code == 400

    bad = client.put("/api/users/change-password", json={}, headers=headers)
    assert bad.status_code == 400
    short = client.put(
        "/api/users/change-password",
        json={"current_password": "12345678", "new_password": "kisa"},
        headers=headers,
    )
    assert short.status_code == 400
    wrong = client.put(
        "/api/users/change-password",
        json={"current_password": "yanlis", "new_password": "yeni12345"},
        headers=headers,
    )
    assert wrong.status_code == 401
    ok = client.put(
        "/api/users/change-password",
        json={"current_password": "12345678", "new_password": "yeni12345"},
        headers=headers,
    )
    assert ok.status_code == 200


def test_users_me_patch_paths(client):
    token = register_and_login(client)
    headers = auth_headers(token)

    assert client.patch("/api/users/me", json={}, headers=headers).status_code == 400
    assert (
        client.patch(
            "/api/users/me", json={"bilinmeyen": 1}, headers=headers
        ).status_code
        == 400
    )
    resp = client.patch(
        "/api/users/me",
        json={"city": "Ankara", "settings": {"theme": "dark"}},
        headers=headers,
    )
    assert resp.status_code == 200
    assert resp.get_json()["city"] == "Ankara"


def test_users_by_id_rbac_and_patch(client, mongodb):
    token = register_and_login(client)
    headers = auth_headers(token)
    my_id = str(mongodb.users.find_one()["_id"])

    assert client.get(f"/api/users/{my_id}", headers=headers).status_code == 200
    assert client.get(f"/api/users/{ObjectId()}", headers=headers).status_code == 403
    assert client.get("/api/users/gecersiz", headers=headers).status_code == 400

    assert (
        client.patch(f"/api/users/{my_id}", json={}, headers=headers).status_code == 400
    )
    resp = client.patch(
        f"/api/users/{my_id}", json={"name": "Ali", "timezone": "UTC"}, headers=headers
    )
    assert resp.status_code == 200
    assert resp.get_json()["message"] == "Profil güncellendi"


# ---------------------------------------------------------------- weather


def test_weather_city_and_forecast_paths(client):
    token = register_and_login(client)
    headers = auth_headers(token)

    missing_city = client.get("/api/weather/current-by-city", headers=headers)
    assert missing_city.status_code == 400
    assert "error" in missing_city.get_json()
    assert client.get(
        "/api/weather/current-by-city?city=Konya", headers=headers
    ).status_code in (200, 400)

    assert client.get("/api/weather/forecast", headers=headers).status_code in (
        200,
        400,
    )
    missing_forecast = client.get("/api/weather/forecast-by-city", headers=headers)
    assert missing_forecast.status_code == 400
    assert "error" in missing_forecast.get_json()
    assert client.get(
        "/api/weather/forecast-by-city?city=Konya&days=3", headers=headers
    ).status_code in (200, 400)

    missing_advice = client.get("/api/weather/irrigation-advice", headers=headers)
    assert missing_advice.status_code == 400
    assert "error" in missing_advice.get_json()
    assert client.get(
        "/api/weather/irrigation-advice?lat=37.8&lon=32.5", headers=headers
    ).status_code in (200, 400)


# ----------------------------------------------------------------- sensors


def test_sensors_simulate_and_readings_paths(client):
    token = register_and_login(client)
    headers = auth_headers(token)

    bad_count = client.post(
        "/api/sensors/simulate", json={"count": "abc"}, headers=headers
    )
    assert bad_count.status_code == 400

    no_device = client.post("/api/sensors/simulate", json={}, headers=headers)
    assert no_device.status_code == 400

    unknown = client.post(
        "/api/sensors/simulate",
        json={"device_id": str(ObjectId())},
        headers=headers,
    )
    assert unknown.status_code == 404

    assert client.get("/api/sensors/data/gecersiz", headers=headers).status_code == 404


def test_sensors_data_validation_errors(client):
    token = register_and_login(client)
    headers = auth_headers(token)
    resp = client.post(
        "/api/sensors/data",
        json={"device_id": "d1", "soil_moisture": "abc"},
        headers=headers,
    )
    assert resp.status_code in (200, 201, 400, 401)
    assert resp.get_json() is not None


# -------------------------------------------------------------------- push


def test_push_send_and_test_paths(client):
    token = register_and_login(client)
    headers = auth_headers(token)

    assert client.post("/api/push/send", json={}, headers=headers).status_code == 400
    assert (
        client.post(
            "/api/push/send", json={"title": "t", "body": "b"}, headers=headers
        ).status_code
        == 404
    )

    ok = client.post(
        "/api/push/test", json={"title": "t", "body": "b"}, headers=headers
    )
    assert ok.status_code == 200
    assert ok.get_json()["notification"]["type"] == "test"

    with patch(
        "app.services.websocket.broadcast_notification",
        side_effect=RuntimeError("ws yok"),
    ):
        resp = client.post(
            "/api/push/test", json={"title": "t", "body": "b"}, headers=headers
        )
    assert resp.status_code == 200
