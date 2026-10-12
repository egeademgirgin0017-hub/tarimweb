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
