"""Coverage-pragma ile işaretlenmiş blokları gerçek testlerle kapatır.

Kapsam (yanma tablosu hedefi: app/ai coverage-pragma adedi 90 günde ≤10):

- ``app/services/websocket.py``  — SocketIO event handler'ları (9 pragma)
- ``app/admin/web.py``            — admin web sayfaları (4 pragma)
- ``app/iot/routes.py``           — heartbeat / stats / health (3 pragma)
- ``app/weather/api.py``          — JSON olmayan upstream hata gövdesi (1 pragma)
- ``app/__init__.py``             — Swagger init fallback'i (1 pragma)
- ``app/push/utils.py``           — pywebpush yokken degrade (1 pragma)

Hiçbir test satırı uygulama davranışını değiştirmez; yalnızca daha önce
ölçülmeyen yolları gerçek HTTP/SocketIO çağrılarıyla çalıştırır.
"""

import importlib.util
import logging
import sys
from types import SimpleNamespace

import pytest
from bson import ObjectId

from tests.conftest import auth_headers
from tests.conftest import login_and_token
from tests.conftest import register_device_and_token
from tests.conftest import register_user

# ---------------------------------------------------------------------------
# Fixtures / yardımcılar
# ---------------------------------------------------------------------------


@pytest.fixture()
def user_token(client):
    register_user(client)
    return login_and_token(client)


@pytest.fixture()
def admin_token(client, mongodb):
    """Admin rolü verilmiş geçerli JWT üretir (rol DB'den okunur)."""
    register_user(client, email="admin@pragma.test")
    token = login_and_token(client, email="admin@pragma.test")
    mongodb.users.update_one(
        {"email": "admin@pragma.test"}, {"$set": {"role": "admin"}}
    )
    return token


def _ws_client(app, token=None):
    from app.services.websocket import socketio

    qs = f"?token={token}" if token else ""
    return socketio.test_client(app, query_string=qs)


def _token_user_id(app, token):
    from app.core.security import decode_token

    with app.app_context():
        return decode_token(token)["user_id"]


def _user_id_less_token(app):
    """user_id içermeyen (dolayısıyla yetkisiz sayılan) geçerli access token."""
    from app.core.security import create_token

    with app.app_context():
        return create_token({"user_id": ""})


# ---------------------------------------------------------------------------
# WebSocket handler'ları (app/services/websocket.py)
# ---------------------------------------------------------------------------


class TestWebSocketAuthHandlers:
    def test_authenticate_requires_token(self, app, user_token):
        sio = _ws_client(app, user_token)
        sio.get_received()  # "connected" olayını boşalt
        sio.emit("authenticate", {})
        names = {e["name"] for e in sio.get_received()}
        assert "error" in names
        sio.disconnect()

    def test_authenticate_rejects_invalid_token(self, app, user_token):
        sio = _ws_client(app, user_token)
        sio.get_received()
        sio.emit("authenticate", {"token": "gecersiz.token"})
        errors = [e for e in sio.get_received() if e["name"] == "error"]
        assert errors
        assert errors[0]["args"][0]["message"] == "Invalid token"
        sio.disconnect()

    def test_authenticate_accepts_valid_token(self, app, user_token):
        sio = _ws_client(app, user_token)
        sio.get_received()
        sio.emit("authenticate", {"token": user_token})
        events = {e["name"] for e in sio.get_received()}
        assert "authenticated" in events
        sio.disconnect()

    def test_disconnect_recorded(self, app, user_token):
        sio = _ws_client(app, user_token)
        assert sio.is_connected()
        sio.disconnect()
        assert not sio.is_connected()


