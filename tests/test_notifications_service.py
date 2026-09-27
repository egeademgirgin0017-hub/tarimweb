"""app/services/notifications.py — bildirim üretim servisi testleri.

Kapsam: kullanıcı ayar/eşik çözümleme, e-posta/push gönderimi, bildirim
oluşturma (yeni + eski API), eşik kontrolü, cooldown ve sulama olayı.
"""

from datetime import UTC
from datetime import datetime

import pytest
from bson import ObjectId

from app.database import db
from app.services import notifications as notif


def _make_user(**overrides):
    """Test kullanıcısı ekle ve dokümanı döndür (app fixture DB'yi temizler)."""
    doc = {
        "name": "Bildirim Kullanıcısı",
        "email": "notif@ciftci.com",
        "role": "user",
        "settings": {
            "alert_soil_low": True,
            "alert_high_temp": True,
            "alert_irrigation_done": True,
            "email_on_alert": True,
        },
        "thresholds": {},
        "created_at": datetime.now(UTC).replace(tzinfo=None),
    }
    doc.update(overrides)
    doc["_id"] = db.users.insert_one(doc).inserted_id
    return doc


def _make_device(name="Test Sensör", token_hash=None):
    doc = {
        "device_name": name,
        "device_id": "dev-" + str(ObjectId()),
        "user_id": "u1",
        "status": "online",
        "created_at": datetime.now(UTC).replace(tzinfo=None),
    }
    if token_hash:
        doc["device_token_hash"] = token_hash
    doc["_id"] = db.devices.insert_one(doc).inserted_id
    return doc


@pytest.fixture()
def user(app):
    """Temiz DB üzerinde tek test kullanıcısı."""
    return _make_user()


# ---------------------------------------------------------------------------
# _user_settings
# ---------------------------------------------------------------------------
class TestUserSettings:
    def test_returns_stored_settings(self, user):
        settings = notif._user_settings(str(user["_id"]))
        assert settings["alert_soil_low"] is True

    def test_accepts_object_id_instance(self, user):
        assert notif._user_settings(user["_id"])["email_on_alert"] is True

    def test_invalid_id_returns_empty(self, user):
        assert notif._user_settings("legacy-token-xyz") == {}

    def test_missing_user_returns_empty(self, user):
        assert notif._user_settings(str(ObjectId())) == {}

    def test_user_without_settings_returns_empty(self, app):
        doc = _make_user(email="bos@ciftci.com")
        db.users.update_one({"_id": doc["_id"]}, {"$unset": {"settings": ""}})
        assert notif._user_settings(str(doc["_id"])) == {}


# ---------------------------------------------------------------------------
# _user_thresholds
# ---------------------------------------------------------------------------
class TestUserThresholds:
    def test_defaults_when_nothing_stored(self, user):
        thresholds = notif._user_thresholds(str(user["_id"]))
        assert thresholds["soil_low"] == 25
        assert thresholds["high_temp"] == 40
        assert thresholds["low_light"] == 50

    def test_valid_stored_value_is_used(self, user):
        db.users.update_one(
            {"_id": user["_id"]}, {"$set": {"thresholds": {"soil_low": 30}}}
        )
        assert notif._user_thresholds(str(user["_id"]))["soil_low"] == 30

    def test_out_of_range_value_falls_back(self, user):
        db.users.update_one(
            {"_id": user["_id"]}, {"$set": {"thresholds": {"soil_low": 999}}}
        )
        assert notif._user_thresholds(str(user["_id"]))["soil_low"] == 25

    def test_boolean_is_rejected(self, user):
        db.users.update_one(
            {"_id": user["_id"]}, {"$set": {"thresholds": {"soil_low": True}}}
        )
        assert notif._user_thresholds(str(user["_id"]))["soil_low"] == 25

    def test_invalid_user_id_uses_defaults(self, user):
        thresholds = notif._user_thresholds("legacy-token-xyz")
        assert thresholds["high_temp"] == 40


