# -*- coding: utf-8 -*-
"""POST /api/iot/data (sensor_data) dal kapsam testleri.

app/iot/routes/sensor.py bu uç noktayı HİÇ test etmiyordu (satır 116-274,
~9 eksik dal). Testler gerçek app + test MongoDB + gerçek device-token
kullanır; mock yok.

Kapsanan dallar:
- 400: boş body / device_id yok / readings yok / kaydedilebilir ölçüm yok
- 403: yetkisiz cihaz + token sahibiyle eşleşmeyen (int) device_id
- Senaryo K: güvenilir/güvensiz cihaz saati, geçersiz ISO zaman damgası
- Okuma filtreleme: dict olmayan, tip dışı, metin/bool değer
- Yayın bloğu: başarı yolu + broadcast hatası (except dalı)
"""

from datetime import datetime

from app.core.security import hash_device_token
from tests.conftest import login_and_token
from tests.conftest import register_device_and_token
from tests.conftest import register_user
from tests.conftest import uuid_suffix


def _setup_device(client, mongodb, authorized=True):
    """Benzersiz kullanıcı + cihaz kaydı; isteğe göre yetkilendirir."""
    email = f"sensordata_{uuid_suffix()}@ciftci.com"
    register_user(client, email=email)
    token = login_and_token(client, email=email)
    device = register_device_and_token(client, token)
    if authorized:
        res = mongodb.devices.update_one(
            {"device_id": device["device_id"]},
            {"$set": {"authorized": True}},
        )
        assert res.matched_count == 1
    return device


def _hdr(device):
    return {"device-token": device["device_token"]}


class TestSensorDataValidation:
    """Doğrulama dalları (satır 117-149)."""

    def test_data_requires_json_body(self, client, mongodb):
        device = _setup_device(client, mongodb)
        resp = client.post("/api/iot/data", json={}, headers=_hdr(device))
        assert resp.status_code == 400
        assert resp.get_json()["error"] == "JSON body gerekli"

    def test_data_requires_device_id(self, client, mongodb):
        device = _setup_device(client, mongodb)
        resp = client.post(
            "/api/iot/data",
            json={"readings": [{"type": "temperature", "value": 21.5}]},
            headers=_hdr(device),
        )
        assert resp.status_code == 400
        assert resp.get_json()["error"] == "device_id ve readings gerekli"

    def test_data_requires_readings(self, client, mongodb):
        device = _setup_device(client, mongodb)
        resp = client.post(
            "/api/iot/data",
            json={"device_id": device["device_id"]},
            headers=_hdr(device),
        )
        assert resp.status_code == 400
        assert resp.get_json()["error"] == "device_id ve readings gerekli"

    def test_data_unauthorized_device_403(self, client, mongodb):
        device = _setup_device(client, mongodb, authorized=False)
        resp = client.post(
            "/api/iot/data",
            json={
                "device_id": device["device_id"],
                "readings": [{"type": "temperature", "value": 20.0}],
            },
            headers=_hdr(device),
        )
        assert resp.status_code == 403
        assert "yetkisi yok" in resp.get_json()["error"]

    def test_data_numeric_claim_mismatch_403(self, client, mongodb):
        """int device_id iddiası: decorator str()'da eşleşir, rota int'te

        eşleşmez (satır 139 True dalı). "12345" gibi numeric-string
        device_id'li legacy cihazlar için gerçek kenar durum.
        """
        legacy_token = f"legacy-{uuid_suffix()}"
        mongodb.devices.insert_one(
            {
                "device_id": "12345",
                "device_token_hash": hash_device_token(legacy_token),
                "authorized": True,
                "user_id": "legacy-user",
                "device_name": "Legacy Numeric",
            }
        )
        resp = client.post(
            "/api/iot/data",
            json={
                "device_id": 12345,  # int — str(12345)=="12345" decorator'dan
                "readings": [{"type": "temperature", "value": 22.0}],
            },
            headers={"device-token": legacy_token},
        )
        assert resp.status_code == 403
        assert "eşleşmiyor" in resp.get_json()["error"]