class TestWebSocketSubscriptionHandlers:
    def test_subscribe_farm_requires_authorization(self, app):
        # user_id içermeyen token: bağlantı kurulur, abonelik reddedilir
        sio = _ws_client(app, _user_id_less_token(app))
        sio.get_received()
        sio.emit("subscribe_farm", {"farm_id": "6161c31c66b0c98abcf4c0f0"})
        errors = [e for e in sio.get_received() if e["name"] == "error"]
        assert errors
        assert errors[0]["args"][0]["message"] == "Unauthorized"
        sio.disconnect()

    def test_subscribe_farm_requires_farm_id(self, app, user_token):
        sio = _ws_client(app, user_token)
        sio.get_received()
        sio.emit("subscribe_farm", {})
        errors = [e for e in sio.get_received() if e["name"] == "error"]
        assert errors
        assert errors[0]["args"][0]["message"] == "farm_id required"
        sio.disconnect()

    def test_subscribe_farm_forbidden_for_other_owner(
        self, app, client, mongodb, user_token
    ):
        register_user(client, email="other-owner@pragma.test")
        other_id = mongodb.users.find_one({"email": "other-owner@pragma.test"})["_id"]
        # Uretim semasi: farms.user_id str (auth katmani str(_id) yazar)
        farm = mongodb.farms.insert_one({"user_id": str(other_id)}).inserted_id

        sio = _ws_client(app, user_token)
        sio.get_received()
        sio.emit("subscribe_farm", {"farm_id": str(farm)})
        errors = [e for e in sio.get_received() if e["name"] == "error"]
        assert errors
        assert "ait değil" in errors[0]["args"][0]["message"]
        sio.disconnect()

    def test_subscribe_and_unsubscribe_farm(self, app, mongodb, user_token):
        user_id = ObjectId(_token_user_id(app, user_token))
        farm_id = mongodb.farms.insert_one(
            {"user_id": user_id, "name": "WS Çiftlik"}
        ).inserted_id

        sio = _ws_client(app, user_token)
        sio.get_received()
        sio.emit("subscribe_farm", {"farm_id": str(farm_id)})
        subscribed = [e for e in sio.get_received() if e["name"] == "subscribed"]
        assert subscribed
        assert subscribed[0]["args"][0]["room"] == f"farm_{farm_id}"

        sio.emit("unsubscribe_farm", {"farm_id": str(farm_id)})
        assert any(e["name"] == "unsubscribed" for e in sio.get_received())
        sio.disconnect()

    def test_unsubscribe_farm_without_farm_id_is_noop(self, app, user_token):
        sio = _ws_client(app, user_token)
        sio.get_received()
        sio.emit("unsubscribe_farm", {})
        assert sio.get_received() == []
        sio.disconnect()

    def test_subscribe_sensor_ownership_paths(self, app, mongodb, user_token):
        user_id = ObjectId(_token_user_id(app, user_token))
        sio = _ws_client(app, user_token)
        sio.get_received()

        sio.emit("subscribe_sensor", {})
        assert any(
            e["name"] == "error" and e["args"][0]["message"] == "sensor_id required"
            for e in sio.get_received()
        )

        sio.emit("subscribe_sensor", {"sensor_id": "yok-boyle-bir-sensor"})
        assert any(
            e["name"] == "error" and "ait değil" in e["args"][0]["message"]
            for e in sio.get_received()
        )

        mongodb.devices.insert_one(
            {"device_id": "ws-sensor-1", "user_id": str(user_id)}
        )
        sio.emit("subscribe_sensor", {"sensor_id": "ws-sensor-1"})
        assert any(
            e["name"] == "subscribed" and e["args"][0]["sensor_id"] == "ws-sensor-1"
            for e in sio.get_received()
        )
        sio.disconnect()

    def test_subscribe_device_requires_authorization(self, app):
        sio = _ws_client(app, _user_id_less_token(app))
        sio.get_received()
        sio.emit("subscribe_device", {"device_id": "ws-device-1"})
        errors = [e for e in sio.get_received() if e["name"] == "error"]
        assert errors
        assert errors[0]["args"][0]["message"] == "Unauthorized"
        sio.disconnect()

    def test_subscribe_device_requires_device_id(self, app, user_token):
        sio = _ws_client(app, user_token)
        sio.get_received()
        sio.emit("subscribe_device", {})
        errors = [e for e in sio.get_received() if e["name"] == "error"]
        assert errors
        assert errors[0]["args"][0]["message"] == "device_id required"
        sio.disconnect()

    def test_subscribe_device_forbidden_for_other_owner(self, app, mongodb, user_token):
        mongodb.devices.insert_one(
            {
                "device_id": "baska-cihaz",
                "user_id": ObjectId("6161c31c66b0c98abcf4c0f1"),
            }
        )
        sio = _ws_client(app, user_token)
        sio.get_received()
        sio.emit("subscribe_device", {"device_id": "baska-cihaz"})
        errors = [e for e in sio.get_received() if e["name"] == "error"]
        assert errors
        assert "ait değil" in errors[0]["args"][0]["message"]
        sio.disconnect()

    def test_subscribe_device_success_via_api(self, app, client, user_token):
        # Asıl başarı yolu register_device_and_token ile zaten test_weather_images_ws
        # içinde var; burada yalnız cihaz meta verisi üzerinden teyit ediliyor.
        device = register_device_and_token(client, user_token)
        assert device.get("device_id")
        sio = _ws_client(app, user_token)
        sio.get_received()
        sio.emit("subscribe_device", {"device_id": device["device_id"]})
        assert any(e["name"] == "subscribed" for e in sio.get_received())
        sio.disconnect()

    def test_unsubscribe_device_without_device_id_is_noop(self, app, user_token):
        sio = _ws_client(app, user_token)
        sio.get_received()
        sio.emit("unsubscribe_device", {})
        assert sio.get_received() == []
        sio.disconnect()

    def test_unsubscribe_device_leaves_room(self, app, client, user_token):
        device = register_device_and_token(client, user_token)
        sio = _ws_client(app, user_token)
        sio.get_received()
        sio.emit("subscribe_device", {"device_id": device["device_id"]})
        sio.get_received()
        sio.emit("unsubscribe_device", {"device_id": device["device_id"]})
        unsubscribed = [e for e in sio.get_received() if e["name"] == "unsubscribed"]
        assert unsubscribed
        assert unsubscribed[0]["args"][0]["device_id"] == device["device_id"]
        sio.disconnect()

    def test_sensor_data_requires_fields(self, app, user_token):
        sio = _ws_client(app, user_token)
        sio.get_received()
        sio.emit("sensor_data", {"sensor_id": "s1"})
        errors = [e for e in sio.get_received() if e["name"] == "error"]
        assert errors
        assert "required" in errors[0]["args"][0]["message"]
        sio.disconnect()

    def test_sensor_data_persists_and_broadcasts(self, app, mongodb, user_token):
        user_id = ObjectId(_token_user_id(app, user_token))
        mongodb.devices.insert_one({"device_id": "s2", "user_id": str(user_id)})

        sio = _ws_client(app, user_token)
        sio.get_received()
        # sensor_update yalnizca odaya abonelere gider; once abone ol
        sio.emit("subscribe_sensor", {"sensor_id": "s2"})
        assert any(e["name"] == "subscribed" for e in sio.get_received())

        sio.emit("sensor_data", {"sensor_id": "s2", "value": 41.5})
        events = sio.get_received()
        assert any(e["name"] == "sensor_update" for e in events)
        stored = mongodb.sensor_readings.find_one({"sensor_id": "s2"})
        assert stored is not None
        assert stored["value"] == 41.5
        sio.disconnect()


