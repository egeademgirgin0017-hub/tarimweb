"""`app/iot/comms_api.py::get_device_status` (GET) dal kapsam testleri.

Bu route (cihaz durumu + son haberleşme bilgisi sorgulama) önceki testlerde
hiç doğrudan kapsanmamıştı. `comms_api.py` 491 satırlık büyük bir modül olup
route'ları birden fazla test dosyasına yayılmıştı; burada **yalnız** eksik
kalan `get_device_status` route'unun her dalı hedeflenir:

- cihaz bulunamadı (auth reddi / başkasının cihazı)
- cihaz bulundu → tüm iletişim alanları + son kritik olay (200)

Pattern (bkz. test_api_coverage_gap.py): `comms_api.db` ve `security.db`
global'leri `create_app` dışında None olduğundan, izole bir Flask app'e
blueprint kaydedip modül `db`'lerini `mongodb` ile patch'liyoruz.
"""

from unittest.mock import patch

from app.core.security import hash_device_token


def _fresh_app():
    """comms_api blueprint'ini taşıyan izole bir test Flask app'i."""
    from flask import Flask

    from app.iot.comms_api import iot_bp

    app = Flask(__name__)
    app.config["TESTING"] = True
    app.register_blueprint(iot_bp)
    return app


def _register_device(db, device_id, token, **extra):
    db.devices.insert_one(
        {
            "device_id": device_id,
            "device_token_hash": hash_device_token(token),
            "name": "ESP32",
            **extra,
        }
    )
    return {"device-token": token}