# ---------------------------------------------------------------------------
# send_email_notification
# ---------------------------------------------------------------------------
class TestSendEmailNotification:
    def test_returns_false_without_credentials(self, monkeypatch):
        monkeypatch.delenv("SMTP_USERNAME", raising=False)
        monkeypatch.delenv("SMTP_PASSWORD", raising=False)
        assert notif.send_email_notification("a@b.com", "Konu", "Mesaj") is False

    def test_sends_via_smtp(self, monkeypatch):
        sent = {}

        class _FakeSMTP:
            def __init__(self, server, port):
                sent["server"] = server
                sent["port"] = port

            def starttls(self):
                sent["tls"] = True

            def login(self, user, password):
                sent["login"] = user

            def send_message(self, msg):
                sent["message"] = msg

            def quit(self):
                sent["quit"] = True

        monkeypatch.setenv("SMTP_USERNAME", "user@test.local")
        monkeypatch.setenv("SMTP_PASSWORD", "dummy")
        monkeypatch.setattr(notif.smtplib, "SMTP", _FakeSMTP)

        assert notif.send_email_notification("a@b.com", "Konu", "Mesaj") is True
        assert sent["tls"] is True
        assert sent["quit"] is True
        assert sent["message"]["Subject"] == "[Tarım Platformu] Konu"

    def test_returns_false_when_smtp_raises(self, monkeypatch):
        monkeypatch.setenv("SMTP_USERNAME", "user@test.local")
        monkeypatch.setenv("SMTP_PASSWORD", "dummy")

        def _boom(*args, **kwargs):
            raise OSError("smtp down")

        monkeypatch.setattr(notif.smtplib, "SMTP", _boom)
        assert notif.send_email_notification("a@b.com", "Konu", "Mesaj") is False


# ---------------------------------------------------------------------------
# send_push_notification
# ---------------------------------------------------------------------------
class TestSendPushNotification:
    def test_success(self, monkeypatch):
        from app.services import push_service

        monkeypatch.setattr(
            push_service.PushService,
            "send_notification",
            staticmethod(lambda **kwargs: {"success": True}),
        )
        assert notif.send_push_notification("u1", "Başlık", "Gövde") is True

    def test_failure_returns_false(self, monkeypatch):
        from app.services import push_service

        def _boom(**kwargs):
            raise RuntimeError("push down")

        monkeypatch.setattr(
            push_service.PushService, "send_notification", staticmethod(_boom)
        )
        assert notif.send_push_notification("u1", "Başlık", "Gövde") is False


# ---------------------------------------------------------------------------
# _lookup_* yardımcıları
# ---------------------------------------------------------------------------
class TestLookups:
    def test_lookup_user_email_found(self, user):
        assert notif._lookup_user_email(str(user["_id"])) == "notif@ciftci.com"

    def test_lookup_user_email_missing_user(self, user):
        assert notif._lookup_user_email(str(ObjectId())) is None

    def test_lookup_user_email_invalid_id(self, user):
        assert notif._lookup_user_email("legacy-token-xyz") is None

    def test_lookup_device_name_none(self, user):
        assert notif._lookup_device_name(None) is None

    def test_lookup_device_name_by_object_id(self, user):
        device = _make_device(name="Tarla Sensörü")
        assert notif._lookup_device_name(str(device["_id"])) == "Tarla Sensörü"

    def test_lookup_device_name_accepts_object_id(self, user):
        device = _make_device(name="ObjId Sensör")
        assert notif._lookup_device_name(device["_id"]) == "ObjId Sensör"

    def test_lookup_device_name_by_token_hash(self, user):
        _make_device(name="Token Sensör", token_hash="raw-device-token")
        assert notif._lookup_device_name("raw-device-token") == "Token Sensör"

    def test_lookup_device_name_missing(self, user):
        assert notif._lookup_device_name("hic-bir-sey") is None


# ---------------------------------------------------------------------------
# _setting_enabled / _is_legacy_title_call
# ---------------------------------------------------------------------------
class TestHelpers:
    def test_setting_enabled_true(self):
        assert notif._setting_enabled({"x": True}, "x") is True

    def test_setting_enabled_missing_is_false(self):
        assert notif._setting_enabled({}, "x") is False

    def test_legacy_signature_detected(self):
        assert (
            notif._is_legacy_title_call("Başlık", "mesaj", "warning", None, None)
            is True
        )

    def test_new_signature_not_legacy(self):
        assert notif._is_legacy_title_call("soil_low", None, None, None, None) is False


