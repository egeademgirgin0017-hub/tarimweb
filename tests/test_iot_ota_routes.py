"""`app/iot/routes/ota.py` hata dal (branch) kapsam testleri.

Başarılı OTA akışı (`check`→`download`→`report`) `test_2fa_ota_audit.py`'de
zaten kapsanıyor; burada o testlerin **kapsamadığı hata dalları** hedeflenir:

- `ota_check`: `device_id` yok (400) + cihaz bulunamadı (404)
- `ota_report`: `device_id`/`firmware_version` eksik (400)
- `firmware_download`: firmware kaydı yok (404) + dosya diskte yok (404)

Device auth: cihaz `authorized: True` + `device_token_hash` ile doğrulanır
(`device-token` başlığı).
"""

import os
import tempfile
import uuid

from app.core.security import hash_device_token
from app.database import db
from app.iot.ota import OTAManager


def _register_device(did, token):
    """Yetkili bir cihaz kaydı oluştur (device auth için token hash'i gerekli)."""
    db.devices.insert_one(
        {
            "device_id": did,
            "authorized": True,
            "firmware_version": "1.0.0",
            "device_type": "esp32-s3",
            "device_token_hash": hash_device_token(token),
        }
    )
    return {"device-token": token}


def _did():
    return f"OTA-ERR-{uuid.uuid4().hex[:8]}"


class TestOtaCheckErrors:
    """POST /ota/check — hata dalları."""

    def test_requires_device_token(self, client):
        # Token yok → device_auth_required reddeder (401).
        resp = client.post("/api/iot/ota/check", json={"device_id": "x"})
        assert resp.status_code == 401

    def test_missing_device_id_returns_400(self, client):
        did = _did()
        headers = _register_device(did, f"tok-{did}")

        resp = client.post("/api/iot/ota/check", json={}, headers=headers)

        assert resp.status_code == 400
        assert resp.get_json()["error"] == "device_id gerekli"

    def test_empty_body_returns_400(self, client):
        did = _did()
        headers = _register_device(did, f"tok-{did}")
        # Gövdessiz istek → `or {}` → device_id yok → 400.
        resp = client.post("/api/iot/ota/check", headers=headers)
        assert resp.status_code == 400

    def test_deleted_device_rejected_by_auth(self, client):
        # Dürüst not: `ota_check` içindeki `check_update → None` (404) dalı
        # `device_auth_required` cihazın varlığını zaten garantilediği için
        # erişilemez — cihaz silinirse auth önce 401 döner (route 404'e
        # hiç ulaşamaz). Bu yüzden 404 dalı yerine auth'in doğru davranışı
        # (401) doğrulanır.
        did = _did()
        headers = _register_device(did, f"tok-{did}")
        db.devices.delete_one({"device_id": did})
        resp = client.post(
            "/api/iot/ota/check", json={"device_id": did}, headers=headers
        )
        assert resp.status_code == 401


class TestOtaReportErrors:
    """POST /ota/report — hata dalları."""

    def test_requires_device_token(self, client):
        resp = client.post(
            "/api/iot/ota/report", json={"device_id": "x", "firmware_version": "1"}
        )
        assert resp.status_code == 401

    def test_missing_device_id_returns_400(self, client):
        did = _did()
        headers = _register_device(did, f"tok-{did}")
        resp = client.post(
            "/api/iot/ota/report",
            json={"firmware_version": "2.0.0"},
            headers=headers,
        )
        assert resp.status_code == 400
        assert "gerekli" in resp.get_json()["error"]

    def test_missing_firmware_version_returns_400(self, client):
        did = _did()
        headers = _register_device(did, f"tok-{did}")
        resp = client.post(
            "/api/iot/ota/report",
            json={"device_id": did},
            headers=headers,
        )
        assert resp.status_code == 400

    def test_report_failure_marks_failed(self, client):
        # Başarısız rapor: success=False → status=failed, firmware güncellenmez.
        did = _did()
        headers = _register_device(did, f"tok-{did}")
        resp = client.post(
            "/api/iot/ota/report",
            json={
                "device_id": did,
                "firmware_version": "2.0.0",
                "success": False,
                "error": "flash hatasi",
            },
            headers=headers,
        )
        assert resp.status_code == 200
        assert resp.get_json()["data"]["status"] == "failed"
        # firmware_version değişmedi.
        dev = db.devices.find_one({"device_id": did})
        assert dev["firmware_version"] == "1.0.0"