class TestGetDeviceStatus:
    """GET /api/iot/devices/<device_id>/status."""

    def test_requires_device_token(self, mongodb):
        app = _fresh_app()
        with (
            patch("app.iot.comms_api.db", mongodb),
            patch("app.core.security.db", mongodb),
        ):
            resp = app.test_client().get("/api/iot/devices/dev-1/status")
        assert resp.status_code == 401

    def test_other_devices_device_forbidden(self, mongodb):
        # device_auth_required, token sahibinin device_id'si ile URL'deki
        # device_id eşleşmeli; başkasının cihazı → 403 (route 200'e ulaşmaz).
        mongodb.devices.delete_many({})
        app = _fresh_app()
        token = "status-token"
        headers = _register_device(mongodb, "dev-1", token)

        with (
            patch("app.iot.comms_api.db", mongodb),
            patch("app.core.security.db", mongodb),
        ):
            resp = app.test_client().get(
                "/api/iot/devices/BASKA-CIHAZ/status", headers=headers
            )
        assert resp.status_code == 403

    def test_returns_communication_fields(self, mongodb):
        mongodb.devices.delete_many({})
        mongodb.critical_events.delete_many({})
        app = _fresh_app()
        token = "status-ok-token"
        headers = _register_device(
            mongodb,
            "dev-ok",
            token,
            status="online",
            battery_level=77,
            signal_strength=-58,
            communication_method="wifi",
            firmware_version="2.1.0",
            uptime_seconds=12345,
            local_storage_usage=0.42,
            pending_sync_count=3,
        )

        with (
            patch("app.iot.comms_api.db", mongodb),
            patch("app.core.security.db", mongodb),
        ):
            resp = app.test_client().get(
                "/api/iot/devices/dev-ok/status", headers=headers
            )

        assert resp.status_code == 200
        body = resp.get_json()
        assert body["device_id"] == "dev-ok"
        assert body["status"] == "online"
        assert body["battery_level"] == 77
        assert body["signal_strength"] == -58
        assert body["communication_method"] == "wifi"
        assert body["firmware_version"] == "2.1.0"
        assert body["uptime_seconds"] == 12345
        assert body["local_storage_usage"] == 0.42
        assert body["pending_sync_count"] == 3

    def test_includes_last_critical_event(self, mongodb):
        mongodb.devices.delete_many({})
        mongodb.critical_events.delete_many({})
        app = _fresh_app()
        token = "status-ev-token"
        headers = _register_device(mongodb, "dev-ev", token, status="online")

        from datetime import datetime

        mongodb.critical_events.insert_one(
            {
                "device_id": "dev-ev",
                "event_type": "low_battery",
                "timestamp": datetime(2024, 6, 1, 12, 0, 0),
            }
        )

        with (
            patch("app.iot.comms_api.db", mongodb),
            patch("app.core.security.db", mongodb),
        ):
            resp = app.test_client().get(
                "/api/iot/devices/dev-ev/status", headers=headers
            )

        assert resp.status_code == 200
        body = resp.get_json()
        # Son kritik olay eşlik eder.
        assert body["last_critical_event"] is not None
        assert body["last_critical_event"]["event_type"] == "low_battery"

    def test_last_critical_event_null_when_none(self, mongodb):
        mongodb.devices.delete_many({})
        mongodb.critical_events.delete_many({})
        app = _fresh_app()
        token = "status-noev-token"
        headers = _register_device(mongodb, "dev-noev", token, status="offline")

        with (
            patch("app.iot.comms_api.db", mongodb),
            patch("app.core.security.db", mongodb),
        ):
            resp = app.test_client().get(
                "/api/iot/devices/dev-noev/status", headers=headers
            )

        assert resp.status_code == 200
        body = resp.get_json()
        # Kritik olay yok → None (or None dalı).
        assert body["last_critical_event"] is None

    def test_pending_sync_count_defaults_to_zero(self, mongodb):
        # pending_sync_count alanı hiç yoksa varsayılan 0 döner.
        mongodb.devices.delete_many({})
        app = _fresh_app()
        token = "status-nocount-token"
        headers = _register_device(mongodb, "dev-nocount", token, status="online")

        with (
            patch("app.iot.comms_api.db", mongodb),
            patch("app.core.security.db", mongodb),
        ):
            resp = app.test_client().get(
                "/api/iot/devices/dev-nocount/status", headers=headers
            )

        assert resp.status_code == 200
        assert resp.get_json()["pending_sync_count"] == 0

    def test_mongo_error_returns_400(self, mongodb):
        # Route'un kendi sorgusu (device_id) PyMongoError verirse → 400.
        # Auth sorgusu (device_token_hash) normal çalışmalı; aksi halde
        # route'a hiç ulaşılmaz (pymongo find_one, find üzerinden gider).
        mongodb.devices.delete_many({})
        app = _fresh_app()
        token = "status-err-token"
        headers = _register_device(mongodb, "dev-err", token)

        from pymongo.errors import PyMongoError

        real_find_one = type(mongodb.devices).find_one

        def _flaky(filt, *args, **kwargs):
            if "device_id" in filt:
                raise PyMongoError("boom")
            return real_find_one(mongodb.devices, filt, *args, **kwargs)

        with (
            patch("app.iot.comms_api.db", mongodb),
            patch("app.core.security.db", mongodb),
        ):
            with patch.object(type(mongodb.devices), "find_one", side_effect=_flaky):
                resp = app.test_client().get(
                    "/api/iot/devices/dev-err/status", headers=headers
                )
        assert resp.status_code == 400
        assert resp.get_json()["status"] == "error"

    def test_device_not_found_returns_404(self, mongodb):
        """Auth geçer ama devices kaydı yoksa (silinmiş cihaz) → 404.

        `device_auth_required` token hash ile (`security.db`) cihazı doğrular;
        route ise `db.devices.find_one({"device_id": ...})` ile kendi kaydını
        arar. Auth sorgusu (token_hash) başarılı ama route'un device_id sorgusu
        None dönerse (kayıt sonradan silinmiş) route 404 döner (satır 418).
        """
        mongodb.devices.delete_many({})
        app = _fresh_app()
        token = "status-gone-token"
        headers = _register_device(mongodb, "dev-gone", token)

        real_find_one = type(mongodb.devices).find_one

        def _flaky(filt, *args, **kwargs):
            # Route'un device_id sorgusu boş döner; auth (token_hash) normal.
            if "device_id" in filt:
                return None
            return real_find_one(mongodb.devices, filt, *args, **kwargs)

        with (
            patch("app.iot.comms_api.db", mongodb),
            patch("app.core.security.db", mongodb),
        ):
            with patch.object(type(mongodb.devices), "find_one", side_effect=_flaky):
                resp = app.test_client().get(
                    "/api/iot/devices/dev-gone/status", headers=headers
                )

        assert resp.status_code == 404
        assert resp.get_json()["message"] == "Device not found"