# ---------------------------------------------------------------------------
# Admin web sayfaları (app/admin/web.py)
# ---------------------------------------------------------------------------


class TestAdminWebPages:
    def test_dashboard_requires_admin_redirects_to_login(self, client):
        resp = client.get("/admin/dashboard")
        assert resp.status_code == 302
        assert resp.headers["Location"].endswith("/admin/login")

    def test_dashboard_renders_for_admin(self, client, admin_token):
        resp = client.get("/admin/dashboard", headers=auth_headers(admin_token))
        assert resp.status_code == 200

    @pytest.mark.parametrize(
        "path",
        ["/admin/users", "/admin/farms", "/admin/devices", "/admin/analytics"],
    )
    def test_shared_admin_pages_render(self, client, admin_token, path):
        resp = client.get(path, headers=auth_headers(admin_token))
        assert resp.status_code == 200

    def test_backup_page_renders(self, client, admin_token):
        resp = client.get("/admin/backup", headers=auth_headers(admin_token))
        assert resp.status_code == 200

    def test_audit_page_renders(self, client, admin_token, mongodb):
        mongodb.audit_logs.insert_one(
            {"action": "user.login", "timestamp": "2026-09-25T00:00:00"}
        )
        resp = client.get(
            "/admin/audit?action=user.login&page=abc",
            headers=auth_headers(admin_token),
        )
        assert resp.status_code == 200

    def test_health_page_and_api_render(self, client, admin_token):
        page = client.get("/admin/health", headers=auth_headers(admin_token))
        assert page.status_code == 200
        api = client.get("/admin/api/health")
        assert api.status_code == 200
        assert api.get_json()["mongo"] in ("ok", "down")

    def test_admin_pages_reject_non_admin(self, client, user_token):
        resp = client.get("/admin/users", headers=auth_headers(user_token))
        assert resp.status_code == 302
        assert resp.headers["Location"].endswith("/admin/login")


