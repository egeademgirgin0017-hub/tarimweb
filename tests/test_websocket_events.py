"""WebSocket olay (SocketIO event) handler testleri — app/services/websocket.py.

`connect` / `disconnect` / `subscribe_device` akışları
`tests/test_weather_images_ws.py` içinde; burada kalan handler'lar gerçek
SocketIO test client ile sınanır: authenticate, farm/sensor abonelikleri
(sahiplik kontrollü), sensor_data kaydı ve eşik alarmı.

Not: Farm sahipliği üretim şemasıyla kurulur — `POST /api/farms` kaydı
`_id: ObjectId + user_id: str` yazar; `_owns_farm` bu kombinasyonu tanımalıdır.
"""

from types import SimpleNamespace
from unittest.mock import patch

import pytest

from tests.conftest import auth_headers
from tests.conftest import login_and_token
from tests.conftest import register_device_and_token
from tests.conftest import register_user


@pytest.fixture()
def user_token(client):
    """Taze kullanıcı kaydı + JWT (her testte aynı e-posta yeniden oluşturulur)."""
    register_user(client)
    return login_and_token(client)


def _sio(app, token=None):
    """SocketIO test client (token query string ile bağlanır)."""
    from app.services.websocket import socketio

    qs = f"?token={token}" if token else ""
    return socketio.test_client(app, query_string=qs)


def _first(msgs, name):
    """Alınan mesajlar içinden ilk eşleşeni döndür."""
    return next((m for m in msgs if m["name"] == name), None)


def _create_farm(client, headers, name="WS Tarla"):
    """Üretim akışıyla (API) tarla oluştur ve farm_id döndür."""
    resp = client.post(
        "/api/farms",
        json={"name": name, "city": "Konya", "latitude": 37.87, "longitude": 32.48},
        headers=headers,
    )
    assert resp.status_code == 201
    return resp.get_json()["farm_id"]


class TestWsAuthenticateEvent:
    """`authenticate` olayı: eksik/geçersiz/geçerli token."""

    def test_authenticate_requires_token(self, app, client, user_token):
        sio = _sio(app, user_token)
        sio.get_received()

        sio.emit("authenticate", {})

        msg = _first(sio.get_received(), "error")
        assert msg is not None and msg["args"][0]["message"] == "Token required"
        sio.disconnect()

    def test_authenticate_rejects_invalid_token(self, app, client, user_token):
        sio = _sio(app, user_token)
        sio.get_received()

        sio.emit("authenticate", {"token": "gecersiz.token.burda"})

        msg = _first(sio.get_received(), "error")
        assert msg is not None and msg["args"][0]["message"] == "Invalid token"
        sio.disconnect()

    def test_authenticate_accepts_valid_token(self, app, client, user_token):
        sio = _sio(app, user_token)
        sio.get_received()

        sio.emit("authenticate", {"token": user_token})

        msg = _first(sio.get_received(), "authenticated")
        assert msg is not None
        assert msg["args"][0]["status"] == "ok"
        sio.disconnect()


class TestWsFarmSubscription:
    """`subscribe_farm` / `unsubscribe_farm` akışları (sahiplik kontrollü)."""

    def test_subscribe_farm_authorized_then_unsubscribe(
        self, app, client, user_token, mongodb
    ):
        headers = auth_headers(user_token)
        farm_id = _create_farm(client, headers)
        # Üretim şeması doğrulaması: _id ObjectId, user_id str
        farm_doc = mongodb.farms.find_one({"name": "WS Tarla"})
        assert farm_doc is not None and isinstance(farm_doc["user_id"], str)

        sio = _sio(app, user_token)
        sio.get_received()

        sio.emit("subscribe_farm", {"farm_id": farm_id})
        msg = _first(sio.get_received(), "subscribed")
        assert msg is not None and msg["args"][0]["farm_id"] == farm_id

        sio.emit("unsubscribe_farm", {"farm_id": farm_id})
        msg = _first(sio.get_received(), "unsubscribed")
        assert msg is not None and msg["args"][0]["room"] == f"farm_{farm_id}"

        # farm_id yoksa sessizce dönülür (olay yayınlanmaz)
        sio.emit("unsubscribe_farm", {})
        assert sio.get_received() == []
        sio.disconnect()

    def test_subscribe_farm_error_paths(self, app, client, user_token):
        sio = _sio(app, user_token)
        sio.get_received()

        # Başkasının/var olmayan tarla → Forbidden
        sio.emit("subscribe_farm", {"farm_id": "6161c31c66b0c98abcf4c0f0"})
        msg = _first(sio.get_received(), "error")
        assert msg["args"][0]["message"] == "Forbidden: farm size ait değil"

        # farm_id yok → hata
        sio.emit("subscribe_farm", {})
        msg = _first(sio.get_received(), "error")
        assert msg["args"][0]["message"] == "farm_id required"

        # Kullanıcı çözülemezse → Unauthorized
        with patch("app.services.websocket._ws_user_id", return_value=None):
            sio.emit("subscribe_farm", {"farm_id": "abc"})
        msg = _first(sio.get_received(), "error")
        assert msg["args"][0]["message"] == "Unauthorized"
        sio.disconnect()