class TestGetSyncHistory:
    """GET /api/iot/devices/<device_id>/sync-history."""

    def test_requires_device_token(self, mongodb):
        app = _fresh_app()
        with (
            patch("app.iot.comms_api.db", mongodb),
            patch("app.core.security.db", mongodb),
        ):
            resp = app.test_client().get("/api/iot/devices/dev-1/sync-history")
        assert resp.status_code == 401

    def test_other_devices_device_forbidden(self, mongodb):
        mongodb.devices.delete_many({})
        app = _fresh_app()
        token = "synchist-token"
        headers = _register_device(mongodb, "dev-1", token)

        with (
            patch("app.iot.comms_api.db", mongodb),
            patch("app.core.security.db", mongodb),
        ):
            resp = app.test_client().get(
                "/api/iot/devices/BASKA-CIHAZ/sync-history", headers=headers
            )
        assert resp.status_code == 403

    def test_empty_history_returns_empty_list(self, mongodb):
        mongodb.devices.delete_many({})
        mongodb.sync_history.delete_many({})
        app = _fresh_app()
        token = "synchist-empty"
        headers = _register_device(mongodb, "dev-sh", token)

        with (
            patch("app.iot.comms_api.db", mongodb),
            patch("app.core.security.db", mongodb),
        ):
            resp = app.test_client().get(
                "/api/iot/devices/dev-sh/sync-history", headers=headers
            )

        assert resp.status_code == 200
        assert resp.get_json()["syncs"] == []

    def test_sorted_limited_and_id_stringified(self, mongodb):
        mongodb.devices.delete_many({})
        mongodb.sync_history.delete_many({})
        app = _fresh_app()
        token = "synchist-data"
        headers = _register_device(mongodb, "dev-sh2", token)

        from datetime import datetime

        # 3 kayıt, artan zaman sırasıyla; sıralama -1 (desc) test edilmeli.
        for i in range(3):
            mongodb.sync_history.insert_one(
                {
                    "device_id": "dev-sh2",
                    "status": "success" if i else "failed",
                    "timestamp": datetime(2024, 6, 1, 10 + i, 0, 0),
                }
            )

        with (
            patch("app.iot.comms_api.db", mongodb),
            patch("app.core.security.db", mongodb),
        ):
            # Varsayılan limit 50 → üçü de gelir, en yeni başta.
            resp = app.test_client().get(
                "/api/iot/devices/dev-sh2/sync-history", headers=headers
            )

        assert resp.status_code == 200
        syncs = resp.get_json()["syncs"]
        assert len(syncs) == 3
        assert syncs[0]["status"] == "success"  # timestamp -1 sıralama
        assert syncs[-1]["status"] == "failed"
        assert all(isinstance(s["_id"], str) for s in syncs)

    def test_limit_param_is_honored(self, mongodb):
        mongodb.devices.delete_many({})
        mongodb.sync_history.delete_many({})
        app = _fresh_app()
        token = "synchist-limit"
        headers = _register_device(mongodb, "dev-sh3", token)

        from datetime import datetime

        for i in range(5):
            mongodb.sync_history.insert_one(
                {
                    "device_id": "dev-sh3",
                    "status": f"s{i}",
                    "timestamp": datetime(2024, 6, 1, 10 + i, 0, 0),
                }
            )

        with (
            patch("app.iot.comms_api.db", mongodb),
            patch("app.core.security.db", mongodb),
        ):
            resp = app.test_client().get(
                "/api/iot/devices/dev-sh3/sync-history?limit=2", headers=headers
            )

        assert resp.status_code == 200
        syncs = resp.get_json()["syncs"]
        assert len(syncs) == 2
        # En yeni iki kayıt: s4 (10+4) ve s3 (10+3).
        assert [s["status"] for s in syncs] == ["s4", "s3"]

    def test_only_requested_device_returned(self, mongodb):
        mongodb.devices.delete_many({})
        mongodb.sync_history.delete_many({})
        app = _fresh_app()
        token = "synchist-iso"
        headers = _register_device(mongodb, "dev-sh4", token)

        from datetime import datetime

        mongodb.sync_history.insert_one(
            {"device_id": "dev-sh4", "status": "ok", "timestamp": datetime(2024, 6, 1)}
        )
        mongodb.sync_history.insert_one(
            {
                "device_id": "BASKA",
                "status": "nope",
                "timestamp": datetime(2024, 6, 2),
            }
        )

        with (
            patch("app.iot.comms_api.db", mongodb),
            patch("app.core.security.db", mongodb),
        ):
            resp = app.test_client().get(
                "/api/iot/devices/dev-sh4/sync-history", headers=headers
            )

        assert resp.status_code == 200
        syncs = resp.get_json()["syncs"]
        assert len(syncs) == 1
        assert syncs[0]["status"] == "ok"

    def test_mongo_error_returns_400(self, mongodb):
        # Route'un sync_history sorgusu patlarsa → 400. Auth (devices
        # tablosu) etkilenmemeli — sadece sync_history filtresi kırılır.
        from types import SimpleNamespace

        from pymongo.errors import PyMongoError

        mongodb.devices.delete_many({})
        app = _fresh_app()
        token = "synchist-err"
        headers = _register_device(mongodb, "dev-sh5", token)

        class _BoomColl:
            def find(self, filt, *args, **kwargs):
                raise PyMongoError("boom")

        # pymongo her `db.sync_history` erişiminde yeni Collection üretir;
        # bu yüzden db'ni tamamen sahte bir adla değiştiriyoruz. Auth ayrı
        # modülde (app.core.security.db) çalışır — gerçek mongodb kalır.
        fake_db = SimpleNamespace(sync_history=_BoomColl())
        with (
            patch("app.iot.comms_api.db", fake_db),
            patch("app.core.security.db", mongodb),
        ):
            resp = app.test_client().get(
                "/api/iot/devices/dev-sh5/sync-history", headers=headers
            )
        assert resp.status_code == 400
        assert resp.get_json()["status"] == "error"