class TestSensorDataReadings:
    """Okuma filtreleme + kalıcı kayıt dalları (satır 177-218)."""

    def test_valid_readings_saved(self, client, mongodb):
        device = _setup_device(client, mongodb)
        resp = client.post(
            "/api/iot/data",
            json={
                "device_id": device["device_id"],
                "readings": [
                    {"type": "temperature", "value": 23.4},
                    {"type": "humidity", "value": 61.2},
                ],
            },
            headers=_hdr(device),
        )

        assert resp.status_code == 200
        data = resp.get_json()["data"]
        assert data["saved_count"] == 2
        assert len(data["ids"]) == 2

        rec = mongodb.sensor_readings.find_one(
            {"metadata.device_id": device["device_id"]}
        )
        assert rec is not None
        assert rec["temperature"] == 23.4
        # Payload verilmediyse saat UNKNOWN (Senaryo K)
        assert rec["metadata"]["clock_reliability"] == "unknown"
        assert isinstance(rec["timestamp"], datetime)

    def test_invalid_entries_skipped_partial_save(self, client, mongodb):
        """Dict olmayan / tip dışı / metin / bool değerler elenir (182-187)."""
        device = _setup_device(client, mongodb)
        resp = client.post(
            "/api/iot/data",
            json={
                "device_id": device["device_id"],
                "readings": [
                    "not-a-dict",  # isinstance dict False → continue
                    {"type": "pressure", "value": 1013.0},  # tip dışı
                    {"type": "temperature", "value": "25"},  # sayısal değil
                    {"type": "humidity", "value": True},  # bool → False
                    {"type": "soil_moisture", "value": 47},  # geçerli
                ],
            },
            headers=_hdr(device),
        )

        assert resp.status_code == 200
        assert resp.get_json()["data"]["saved_count"] == 1

    def test_no_valid_readings_400(self, client, mongodb):
        """Hiç geçerli ölçüm yoksa 400 (satır 218 True)."""
        device = _setup_device(client, mongodb)
        resp = client.post(
            "/api/iot/data",
            json={
                "device_id": device["device_id"],
                "readings": [{"type": "pressure", "value": 1000}],
            },
            headers=_hdr(device),
        )
        assert resp.status_code == 400
        assert "Kaydedilebilir ölçüm yok" in resp.get_json()["error"]

    def test_saved_record_spreads_all_fields(self, client, mongodb):
        """Her geçerli tip kendi alanına yazılır; diğerleri None."""
        device = _setup_device(client, mongodb)
        resp = client.post(
            "/api/iot/data",
            json={
                "device_id": device["device_id"],
                "readings": [
                    {"type": "light", "value": 8500},
                    {"type": "soil_moisture", "value": 38.5},
                ],
            },
            headers=_hdr(device),
        )
        assert resp.status_code == 200

        docs = list(
            mongodb.sensor_readings.find({"metadata.device_id": device["device_id"]})
        )
        by_type = {
            ("light" if d["light"] is not None else "soil_moisture"): d for d in docs
        }
        assert by_type["light"]["light"] == 8500
        assert by_type["light"]["temperature"] is None
        assert by_type["soil_moisture"]["soil_moisture"] == 38.5
        assert by_type["soil_moisture"]["humidity"] is None