class TestFirmwareDownloadErrors:
    """GET /firmware/<firmware_id>/download — hata dalları."""

    def test_requires_device_token(self, client):
        resp = client.get("/api/iot/firmware/abc/download")
        assert resp.status_code == 401

    def test_unknown_firmware_returns_404(self, client):
        did = _did()
        headers = _register_device(did, f"tok-{did}")
        # Geçerli formatta ama olmayan ObjectId → get_firmware_binary None → 404.
        from bson import ObjectId

        missing = str(ObjectId())
        resp = client.get(f"/api/iot/firmware/{missing}/download", headers=headers)
        assert resp.status_code == 404
        assert resp.get_json()["error"] == "Firmware bulunamadi"

    def test_binary_missing_on_disk_returns_404(self, client):
        # Kayıt var ama dosya sonradan silinmiş → `os.path.isfile` False → 404.
        # upload_firmware checksum için dosyayı HEMEN okuduğundan dosya önce
        # var olmalı; kayıt sonrası silinir ki disk-yok dalı gerçekleşsin.
        did = _did()
        headers = _register_device(did, f"tok-{did}")

        tmp = os.path.join(tempfile.gettempdir(), f"ota-ghost-{uuid.uuid4().hex}.bin")
        with open(tmp, "wb") as f:
            f.write(b"FIRMWARE-CONTENT")
        fw = OTAManager.upload_firmware(version="3.0.0", binary_path=tmp)
        fw_id = str(fw["_id"])
        # Dosyayı sil → diskte yok.
        os.remove(tmp)

        resp = client.get(f"/api/iot/firmware/{fw_id}/download", headers=headers)

        assert resp.status_code == 404
        assert resp.get_json()["error"] == "Firmware dosyasi mevcut degil"


class TestFirmwareDownloadSuccessAndIntegrity:
    """GET /firmware/<id>/download — başarı ve bütünlük (SHA256) dalları."""

    def test_checksum_mismatch_returns_409(self, client):
        """Dosya diskte var ama içeriği değiştirilmişse dağıtım REDDEDİLİR (409, §9.46)."""
        did = _did()
        headers = _register_device(did, f"tok-{did}")

        tmp = os.path.join(tempfile.gettempdir(), f"ota-tamper-{uuid.uuid4().hex}.bin")
        with open(tmp, "wb") as f:
            f.write(b"ORIGINAL-FIRMWARE")
        fw = OTAManager.upload_firmware(version="4.0.0", binary_path=tmp)
        fw_id = str(fw["_id"])
        # Kayıt sonrası dosya İÇERİĞİNİ değiştir (checksum kayıtlı kopyayla
        # artık uyuşmaz — get_firmware_binary yeniden hesaplayıp
        # checksum_matches=False döndürür).
        with open(tmp, "wb") as f:
            f.write(b"TAMPERED-FIRMWARE")

        resp = client.get(f"/api/iot/firmware/{fw_id}/download", headers=headers)

        assert resp.status_code == 409
        assert resp.get_json()["error"] == "Firmware butunluk dogrulamasi basarisiz"
        os.remove(tmp)

    def test_successful_download_returns_binary(self, client):
        """Bütünlük doğrulanmışsa firmware binary octet-stream olarak döner (200)."""
        did = _did()
        headers = _register_device(did, f"tok-{did}")

        tmp = os.path.join(tempfile.gettempdir(), f"ota-ok-{uuid.uuid4().hex}.bin")
        content = b"FIRMWARE-BINARY-BYTES"
        with open(tmp, "wb") as f:
            f.write(content)
        fw = OTAManager.upload_firmware(version="4.1.0", binary_path=tmp)
        fw_id = str(fw["_id"])

        resp = client.get(f"/api/iot/firmware/{fw_id}/download", headers=headers)

        assert resp.status_code == 200
        assert resp.data == content
        assert resp.headers["Content-Type"] == "application/octet-stream"
        # Windows'ta send_file dosya handle'ını geçici olarak açık bırakır;
        # temizlik sessizce yutulur (test sonrası temp dosya zararsızdır).
        try:
            os.remove(tmp)
        except OSError:
            pass


class TestOtaCheckSuccess:
    """POST /ota/check — cihaz bulunduğunda sözleşme çıktısı (§9.45)."""

    def test_check_returns_active_firmware_fields(self, client):
        """Yayındaki firmware bulunursa 200 + DOĞRUDAN available/version/... alanları."""
        did = _did()
        headers = _register_device(did, f"tok-{did}")

        tmp = os.path.join(tempfile.gettempdir(), f"ota-check-{uuid.uuid4().hex}.bin")
        with open(tmp, "wb") as f:
            f.write(b"CHECK-FW")
        fw = OTAManager.upload_firmware(version="5.0.0", binary_path=tmp)

        resp = client.post(
            "/api/iot/ota/check", json={"device_id": did}, headers=headers
        )

        assert resp.status_code == 200
        body = resp.get_json()
        assert body["success"] is True
        # Sözleşme: `check_update` çıktısı doğrudan data altında — yeniden
        # sarmalanmamalı (test_2fa_ota_audit cihaz istemcisi bu alanları okur).
        assert body["data"]["version"] == fw["version"]
        assert body["data"]["available"] is True
        assert "download_url" in body["data"]
        os.remove(tmp)

    def test_check_update_none_returns_404(self, client, monkeypatch):
        """`check_update` None dönerse route 404 döner (savunma dalı).

        Dürüst not: `device_auth_required` cihazı zaten doğruladığı için bu dal
        gerçek akışta erişilemez (cihaz yoksa auth 401 döner); burada
        `check_update` sahtelenerek route'un kendi 404 yolu kilitlenir.
        """
        from app.iot.routes import ota as ota_routes

        did = _did()
        headers = _register_device(did, f"tok-{did}")
        monkeypatch.setattr(
            ota_routes.OTAManager, "check_update", staticmethod(lambda device_id: None)
        )

        resp = client.post(
            "/api/iot/ota/check", json={"device_id": did}, headers=headers
        )

        assert resp.status_code == 404
        assert resp.get_json()["error"] == "Cihaz bulunamadi"