class TestUpdateDeviceStatus:
    """PUT /api/iot/devices/<device_id>/status — cihaz durumu/telemetri güncelle.

    Endpoint önceki IoT testlerinde hiç kapsanmamıştı. Burada her dal hedeflenir:
    auth zorunluluğu, başka cihaz yasak, geçerli güncelleme, geçersiz status,
    status gönderilmediğinde `$set`e status yazılmaması ve Mongo hatası.
    """

    def test_requires_device_token(self, mongodb):
        app = _fresh_app()
        with (
            patch("app.iot.comms_api.db", mongodb),
            patch("app.core.security.db", mongodb),
        ):
            resp = app.test_client().put(
                "/api/iot/devices/dev-1/status", json={"battery_level": 50}
            )
        assert resp.status_code == 401

    def test_other_devices_device_forbidden(self, mongodb):
        mongodb.devices.delete_many({})
        app = _fresh_app()
        token = "upd-token"
        headers = _register_device(mongodb, "dev-1", token)

        with (
            patch("app.iot.comms_api.db", mongodb),
            patch("app.core.security.db", mongodb),
        ):
            resp = app.test_client().put(
                "/api/iot/devices/BASKA-CIHAZ/status",
                json={"battery_level": 50},
                headers=headers,
            )
        assert resp.status_code == 403

    def test_updates_telemetry_fields(self, mongodb):
        """Geçerli gövde: batarya/sinyal/yöntem alanları db'ye yazılır (200)."""
        mongodb.devices.delete_many({})
        app = _fresh_app()
        token = "upd-ok-token"
        headers = _register_device(mongodb, "dev-upd", token)

        with (
            patch("app.iot.comms_api.db", mongodb),
            patch("app.core.security.db", mongodb),
        ):
            resp = app.test_client().put(
                "/api/iot/devices/dev-upd/status",
                json={
                    "battery_level": 88,
                    "signal_strength": -40,
                    "communication_method": "wifi",
                    "firmware_version": "3.0.1",
                    "uptime_seconds": 999,
                    "local_storage_usage": 0.5,
                    "pending_sync_count": 4,
                },
                headers=headers,
            )

        assert resp.status_code == 200
        assert resp.get_json()["status"] == "success"
        doc = mongodb.devices.find_one({"device_id": "dev-upd"})
        assert doc["battery_level"] == 88
        assert doc["signal_strength"] == -40
        assert doc["communication_method"] == "wifi"
        assert doc["firmware_version"] == "3.0.1"
        assert doc["uptime_seconds"] == 999
        assert doc["local_storage_usage"] == 0.5
        assert doc["pending_sync_count"] == 4
        # last_communication her güncellemede yenilenir.
        assert "last_communication" in doc

    def test_valid_status_is_written(self, mongodb):
        """Geçerli status verildiğinde $set'e eklenir."""
        mongodb.devices.delete_many({})
        app = _fresh_app()
        token = "upd-status-token"
        headers = _register_device(mongodb, "dev-st", token)

        with (
            patch("app.iot.comms_api.db", mongodb),
            patch("app.core.security.db", mongodb),
        ):
            resp = app.test_client().put(
                "/api/iot/devices/dev-st/status",
                json={"status": "maintenance", "battery_level": 10},
                headers=headers,
            )

        assert resp.status_code == 200
        doc = mongodb.devices.find_one({"device_id": "dev-st"})
        assert doc["status"] == "maintenance"

    def test_invalid_status_returns_400(self, mongodb):
        """VALID_DEVICE_STATUSES'ta olmayan status → 400, db yazılmaz."""
        mongodb.devices.delete_many({})
        app = _fresh_app()
        token = "upd-bad-token"
        headers = _register_device(mongodb, "dev-bad", token, battery_level=50)

        with (
            patch("app.iot.comms_api.db", mongodb),
            patch("app.core.security.db", mongodb),
        ):
            resp = app.test_client().put(
                "/api/iot/devices/dev-bad/status",
                json={"status": "gecersiz", "battery_level": 12},
                headers=headers,
            )

        assert resp.status_code == 400
        assert resp.get_json()["status"] == "error"
        # Doğrulama db'ye yazmadan önce durdurur — battery_level değişmedi.
        doc = mongodb.devices.find_one({"device_id": "dev-bad"})
        assert doc["battery_level"] == 50
        assert "status" not in doc or doc.get("status") != "gecersiz"

    def test_missing_status_does_not_overwrite(self, mongodb):
        """Status gönderilmezse mevcut durum korunur (None ile üzerine yazılmaz)."""
        mongodb.devices.delete_many({})
        app = _fresh_app()
        token = "upd-nostatus-token"
        headers = _register_device(
            mongodb, "dev-nostatus", token, status="online", battery_level=50
        )

        with (
            patch("app.iot.comms_api.db", mongodb),
            patch("app.core.security.db", mongodb),
        ):
            # Yalnızca batarya telemetrisi, status alanı yok.
            resp = app.test_client().put(
                "/api/iot/devices/dev-nostatus/status",
                json={"battery_level": 33},
                headers=headers,
            )

        assert resp.status_code == 200
        doc = mongodb.devices.find_one({"device_id": "dev-nostatus"})
        assert doc["battery_level"] == 33
        # Mevcut "online" durumu korunmalı.
        assert doc["status"] == "online"

    def test_pending_sync_count_defaults_zero(self, mongodb):
        """pending_sync_count gönderilmezse 0 yazılır."""
        mongodb.devices.delete_many({})
        app = _fresh_app()
        token = "upd-default-token"
        headers = _register_device(mongodb, "dev-default", token)

        with (
            patch("app.iot.comms_api.db", mongodb),
            patch("app.core.security.db", mongodb),
        ):
            resp = app.test_client().put(
                "/api/iot/devices/dev-default/status",
                json={"battery_level": 70},
                headers=headers,
            )

        assert resp.status_code == 200
        doc = mongodb.devices.find_one({"device_id": "dev-default"})
        assert doc["pending_sync_count"] == 0

    def test_mongo_error_returns_400(self, mongodb):
        """update_one patlarsa (PyMongoError) → 400."""
        from types import SimpleNamespace

        from pymongo.errors import PyMongoError

        mongodb.devices.delete_many({})
        app = _fresh_app()
        token = "upd-err-token"
        headers = _register_device(mongodb, "dev-upderr", token)

        class _BoomColl:
            def update_one(self, *args, **kwargs):
                raise PyMongoError("boom")

        fake_db = SimpleNamespace(devices=_BoomColl())
        with (
            patch("app.iot.comms_api.db", fake_db),
            patch("app.core.security.db", mongodb),
        ):
            resp = app.test_client().put(
                "/api/iot/devices/dev-upderr/status",
                json={"battery_level": 50},
                headers=headers,
            )

        assert resp.status_code == 400
        assert resp.get_json()["status"] == "error"