# ---------------------------------------------------------------------------
# create_notification
# ---------------------------------------------------------------------------
class TestCreateNotification:
    def test_creates_document_for_alert_type(self, user, monkeypatch):
        from app.services import websocket

        broadcast = []
        monkeypatch.setattr(
            websocket,
            "broadcast_notification",
            lambda uid, payload: broadcast.append(uid),
        )
        monkeypatch.setattr(
            "app.email_templates.send_alert_email", lambda *a, **k: True
        )

        result = notif.create_notification(
            str(user["_id"]), "soil_low", value=10.0, threshold=25
        )
        doc = db.notifications.find_one({"_id": result.inserted_id})
        assert doc["type"] == "soil_low"
        assert doc["title"] == "Toprak nemi düşük"
        assert doc["severity"] == "warning"
        assert doc["read"] is False
        assert broadcast == [str(user["_id"])]

    def test_legacy_call_signature(self, user, monkeypatch):
        from app.services import websocket

        monkeypatch.setattr(websocket, "broadcast_notification", lambda *a, **k: None)

        result = notif.create_notification(
            str(user["_id"]), "Eski Başlık", "Eski mesaj", "warning"
        )
        doc = db.notifications.find_one({"_id": result.inserted_id})
        assert doc["title"] == "Eski Başlık"
        assert doc["message"] == "Eski mesaj"
        assert doc["type"] == "warning"

    def test_websocket_failure_is_logged(self, user, monkeypatch):
        from app.services import websocket

        def _boom(*args, **kwargs):
            raise RuntimeError("ws down")

        monkeypatch.setattr(websocket, "broadcast_notification", _boom)
        monkeypatch.setattr(
            "app.email_templates.send_alert_email", lambda *a, **k: True
        )

        result = notif.create_notification(
            str(user["_id"]), "high_temp", value=45.0, threshold=40
        )
        assert (
            db.notifications.find_one({"_id": result.inserted_id})["type"]
            == "high_temp"
        )

    def test_warning_without_user_email_uses_alert_email(self, app, monkeypatch):
        from app.services import websocket

        sent = []
        monkeypatch.setenv("ALERT_EMAIL", "ops@toprak.local")
        monkeypatch.setattr(websocket, "broadcast_notification", lambda *a, **k: None)
        monkeypatch.setattr(
            notif, "send_email_notification", lambda to, s, m: sent.append(to) or True
        )

        notif.create_notification(
            str(ObjectId()), "soil_low", severity="warning", value=5.0, threshold=25
        )
        assert sent == ["ops@toprak.local"]

    def test_info_severity_does_not_send_email(self, user, monkeypatch):
        from app.services import websocket

        sent = []
        monkeypatch.setattr(websocket, "broadcast_notification", lambda *a, **k: None)
        monkeypatch.setattr(
            notif, "send_email_notification", lambda to, s, m: sent.append(to) or True
        )

        notif.create_notification(
            str(user["_id"]), "bilgi", title="Selam", message="Merhaba"
        )
        assert sent == []


# ---------------------------------------------------------------------------
# check_threshold_alerts (eski API) — 9.31'de KALDIRILDI
# ---------------------------------------------------------------------------
# Fonksiyon `{sensor_type, value}` (ölü şema) bekliyordu ve hiçbir üretim
# yolu çağırmıyordu; yaşayan karşılığı `evaluate_reading` (kullanıcı
# eşiği + cooldown uygular). Buradaki 8 test yalnız o ölü yolu ölçtüğü
# için silindi; karşılığı olan TestEvaluateReading zaten geniş kapsamlı.
# Kapatılan davranışlar: "eşik aşılınca bildirim oluşur", "bool/string
# değer yok sayılır", "user_id yoksa atlanır" — hepsi evaluate_reading
# testlerinde kanonik şemayla zaten var.


class TestDeadSchemaRemoved:
    """9.31: ölü şema yolları yeniden gelmemeli.

    `check_threshold_alerts` ve `DEFAULT_THRESHOLDS` kaldırıldı: ikisi de
    `{sensor_type, value}` biçimindeki **ölü şemayı** bekliyordu ve hiçbir
    üretim yolu çağırmıyordu. Yanlış şemayla import edilip çağrılırsa
    sessizce 0 bildirim üretirdi (9.20'nin hastalık sınıfı).
    """

    def test_check_threshold_alerts_yok(self):
        assert not hasattr(
            notif, "check_threshold_alerts"
        ), "ölü şema fonksiyonu geri geldi — hiçbir üretim yolu çağırmıyor"

    def test_default_thresholds_yok(self):
        """Eşik varsayılanı tek kaynaktan gelmeli (`ALERT_TYPES[...]["threshold"]`).

        İki ayrı eşik sözlüğü, biri diğerini sessizce geçersiz kılabilirdi.
        """
        assert not hasattr(
            notif, "DEFAULT_THRESHOLDS"
        ), "ikincil eşik kaynağı geri geldi"
        for ntype, template in notif.ALERT_TYPES.items():
            assert "threshold" in template, f"{ntype} için eşik tanımlı değil"

    def test_uretim_yollari_sensor_type_kullanmiyor(self):
        """Üretim yolları `sensor_type` alanını kullanmamalı (ölü şema).

        Kanonik şema geniş satırdır: `soil_moisture`/`temperature`/`light`.
        """
        import ast
        import inspect

        from app.iot import routes as iot_routes
        from app.sensors import routes as sensors_routes

        for module in (notif, iot_routes, sensors_routes):
            tree = ast.parse(inspect.getsource(module))
            for node in ast.walk(tree):
                if isinstance(node, ast.Constant) and node.value == "sensor_type":
                    pytest.fail(
                        f"{module.__name__} ölü şema alanını kullanıyor: sensor_type"
                    )