class TestWsSensorSubscription:
    """`subscribe_sensor` akışı (cihaz sahipliği kontrollü)."""

    def test_subscribe_sensor_authorized(self, app, client, user_token):
        device = register_device_and_token(client, user_token)
        sensor_id = device["device_id"]

        sio = _sio(app, user_token)
        sio.get_received()

        sio.emit("subscribe_sensor", {"sensor_id": sensor_id})

        msg = _first(sio.get_received(), "subscribed")
        assert msg is not None
        assert msg["args"][0]["sensor_id"] == sensor_id
        sio.disconnect()

    def test_subscribe_sensor_error_paths(self, app, client, user_token):
        sio = _sio(app, user_token)
        sio.get_received()

        sio.emit("subscribe_sensor", {"sensor_id": "yabanci-cihaz"})
        msg = _first(sio.get_received(), "error")
        assert msg["args"][0]["message"] == "Forbidden: cihaz size ait değil"

        sio.emit("subscribe_sensor", {})
        msg = _first(sio.get_received(), "error")
        assert msg["args"][0]["message"] == "sensor_id required"

        with patch("app.services.websocket._ws_user_id", return_value=None):
            sio.emit("subscribe_sensor", {"sensor_id": "x"})
        msg = _first(sio.get_received(), "error")
        assert msg["args"][0]["message"] == "Unauthorized"
        sio.disconnect()


class TestWsSensorDataEvent:
    """`sensor_data` olayı: kayıt, doğrulama ve eşik alarmları."""

    def test_sensor_data_stores_reading(self, app, client, user_token, mongodb):
        sio = _sio(app, user_token)
        sio.get_received()

        sio.emit("sensor_data", {"sensor_id": "ws-sensor-1", "value": 42.5})

        reading = mongodb.sensor_readings.find_one({"sensor_id": "ws-sensor-1"})
        assert reading is not None and reading["value"] == 42.5
        sio.disconnect()

    def test_sensor_data_requires_sensor_id_and_value(self, app, client, user_token):
        sio = _sio(app, user_token)
        sio.get_received()

        sio.emit("sensor_data", {"sensor_id": "ws-sensor-2"})

        msg = _first(sio.get_received(), "error")
        assert msg["args"][0]["message"] == "sensor_id and value required"
        sio.disconnect()

    def test_sensor_data_threshold_alerts(self, app, client, user_token, mongodb):
        mongodb.sensors.insert_one(
            {
                "_id": "ws-sensor-thr",
                "name": "WS Sensör",
                "min_threshold": 10,
                "max_threshold": 50,
                "farm_id": "farm-ws-1",
            }
        )

        sio = _sio(app, user_token)
        sio.get_received()

        sio.emit("sensor_data", {"sensor_id": "ws-sensor-thr", "value": 5})
        below = mongodb.alerts.find_one(
            {"sensor_id": "ws-sensor-thr", "type": "below_minimum"}
        )
        assert below is not None and below["threshold"] == 10

        sio.emit("sensor_data", {"sensor_id": "ws-sensor-thr", "value": 80})
        above = mongodb.alerts.find_one(
            {"sensor_id": "ws-sensor-thr", "type": "above_maximum"}
        )
        assert above is not None and above["threshold"] == 50

        # Yalnız üst eşiği tanımlı sensör + aralık içi değer → alarm yok
        mongodb.sensors.insert_one(
            {"_id": "ws-sensor-max-only", "name": "Max Sensör", "max_threshold": 40}
        )
        sio.emit("sensor_data", {"sensor_id": "ws-sensor-max-only", "value": 30})
        assert mongodb.alerts.count_documents({"sensor_id": "ws-sensor-max-only"}) == 0
        sio.disconnect()

    def test_sensor_data_without_threshold_doc_emits_nothing(
        self, app, client, user_token, mongodb
    ):
        sio = _sio(app, user_token)
        sio.get_received()

        sio.emit("sensor_data", {"sensor_id": "ws-sensor-unknown", "value": 1})

        assert mongodb.alerts.count_documents({}) == 0
        sio.disconnect()