class TestWriteCanonicalReadingFiltering:
    """`_write_canonical_reading` filtreleme dalları (comms_api.py:69-81).

    POST /api/iot/measurements, kanonik `sensor_readings` satırını üretirken
    geçersiz/bozuk `readings[]` girdilerini sessizce atlar:
      * dict olmayan girdi atlanır (satır 71)
      * bilinmeyen tür veya sayısal olmayan/bool değer atlanır (satır 77)
      * geçerli hiçbir değer kalmazsa kanonik satır YAZILMAZ (satır 80-81)
    """

    def _post_measurement(self, mongodb, device_id, readings):
        from flask import Flask

        from app.iot.comms_api import iot_bp

        app = Flask(__name__)
        app.config["TESTING"] = True
        app.register_blueprint(iot_bp)
        token = f"{device_id}-tok"
        headers = _register_device(mongodb, device_id, token)
        from datetime import datetime

        body = {
            "timestamp": datetime(2024, 6, 1, 12, 0, 0).isoformat(),
            "readings": readings,
        }
        with (
            patch("app.iot.comms_api.db", mongodb),
            patch("app.core.security.db", mongodb),
        ):
            resp = app.test_client().post(
                "/api/iot/measurements", json=body, headers=headers
            )
        return resp

    def test_non_dict_readings_are_skipped(self, mongodb):
        """readings[] dict olmayan girdi içerirse o girdi atlanır, geçerliler işlenir."""
        mongodb.devices.delete_many({})
        mongodb.sensor_readings.delete_many({})
        readings = [
            "not-a-dict",  # atlanır (satır 71)
            42,  # atlanır
            {"type": "temperature", "value": 21.5},  # geçerli
        ]
        resp = self._post_measurement(mongodb, "dev-cr1", readings)

        assert resp.status_code == 201
        docs = list(mongodb.sensor_readings.find({}))
        assert len(docs) == 1
        assert docs[0]["temperature"] == 21.5

    def test_unknown_type_and_bool_value_skipped(self, mongodb):
        """Bilinmeyen tür ve bool değer atlanır; sayısal değerler kanonik satırda yer alır."""
        mongodb.devices.delete_many({})
        mongodb.sensor_readings.delete_many({})
        readings = [
            {"type": "pressure", "value": 1013},  # CANONICAL_TYPES dışında → atlanır
            {"type": "humidity", "value": True},  # bool → atlanır (satır 77)
            {"type": "humidity", "value": 55.2},  # geçerli (sonraki değer kazanır)
        ]
        resp = self._post_measurement(mongodb, "dev-cr2", readings)

        assert resp.status_code == 201
        docs = list(mongodb.sensor_readings.find({}))
        assert len(docs) == 1
        assert docs[0]["humidity"] == 55.2
        assert docs[0]["temperature"] is None

    def test_no_valid_values_writes_no_canonical_row(self, mongodb):
        """Hiç geçerli değer yoksa kanonik satır yazılmaz ama ölçüm kaydı başarılıdır."""
        mongodb.devices.delete_many({})
        mongodb.sensor_readings.delete_many({})
        readings = [
            {"type": "pressure", "value": 1013},  # bilinmeyen tür
            {"type": "light", "value": "bright"},  # sayısal değil
        ]
        resp = self._post_measurement(mongodb, "dev-cr3", readings)

        assert resp.status_code == 201
        # sensor_data paket arşivi yazıldı ama kanonik sensor_readings satırı yok.
        assert list(mongodb.sensor_readings.find({})) == []


