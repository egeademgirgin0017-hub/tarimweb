"""Hava durumu, görsel yükleme ve WebSocket testleri.

- Hava durumu: OpenWeatherMap HTTP çağrıları mock'lanır (ağ gerekmez).
- Görseller: test MongoDB'sinin GridFS'i kullanılır.
- WebSocket: flask_socketio test client'ı ile olaylar doğrulanır.
"""

import io

import pytest

from tests.conftest import auth_headers
from tests.conftest import login_and_token
from tests.conftest import register_and_login
from tests.conftest import register_device_and_token
from tests.conftest import register_user


class _FakeResponse:
    def __init__(self, data):
        self._data = data
        self.status_code = 200

    def raise_for_status(self):
        return None

    def json(self):
        return self._data


@pytest.fixture()
def user_token(client):
    return register_and_login(client)


def _current_payload():
    return {
        "name": "Konya",
        "main": {"temp": 28.5, "feels_like": 30.1, "humidity": 40, "pressure": 1012},
        "wind": {"speed": 3.2},
        "weather": [{"description": "açık", "icon": "01d"}],
    }


def test_weather_current_requires_params(client, user_token):
    resp = client.get("/api/weather/current", headers=auth_headers(user_token))
    assert resp.status_code == 400


def test_weather_current_requires_auth(client):
    resp = client.get("/api/weather/current?lat=37.8&lon=32.5")
    assert resp.status_code == 401


def test_weather_current_success(client, user_token, monkeypatch):
    client.application.config["WEATHER_API_KEY"] = "test-key"
    import app.services.weather as wsvc

    wsvc._get_weather_cached.cache_clear()
    monkeypatch.setattr(
        wsvc.requests, "get", lambda *a, **k: _FakeResponse(_current_payload())
    )

    resp = client.get(
        "/api/weather/current?lat=37.8&lon=32.5", headers=auth_headers(user_token)
    )
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["success"] is True
    assert body["city"] == "Konya"
    assert body["temperature"] == 28.5


def test_weather_current_api_error_maps_to_400(client, user_token, monkeypatch):
    client.application.config["WEATHER_API_KEY"] = "test-key"
    import requests as _r

    import app.services.weather as wsvc

    def boom(*a, **k):
        raise _r.RequestException("timeout")

    wsvc._get_weather_cached.cache_clear()

    monkeypatch.setattr(wsvc.requests, "get", boom)

    resp = client.get(
        "/api/weather/current?lat=37.8&lon=32.5", headers=auth_headers(user_token)
    )
    assert resp.status_code == 400
    assert resp.get_json()["success"] is False


def test_weather_current_without_api_key(client, user_token):
    client.application.config["WEATHER_API_KEY"] = ""
    resp = client.get(
        "/api/weather/current?lat=37.8&lon=32.5", headers=auth_headers(user_token)
    )
    assert resp.status_code == 400
    assert "WEATHER_API_KEY" in resp.get_json()["error"]


def test_weather_forecast_success(client, user_token, monkeypatch):
    client.application.config["WEATHER_API_KEY"] = "test-key"
    import app.services.weather as wsvc

    wsvc._get_weather_cached.cache_clear()
    wsvc._forecast_cache.clear()

    payload = {
        "city": {"name": "Konya"},
        "list": [
            {
                "dt_txt": "2026-09-01 12:00:00",
                "main": {"temp": 26.0, "humidity": 55},
                "weather": [{"description": "parçalı bulutlu", "icon": "02d"}],
                "wind": {"speed": 2.1},
                "pop": 0.4,
            }
        ],
    }
    monkeypatch.setattr(wsvc.requests, "get", lambda *a, **k: _FakeResponse(payload))

    resp = client.get(
        "/api/weather/forecast?lat=37.8&lon=32.5&days=3",
        headers=auth_headers(user_token),
    )
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["success"] is True
    assert body["forecasts"][0]["rain_probability"] == pytest.approx(40.0)


def test_weather_forecast_requires_params(client, user_token):
    resp = client.get("/api/weather/forecast", headers=auth_headers(user_token))
    assert resp.status_code == 400


def test_irrigation_advice_endpoint(client, user_token, monkeypatch):
    client.application.config["WEATHER_API_KEY"] = "test-key"
    import app.services.weather as wsvc

    wsvc._get_weather_cached.cache_clear()
    monkeypatch.setattr(
        wsvc.requests, "get", lambda *a, **k: _FakeResponse(_current_payload())
    )

    resp = client.get(
        "/api/weather/irrigation-advice?lat=37.8&lon=32.5&soil_moisture=15",
        headers=auth_headers(user_token),
    )
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["weather"]["success"] is True
    assert body["irrigation"]["irrigate"] is True