# ---------------------------------------------------------------------------
# IoT uçları (app/iot/routes.py)
# ---------------------------------------------------------------------------


class TestIotRoutes:
    def test_heartbeat_rejects_missing_content_type(self, client):
        # Flask'in strict get_json()'u: Content-Type yok -> 415 (handler'a girmez)
        resp = client.post("/api/iot/heartbeat", json=None)
        assert resp.status_code == 415

    def test_heartbeat_rejects_null_json_body(self, client):
        # JSON Content-Type + null govde -> handler'in "JSON body gerekli" dali
        resp = client.post(
            "/api/iot/heartbeat", data="null", content_type="application/json"
        )
        assert resp.status_code == 400
        assert "JSON" in resp.get_json()["error"]

    def test_heartbeat_requires_device_id(self, client):
        resp = client.post("/api/iot/heartbeat", json={"device_type": "esp32"})
        assert resp.status_code == 400
        assert "device_id" in resp.get_json()["error"]

    def test_heartbeat_rejects_unregistered_device(self, client):
        resp = client.post("/api/iot/heartbeat", json={"device_id": "hb-yok"})
        assert resp.status_code == 404
        assert resp.get_json()["data"]["authorized"] is False

    def test_heartbeat_requires_authorization(self, client, mongodb):
        mongodb.devices.insert_one({"device_id": "hb-yetkisiz"})
        resp = client.post("/api/iot/heartbeat", json={"device_id": "hb-yetkisiz"})
        assert resp.status_code == 403

    def test_heartbeat_updates_authorized_device(self, client, mongodb):
        mongodb.devices.insert_one(
            {
                "device_id": "hb-ok",
                "authorized": True,
                "device_name": "HB Sensör",
                "user_id": "6161c31c66b0c98abcf4c0f1",
            }
        )
        resp = client.post(
            "/api/iot/heartbeat",
            json={"device_id": "hb-ok", "battery_level": 77, "rssi": -55},
        )
        assert resp.status_code == 200
        body = resp.get_json()
        assert body["success"] is True
        assert body["data"]["commands"] == []
        assert mongodb.devices.find_one({"device_id": "hb-ok"})["battery_level"] == 77
        assert mongodb.heartbeats.count_documents({"device_id": "hb-ok"}) == 1

    def test_heartbeat_marks_device_online(self, client, mongodb):
        mongodb.devices.insert_one(
            {"device_id": "hb-offline", "authorized": True, "status": "offline"}
        )
        client.post("/api/iot/heartbeat", json={"device_id": "hb-offline"})
        assert (
            mongodb.devices.find_one({"device_id": "hb-offline"})["status"] == "online"
        )

    def test_iot_stats_requires_admin_role(self, client, user_token):
        forbidden = client.get("/api/iot/stats", headers=auth_headers(user_token))
        assert forbidden.status_code == 403

    def test_iot_stats_for_admin(self, client, mongodb, admin_token):
        mongodb.devices.insert_one(
            {"device_id": "stat-1", "status": "online", "battery_level": 90}
        )
        resp = client.get("/api/iot/stats", headers=auth_headers(admin_token))
        assert resp.status_code == 200
        data = resp.get_json()["data"]
        assert data["total"] == 1
        assert data["online"] == 1

    def test_iot_health_requires_auth(self, client):
        assert client.get("/api/iot/health").status_code == 401

    def test_iot_health_reports_status(self, client, mongodb, user_token):
        mongodb.devices.insert_one({"device_id": "health-1", "status": "online"})
        resp = client.get("/api/iot/health", headers=auth_headers(user_token))
        assert resp.status_code == 200
        data = resp.get_json()["data"]
        assert data["status"] in ("healthy", "degraded")
        assert data["stats"]["total"] == 1
        assert isinstance(data["stale_devices"], list)