class TestSensorDataClockTrust:
    """Senaryo K (§7) — cihaz saati güvenilirliği dalları (satır 189-206)."""

    def test_trusted_clock_uses_device_time(self, client, mongodb):
        """ntp güvenilir → cihaz zamanı birincil, reported_timestamp YOK."""
        device = _setup_device(client, mongodb)
        resp = client.post(
            "/api/iot/data",
            json={
                "device_id": device["device_id"],
                "clock_reliability": "ntp",
                "readings": [
                    {
                        "type": "temperature",
                        "value": 19.8,
                        "timestamp": "2026-01-15T10:30:00",
                    }
                ],
            },
            headers=_hdr(device),
        )
        assert resp.status_code == 200

        rec = mongodb.sensor_readings.find_one(
            {"metadata.device_id": device["device_id"]}
        )
        assert rec["timestamp"] == datetime(2026, 1, 15, 10, 30)
        assert rec["metadata"]["clock_reliability"] == "ntp"
        assert "reported_timestamp" not in rec["metadata"]

    def test_untrusted_clock_keeps_reported_timestamp(self, client, mongodb):
        """Güven yok → sunucu zamanı birincil, cihaz değeri ikincil saklanır."""
        device = _setup_device(client, mongodb)
        resp = client.post(
            "/api/iot/data",
            json={
                "device_id": device["device_id"],
                "clock_reliability": "uptime",
                "readings": [
                    {
                        "type": "temperature",
                        "value": 18.2,
                        "timestamp": "2026-01-15T10:30:00",
                    }
                ],
            },
            headers=_hdr(device),
        )
        assert resp.status_code == 200

        rec = mongodb.sensor_readings.find_one(
            {"metadata.device_id": device["device_id"]}
        )
        # Birincil = sunucu alım zamanı (cihaz zamanı DEĞİL)
        assert rec["timestamp"] != datetime(2026, 1, 15, 10, 30)
        assert rec["metadata"]["reported_timestamp"] == datetime(2026, 1, 15, 10, 30)
        assert rec["metadata"]["clock_reliability"] == "uptime"

    def test_invalid_iso_timestamp_falls_back_to_now(self, client, mongodb):
        """fromisoformat ValueError → sunucu zamanına düş (satır 192-193)."""
        device = _setup_device(client, mongodb)
        before = datetime.utcnow()
        resp = client.post(
            "/api/iot/data",
            json={
                "device_id": device["device_id"],
                "readings": [
                    {"type": "temperature", "value": 17.0, "timestamp": "bozuk"}
                ],
            },
            headers=_hdr(device),
        )
        after = datetime.utcnow()
        assert resp.status_code == 200

        rec = mongodb.sensor_readings.find_one(
            {"metadata.device_id": device["device_id"]}
        )
        assert before <= rec["timestamp"] <= after

    def test_z_suffix_timestamp_parsed(self, client, mongodb):
        """'Z' soneki fromisoformat öncesi kırpılır (satır 191)."""
        device = _setup_device(client, mongodb)
        resp = client.post(
            "/api/iot/data",
            json={
                "device_id": device["device_id"],
                "clock_reliability": "rtc",
                "readings": [
                    {
                        "type": "temperature",
                        "value": 24.1,
                        "timestamp": "2026-02-01T08:00:00Z",
                    }
                ],
            },
            headers=_hdr(device),
        )
        assert resp.status_code == 200

        rec = mongodb.sensor_readings.find_one(
            {"metadata.device_id": device["device_id"]}
        )
        assert rec["timestamp"] == datetime(2026, 2, 1, 8, 0, 0)
        assert rec["metadata"]["clock_reliability"] == "rtc"