# ---------- görseller (GridFS) ----------


def _png_bytes():
    # 1x1 PNG
    return bytes.fromhex(
        "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
        "0000000d49444154789c626001000000ffff03000006000557bfabd40000000049454e44ae426082"
    )


def test_image_upload_requires_file(client, user_token):
    resp = client.post("/api/images/upload", headers=auth_headers(user_token))
    assert resp.status_code == 400


def test_image_upload_rejects_bad_extension(client, user_token):
    resp = client.post(
        "/api/images/upload",
        data={"file": (io.BytesIO(b"merz"), "not.jpg.exe")},
        headers=auth_headers(user_token),
        content_type="multipart/form-data",
    )
    assert resp.status_code == 400


def test_image_upload_rejects_non_image_mime(client, user_token):
    resp = client.post(
        "/api/images/upload",
        data={"file": (io.BytesIO(b"merz"), "belge.png", "application/pdf")},
        headers=auth_headers(user_token),
        content_type="multipart/form-data",
    )
    assert resp.status_code == 400


def test_image_upload_list_and_download(client, user_token):
    headers = auth_headers(user_token)
    up = client.post(
        "/api/images/upload",
        data={
            "file": (io.BytesIO(_png_bytes()), "tarla.png", "image/png"),
            "label": "Tarla foto",
        },
        headers=headers,
        content_type="multipart/form-data",
    )
    assert up.status_code == 201
    image_id = up.get_json()["image_id"]

    listing = client.get("/api/images", headers=headers)
    assert listing.status_code == 200
    body = listing.get_json()
    assert body["count"] == 1
    assert body["images"][0]["label"] == "Tarla foto"

    dl = client.get(f"/api/images/{image_id}", headers=headers)
    assert dl.status_code == 200
    assert dl.data == _png_bytes()


def test_image_download_other_user_forbidden(client, user_token):
    headers = auth_headers(user_token)
    up = client.post(
        "/api/images/upload",
        data={"file": (io.BytesIO(_png_bytes()), "gizli.png", "image/png")},
        headers=headers,
        content_type="multipart/form-data",
    )
    image_id = up.get_json()["image_id"]

    register_user(client, email="diger@test.com")
    other = login_and_token(client, email="diger@test.com")
    resp = client.get(f"/api/images/{image_id}", headers=auth_headers(other))
    assert resp.status_code == 403


def test_image_download_not_found(client, user_token):
    resp = client.get(
        "/api/images/6161c31c66b0c98abcf4c0f0", headers=auth_headers(user_token)
    )
    assert resp.status_code == 404
    resp = client.get("/api/images/gecersiz", headers=auth_headers(user_token))
    assert resp.status_code == 404


# ---------- WebSocket ----------


def _sio_client(app, token=None):
    from app.services.websocket import socketio

    qs = f"?token={token}" if token else ""
    return socketio.test_client(app, query_string=qs)


def test_ws_connect_with_valid_token(app, client, user_token):
    sio = _sio_client(app, user_token)
    received = sio.get_received()
    assert any(e["name"] == "connected" for e in received)
    sio.disconnect()


def test_ws_connect_without_token_rejected(app, client):
    sio = _sio_client(app, None)
    assert not sio.is_connected()


def test_ws_connect_invalid_token_rejected(app, client):
    sio = _sio_client(app, "gecersiz.token.burda")
    assert not sio.is_connected()


def test_ws_subscribe_device(app, client, user_token):
    # Sahte bir device_id yerine gerçekten kayıtlı bir cihaz kullanılır:
    # prod handler artık sahiplik kontrolü (_owns_device) yapıyor (güvenlik).
    device = register_device_and_token(client, user_token)
    device_id = device["device_id"]

    sio = _sio_client(app, user_token)
    sio.get_received()  # connected olayini bosalt
    sio.emit("subscribe_device", {"device_id": device_id})
    received = sio.get_received()
    assert any(
        e["name"] == "subscribed" and e["args"][0]["device_id"] == device_id
        for e in received
    )
    sio.emit("unsubscribe_device", {"device_id": device_id})
    received = sio.get_received()
    assert any(e["name"] == "unsubscribed" for e in received)
    sio.disconnect()


def test_ws_broadcast_sensor_data_reaches_subscribed_user(app, client, user_token):
    sio = _sio_client(app, user_token)
    sio.get_received()

    from app.core.security import decode_token
    from app.services.websocket import broadcast_sensor_data

    with app.app_context():
        user_id = decode_token(user_token)["user_id"]

    broadcast_sensor_data(user_id, "dev9", {"soil_moisture": 21})
    received = sio.get_received()
    assert any(e["name"] == "sensor_update" for e in received)
    sio.disconnect()