class TestRecordCriticalEvent:
    """POST /api/iot/events/critical — kritik olay kaydı dal kapsamı."""

    def _post_event(self, mongodb, device_id, body):
        from flask import Flask

        from app.iot.comms_api import iot_bp

        app = Flask(__name__)
        app.config["TESTING"] = True
        app.register_blueprint(iot_bp)
        token = f"{device_id}-evtok"
        headers = _register_device(mongodb, device_id, token)
        with (
            patch("app.iot.comms_api.db", mongodb),
            patch("app.core.security.db", mongodb),
            patch("app.services.websocket.socketio") as sock,
        ):
            resp = app.test_client().post(
                "/api/iot/events/critical", json=body, headers=headers
            )
        return resp, sock

    def test_missing_required_field_returns_400(self, mongodb):
        """Zorunlu alan (message) eksikse KeyError → 400 (satır 204-213)."""
        mongodb.devices.delete_many({})
        mongodb.critical_events.delete_many({})
        body = {
            "event_type": "sensor_fault",
            "timestamp": "2024-06-01T12:00:00",
            # "message" eksik → KeyError
        }
        resp, _ = self._post_event(mongodb, "dev-ev400", body)

        assert resp.status_code == 400
        assert resp.get_json()["status"] == "error"

    def test_valid_event_saved_and_emitted(self, mongodb):
        """Geçerli kritik olay kaydedilir ve WebSocket'e yayınlanır."""
        mongodb.devices.delete_many({})
        mongodb.critical_events.delete_many({})
        body = {
            "event_type": "high_temperature",
            "severity": "critical",
            "timestamp": "2024-06-01T12:00:00",
            "message": "sıcaklık eşiği aşıldı",
            "sensor_type": "temperature",
            "value": 48.2,
        }
        resp, sock = self._post_event(mongodb, "dev-evok", body)

        assert resp.status_code == 201
        docs = list(mongodb.critical_events.find({"device_id": "dev-evok"}))
        assert len(docs) == 1
        assert docs[0]["message"] == "sıcaklık eşiği aşıldı"
        # WebSocket yayını gerçekleşti.
        assert sock.emit.call_count == 1