# ---------------------------------------------------------------------------
# Upstream hata gövdesi (app/weather/api.py)
# ---------------------------------------------------------------------------


class _NonJsonResponse:
    def __init__(self, status_code):
        self.status_code = status_code

    def json(self):
        raise ValueError("govde JSON degil")

    def raise_for_status(self):
        return None


class TestWeatherErrorBody:
    def test_client_error_without_json_body(self):
        from app.weather.api import WeatherAPIError
        from app.weather.api import _check_response

        with pytest.raises(WeatherAPIError) as exc:
            _check_response(_NonJsonResponse(404), "Hava durumu")
        assert exc.value.status_code == 400
        assert "404" in str(exc.value)

    def test_server_error_without_json_body(self):
        from app.weather.api import WeatherAPIError
        from app.weather.api import _check_response

        with pytest.raises(WeatherAPIError) as exc:
            _check_response(_NonJsonResponse(503), "Tahmin")
        assert exc.value.status_code == 502

    def test_success_status_short_circuits(self):
        from app.weather.api import _check_response

        response = SimpleNamespace(status_code=200, json=lambda: {})
        assert _check_response(response, "Hava durumu") is None


# ---------------------------------------------------------------------------
# Push fallback (app/push/utils.py)
# ---------------------------------------------------------------------------


class TestPushImportFallback:
    def test_module_degrades_when_pywebpush_missing(self):
        import app.push.utils as push_utils

        # Paket bu ortamda kurulu mu? Beklenti buna gore degisir.
        available = importlib.util.find_spec("pywebpush") is not None

        missing = object()
        saved = sys.modules.get("pywebpush", missing)
        sys.modules["pywebpush"] = None  # import pywebpush -> ImportError
        try:
            importlib.reload(push_utils)
            assert push_utils._pywebpush is None
            assert push_utils.webpush is None
            assert push_utils._send_one({"endpoint": "https://x"}, None) is False
        finally:
            if saved is missing:
                sys.modules.pop("pywebpush", None)
            else:
                sys.modules["pywebpush"] = saved
            importlib.reload(push_utils)

        # Eski haline yalnizca paket gercekten kuruluysa doner; degilse
        # modul kalici olarak degrade kalmalidir.
        assert (push_utils._pywebpush is not None) is available
        assert (push_utils.webpush is not None) is available


# ---------------------------------------------------------------------------
# Swagger init fallback (app/__init__.py)
# ---------------------------------------------------------------------------


class TestSwaggerInitFallback:
    def test_create_app_survives_swagger_failure(self, caplog):
        import app.api.spec as spec

        def boom(_app):
            raise RuntimeError("swagger init patladi")

        with caplog.at_level(logging.WARNING, logger="app"):
            original = spec.init_swagger
            spec.init_swagger = boom
            try:
                from app import create_app

                built = create_app()
            finally:
                spec.init_swagger = original

        assert built is not None
        assert any("Swagger init atlandı" in r.getMessage() for r in caplog.records)