class TestSensorDataBroadcast:
    """Yayın/bildirim bloğu dalları (satır 231-272)."""

    def test_broadcast_failure_still_returns_200(self, client, mongodb, monkeypatch):
        """broadcast hatası yakalanır; kayıt zaten yapılmıştır (271→272)."""

        def _boom(*args, **kwargs):
            raise RuntimeError("socketio kapali")

        monkeypatch.setattr("app.services.websocket.broadcast_sensor_data", _boom)

        device = _setup_device(client, mongodb)
        resp = client.post(
            "/api/iot/data",
            json={
                "device_id": device["device_id"],
                "readings": [{"type": "temperature", "value": 26.0}],
            },
            headers=_hdr(device),
        )

        assert resp.status_code == 200
        assert resp.get_json()["data"]["saved_count"] == 1
        # Veri yayın hatasına rağmen kayıtlı
        assert (
            mongodb.sensor_readings.count_documents(
                {"metadata.device_id": device["device_id"]}
            )
            == 1
        )

    def test_full_success_path_no_exception(self, client, mongodb, monkeypatch):
        """Yayın bloğunda istisnasız tamamlanma yolu (try → 274).

        broadcast no-op'a alınır (test ortamında socketio yok); bildirim
        değerlendirmesi ve otomasyon emit'i GERÇEK çalışır.
        """
        captured = {}

        def _capture(user_id, device_id, reading):
            captured["reading"] = reading

        monkeypatch.setattr("app.services.websocket.broadcast_sensor_data", _capture)

        device = _setup_device(client, mongodb)
        resp = client.post(
            "/api/iot/data",
            json={
                "device_id": device["device_id"],
                "readings": [
                    {"type": "temperature", "value": 31.5},
                    {"type": "soil_moisture", "value": 22.0},
                    "bozuk-giris",  # broadcast döngüsünde isinstance False
                ],
            },
            headers=_hdr(device),
        )

        assert resp.status_code == 200
        assert captured["reading"]["temperature"] == 31.5
        assert captured["reading"]["soil_moisture"] == 22.0
        # Yanıt gövdesi de doğrulanır (ApiResponse success).
        assert resp.get_json()["success"] is True
        assert captured["reading"]["light"] is None


# ===== POST /api/iot/heartbeat (satır 37-108) =====
#
# Heartbeat device-token header'ı gerektirmez; kimlik doğrulama body'deki
# `device_id` ile DB kaydı + authorized bayrağı üzerinden yapılır.


class TestHeartbeat:
    """Cihaz heartbeat uç noktası dalları."""

    def test_heartbeat_requires_json_body(self, client, mongodb):
        """Boş body → 400."""
        resp = client.post("/api/iot/heartbeat", json={})
        assert resp.status_code == 400
        assert resp.get_json()["error"] == "JSON body gerekli"

    def test_heartbeat_requires_device_id(self, client, mongodb):
        """device_id eksikse → 400."""
        resp = client.post("/api/iot/heartbeat", json={"device_type": "esp32"})
        assert resp.status_code == 400
        assert resp.get_json()["error"] == "device_id gerekli"

    def test_heartbeat_unregistered_device_404(self, client, mongodb):
        """Kayıtlı olmayan cihaz → 404 (güvenlik: otomatik kayıt kapalı)."""
        resp = client.post(
            "/api/iot/heartbeat",
            json={"device_id": f"tanimsiz_{uuid_suffix()}"},
        )
        assert resp.status_code == 404
        body = resp.get_json()
        assert body["success"] is False
        assert body["data"]["authorized"] is False

    def test_heartbeat_unauthorized_device_403(self, client, mongodb):
        """Kayıtlı ama yetkisiz cihaz → 403."""
        device = _setup_device(client, mongodb, authorized=False)
        resp = client.post(
            "/api/iot/heartbeat",
            json={"device_id": device["device_id"]},
        )
        assert resp.status_code == 403
        assert resp.get_json()["error"].startswith("Cihaz yetkisi yok")

    def test_heartbeat_success_returns_commands(self, client, mongodb):
        """Yetkili cihaz heartbeat'i → 200, komut listesi + device_name döner."""
        device = _setup_device(client, mongodb, authorized=True)
        resp = client.post(
            "/api/iot/heartbeat",
            json={
                "device_id": device["device_id"],
                "device_type": "esp32",
                "battery_level": 88,
                "rssi": -55,
                "firmware_version": "1.2.3",
            },
        )
        assert resp.status_code == 200
        body = resp.get_json()
        assert body["success"] is True
        assert "commands" in body["data"]
        assert body["data"]["device_name"] is not None