class TestWsDeviceSubscriptionErrors:
    """`subscribe_device` / `unsubscribe_device` hata yolları."""

    def test_subscribe_device_error_paths(self, app, client, user_token):
        sio = _sio(app, user_token)
        sio.get_received()

        sio.emit("subscribe_device", {"device_id": "yabanci-cihaz"})
        msg = _first(sio.get_received(), "error")
        assert msg["args"][0]["message"] == "Forbidden: cihaz size ait değil"

        sio.emit("subscribe_device", {})
        msg = _first(sio.get_received(), "error")
        assert msg["args"][0]["message"] == "device_id required"

        with patch("app.services.websocket._ws_user_id", return_value=None):
            sio.emit("subscribe_device", {"device_id": "x"})
        msg = _first(sio.get_received(), "error")
        assert msg["args"][0]["message"] == "Unauthorized"
        sio.disconnect()

    def test_unsubscribe_device_without_id_is_silent(self, app, client, user_token):
        sio = _sio(app, user_token)
        sio.get_received()

        sio.emit("unsubscribe_device", {})

        assert sio.get_received() == []
        sio.disconnect()


class TestOwnershipHelpers:
    """`_owns_farm` / `_owns_device` şema varyantları ve sorgu hata yolları."""

    def test_owns_farm_matches_legacy_objectid_user_id(self, mongodb):
        from bson import ObjectId

        from app.services.websocket import _owns_farm

        user_oid = ObjectId()
        farm_id = mongodb.farms.insert_one(
            {"_id": ObjectId(), "user_id": user_oid, "name": "legacy farm"}
        ).inserted_id

        assert _owns_farm(mongodb, str(farm_id), str(user_oid)) is True

    def test_owns_farm_query_failure_returns_false(self):
        from pymongo.errors import PyMongoError

        from app.services.websocket import _owns_farm

        class _RaisingFarms:
            @staticmethod
            def find_one(_query):
                raise PyMongoError("mongo down")

        fake_db = SimpleNamespace(farms=_RaisingFarms())

        # Geçersiz id + sorgu hatası → tüm varyantlar denenir, False döner.
        assert _owns_farm(fake_db, "gecersiz-id", "gecersiz-user") is False

    def test_owns_device_matches_objectid_variants(self, mongodb):
        from bson import ObjectId

        from app.services.websocket import _owns_device

        device_oid = ObjectId()
        mongodb.devices.insert_one(
            {"_id": device_oid, "device_id": "custom-device-1", "user_id": "user-1"}
        )

        # _id ObjectId + user_id str eşleşir
        assert _owns_device(mongodb, str(device_oid), "user-1") is True
        # _id ObjectId + user_id ObjectId → eşleşmez, arama yine de denenir
        assert _owns_device(mongodb, str(device_oid), str(ObjectId())) is False

    def test_owns_device_query_failure_returns_false(self):
        from pymongo.errors import PyMongoError

        from app.services.websocket import _owns_device

        class _RaisingDevices:
            @staticmethod
            def find_one(_query):
                raise PyMongoError("mongo down")

        fake_db = SimpleNamespace(devices=_RaisingDevices())

        assert _owns_device(fake_db, "gecersiz-id", "gecersiz-user") is False