# ---------------------------------------------------------------------------
# evaluate_reading
# ---------------------------------------------------------------------------
class TestEvaluateReading:
    def _silence(self, monkeypatch):
        from app.services import websocket

        monkeypatch.setattr(websocket, "broadcast_notification", lambda *a, **k: None)
        monkeypatch.setattr(
            "app.email_templates.send_alert_email", lambda *a, **k: True
        )

    def test_disabled_setting_skips(self, user, monkeypatch):
        self._silence(monkeypatch)
        db.users.update_one(
            {"_id": user["_id"]}, {"$set": {"settings": {"alert_soil_low": False}}}
        )
        assert (
            notif.evaluate_reading(str(user["_id"]), None, None, {"soil_moisture": 5})
            == []
        )

    def test_creates_when_soil_low_triggered(self, user, monkeypatch):
        self._silence(monkeypatch)
        ids = notif.evaluate_reading(str(user["_id"]), None, None, {"soil_moisture": 5})
        assert len(ids) == 1
        assert db.notifications.count_documents({}) == 1

    def test_high_temp_triggers_without_setting_gate(self, user, monkeypatch):
        self._silence(monkeypatch)
        ids = notif.evaluate_reading(str(user["_id"]), None, None, {"temperature": 45})
        assert len(ids) == 1

    def test_cooldown_blocks_duplicate(self, user, monkeypatch):
        self._silence(monkeypatch)
        first = notif.evaluate_reading(
            str(user["_id"]), None, None, {"temperature": 45}
        )
        second = notif.evaluate_reading(
            str(user["_id"]), None, None, {"temperature": 46}
        )
        assert len(first) == 1
        assert second == []

    def test_none_values_are_skipped(self, user, monkeypatch):
        self._silence(monkeypatch)
        assert (
            notif.evaluate_reading(
                str(user["_id"]), None, None, {"soil_moisture": None}
            )
            == []
        )

    def test_with_device_id_looks_up_name(self, user, monkeypatch):
        self._silence(monkeypatch)
        device = _make_device(name="Vana Sensörü")
        ids = notif.evaluate_reading(
            str(user["_id"]), str(device["_id"]), None, {"temperature": 50}
        )
        assert len(ids) == 1


# ---------------------------------------------------------------------------
# record_irrigation_event
# ---------------------------------------------------------------------------
class TestRecordIrrigationEvent:
    def test_opened_event(self, user):
        valve = {"_id": ObjectId(), "name": "Vana 1", "farm_id": "f1"}
        notification_id = notif.record_irrigation_event(str(user["_id"]), valve, "açık")
        doc = db.notifications.find_one({"_id": ObjectId(notification_id)})
        assert doc["title"] == "Sulama başladı"
        assert doc["type"] == "irrigation_started"
        assert doc["severity"] == "info"

    def test_closed_event(self, user):
        valve = {"_id": ObjectId(), "name": "Vana 2", "farm_id": "f1"}
        notification_id = notif.record_irrigation_event(
            str(user["_id"]), valve, "kapalı"
        )
        doc = db.notifications.find_one({"_id": ObjectId(notification_id)})
        assert doc["title"] == "Sulama tamamlandı"
        assert doc["type"] == "irrigation_done"

    def test_unknown_status_returns_none(self, user):
        valve = {"_id": ObjectId(), "name": "Vana 3"}
        assert (
            notif.record_irrigation_event(str(user["_id"]), valve, "yarı-açık") is None
        )

    def test_disabled_setting_returns_none(self, user):
        db.users.update_one(
            {"_id": user["_id"]},
            {"$set": {"settings": {"alert_irrigation_done": False}}},
        )
        valve = {"_id": ObjectId(), "name": "Vana 4"}
        assert notif.record_irrigation_event(str(user["_id"]), valve, "açık") is None
