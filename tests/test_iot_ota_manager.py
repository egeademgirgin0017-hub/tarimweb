# -*- coding: utf-8 -*-
"""TOPRAK — OTAManager birim testleri (app/iot/ota.py, şartname §9 firmware).

`OTAManager` firmware sürüm yönetimini (yükleme, semver karşılaştırmalı
güncelleme kontrolü, güncelleme başlatma/tamamlama, indirme doğrulaması)
ve `verify_firmware_checksum` (sunucu tarafı OTA imza doğrulaması) kapsar.

Tüm metotlar sahte (MagicMock) db + geçici dosya ile test edilir — gerçek
MongoDB/firmware dosyası GEREKTİRMEZ.
"""

import hashlib
from unittest.mock import MagicMock
from unittest.mock import patch

import pytest

from app.iot.ota import OTAManager
from app.iot.ota import verify_firmware_checksum


def _db_with(device=None, firmware_candidates=None):
    """Sahte db: devices/firmware/ota_updates koleksiyonları."""
    db = MagicMock()
    db.devices.find_one.return_value = device
    db.firmware.insert_one.return_value = MagicMock(inserted_id="fw-1")
    db.ota_updates.insert_one.return_value = MagicMock(inserted_id="upd-1")
    db.firmware.find_one.return_value = None
    db.ota_updates.find.return_value.sort.return_value = []
    if firmware_candidates is not None:
        # find(...).sort(...).limit(...) zincirini simüle et.
        db.firmware.find.return_value.sort.return_value.limit.return_value = (
            firmware_candidates
        )
    return db


# ===== verify_firmware_checksum (§9 OTA doğrulaması) =====


def test_verify_firmware_checksum_match(tmp_path):
    """Dosya içeriği beklenen SHA256 ile eşleşirse ok=True."""
    binary = tmp_path / "fw.bin"
    payload = b"firmware-bytes"
    binary.write_bytes(payload)
    expected = hashlib.sha256(payload).hexdigest()

    result = verify_firmware_checksum(str(binary), expected)

    assert result["ok"] is True
    assert result["computed"] == expected
    assert result["error"] is None if "error" in result else True


def test_verify_firmware_checksum_mismatch(tmp_path):
    """İçerik değişmişse (bozuk/elle müdahale) ok=False döner."""
    binary = tmp_path / "fw.bin"
    binary.write_bytes(b"real-bytes")
    wrong = hashlib.sha256(b"other").hexdigest()

    result = verify_firmware_checksum(str(binary), wrong)

    assert result["ok"] is False
    assert result["computed"] != wrong


def test_verify_firmware_checksum_missing_file():
    """Dosya okunamazsa (yok/erişim) ok=False + error gerekçesi döner."""
    result = verify_firmware_checksum("/nonexistent/path/fw.bin", "abc123")

    assert result["ok"] is False
    assert "error" in result


def test_verify_firmware_checksum_case_insensitive(tmp_path):
    """Büyük/küçük harf farkı ok eşleşmesini bozmaz."""
    binary = tmp_path / "fw.bin"
    binary.write_bytes(b"data")
    expected = hashlib.sha256(b"data").hexdigest().upper()

    result = verify_firmware_checksum(str(binary), expected)

    assert result["ok"] is True


# ===== upload_firmware (§9) =====


def test_upload_firmware_computes_checksum_and_registers(tmp_path):
    """Firmware SHA256 özeti hesaplanıp 'available' durumda kaydedilir."""
    binary = tmp_path / "fw.bin"
    binary.write_bytes(b"content")
    db = _db_with()

    with patch("app.iot.ota.db", db):
        firmware = OTAManager.upload_firmware("2.0.0", str(binary), "new features")

    assert firmware["version"] == "2.0.0"
    assert firmware["status"] == "available"
    assert firmware["checksum_sha256"] == hashlib.sha256(b"content").hexdigest()
    assert firmware["device_types"] == ["esp32-s3"]
    db.firmware.insert_one.assert_called_once()


def test_upload_firmware_custom_device_types(tmp_path):
    """device_types verilirse kayıtta kullanılır."""
    binary = tmp_path / "fw.bin"
    binary.write_bytes(b"x")
    db = _db_with()

    with patch("app.iot.ota.db", db):
        firmware = OTAManager.upload_firmware(
            "1.0.0", str(binary), device_types=["esp32-c3"]
        )

    assert firmware["device_types"] == ["esp32-c3"]


# ===== check_update: semver karşılaştırmalı güncelleme kontrolü (§9) =====


def test_check_update_no_device_returns_none():
    """Cihaz kaydı yoksa None döner."""
    db = _db_with(device=None)

    with patch("app.iot.ota.db", db):
        assert OTAManager.check_update("dev-1") is None


def test_check_update_available_when_newer():
    """Cihazdan daha yeni bir sürüm varsa available=True ve indirme URL'i döner."""
    device = {
        "device_id": "dev-1",
        "firmware_version": "1.0.0",
        "device_type": "esp32-s3",
    }
    candidates = [
        {
            "_id": "fw-1",
            "version": "2.0.0",
            "changelog": "major",
            "checksum_sha256": "abc",
        }
    ]
    db = _db_with(device=device, firmware_candidates=candidates)

    with patch("app.iot.ota.db", db):
        result = OTAManager.check_update("dev-1")

    assert result["available"] is True
    assert result["version"] == "2.0.0"
    assert result["checksum"] == "abc"
    assert result["download_url"] == "/api/iot/firmware/fw-1/download"


def test_check_update_not_available_when_no_newer():
    """Cihaz zaten en yeni sürümdeyse available=False döner."""
    device = {
        "device_id": "dev-1",
        "firmware_version": "2.0.0",
        "device_type": "esp32-s3",
    }
    candidates = [{"_id": "fw-1", "version": "1.5.0", "checksum_sha256": "abc"}]
    db = _db_with(device=device, firmware_candidates=candidates)

    with patch("app.iot.ota.db", db):
        result = OTAManager.check_update("dev-1")

    assert result["available"] is False
    assert result["current_version"] == "2.0.0"


def test_check_update_picks_highest_candidate():
    """Birden fazla aday varsa en yüksek semver seçilir."""
    device = {
        "device_id": "dev-1",
        "firmware_version": "1.0.0",
        "device_type": "esp32-s3",
    }
    candidates = [
        {"_id": "fw-1", "version": "1.5.0", "checksum_sha256": "a"},
        {"_id": "fw-2", "version": "2.3.0", "checksum_sha256": "b"},
        {"_id": "fw-3", "version": "1.9.9", "checksum_sha256": "c"},
    ]
    db = _db_with(device=device, firmware_candidates=candidates)

    with patch("app.iot.ota.db", db):
        result = OTAManager.check_update("dev-1")

    assert result["version"] == "2.3.0"


def test_check_update_ignores_unparseable_candidates():
    """Geçersiz semver'li adaylar atlanır; geçerli en yeni seçilir."""
    device = {
        "device_id": "dev-1",
        "firmware_version": "1.0.0",
        "device_type": "esp32-s3",
    }
    candidates = [
        {"_id": "fw-1", "version": "not-a-version", "checksum_sha256": "a"},
        {"_id": "fw-2", "version": "2.0.0", "checksum_sha256": "b"},
    ]
    db = _db_with(device=device, firmware_candidates=candidates)

    with patch("app.iot.ota.db", db):
        result = OTAManager.check_update("dev-1")

    assert result["available"] is True
    assert result["version"] == "2.0.0"


# ===== start_update / complete_update (§9) =====


def test_start_update_marks_in_progress():
    """start_update ota_updates kaydı oluşturur ve update_id + durumu döner."""
    db = _db_with()

    with patch("app.iot.ota.db", db):
        result = OTAManager.start_update("dev-1", "2.0.0")

    assert result == {"update_id": "upd-1", "status": "in_progress"}
    db.ota_updates.insert_one.assert_called_once()


def test_complete_update_success_updates_device_version():
    """Başarılı tamamlama cihazın firmware_version alanını güncelleyip başarı durumu döner."""
    db = _db_with()

    with patch("app.iot.ota.db", db):
        result = OTAManager.complete_update("dev-1", "2.0.0", success=True)

    assert result["status"] == "completed"
    # Başarı durumunda cihaz sürümü güncellenir.
    db.devices.update_one.assert_called_once()
    args = db.devices.update_one.call_args[0]
    assert args[1]["$set"]["firmware_version"] == "2.0.0"


def test_complete_update_failure_records_error():
    """Başarısız tamamlama hatayı kaydeder; cihaz sürümünü güncellemez."""
    db = _db_with()

    with patch("app.iot.ota.db", db):
        result = OTAManager.complete_update(
            "dev-1", "2.0.0", success=False, error_msg="flash failed"
        )

    assert result["status"] == "failed"
    # Başarısızsa cihaz sürümü değiştirilmez.
    db.devices.update_one.assert_not_called()


# ===== get_update_history (§9) =====


def test_get_update_history_returns_sorted_records():
    """Cihazın OTA geçmişi started_at'e göre azalan döner."""
    history = [
        {"device_id": "dev-1", "firmware_version": "2.0.0", "status": "completed"},
        {"device_id": "dev-1", "firmware_version": "1.0.0", "status": "completed"},
    ]
    db = MagicMock()
    db.ota_updates.find.return_value.sort.return_value = history

    with patch("app.iot.ota.db", db):
        result = OTAManager.get_update_history("dev-1")

    assert result == history


import sys
from unittest.mock import MagicMock


# packaging kütüphanesi küresel ortamda bulunmayabilir; bu durumda
# check_update içindeki _parse 'except ImportError' dalı çalıştığından
# emin olalım.
def test_parse_without_packaging_returns_none():
    """packaging mevcut değilse check_update hiçbir firmware için
    'available' olarak değerlendirme yapmaz (68-69)."""
    db = MagicMock()
    db.devices.find_one.return_value = {
        "_id": "dev-001",
        "device_id": "dev-001",
        "firmware_version": "1.2.3",
    }
    db.firmware.find.return_value.sort.return_value.limit.return_value = [
        {
            "_id": "fw-1",
            "version": "9.9.9",
            "device_types": ["esp32-s3"],
            "status": "available",
            "checksum_sha256": "abc",
            "download_url": "http://example.com/fw.bin",
            "size": 1024,
        }
    ]

    import app.iot.ota as ota_mod

    with patch.dict(sys.modules, {"packaging": None, "packaging.version": None}):
        with patch("app.iot.ota.db", db):
            result = ota_mod.OTAManager.check_update("dev-001")

    assert result == {"available": False, "current_version": "1.2.3"}


def test_check_update_returns_available_node_for_supported_firmware():
    """packaging kuruluysa, check_update 'available' firmware döner (§9)."""
    db = MagicMock()
    db.devices.find_one.return_value = {
        "_id": "dev-001",
        "device_id": "dev-001",
        "firmware_version": "1.2.3",
    }
    db.firmware.find.return_value.sort.return_value.limit.return_value = [
        {
            "_id": "fw-1",
            "version": "1.3.0",
            "device_types": ["esp32-s3"],
            "status": "available",
            "checksum_sha256": "abc",
            "download_url": "http://example.com/fw.bin",
            "size": 1024,
        }
    ]

    with patch("app.iot.ota.db", db):
        result = OTAManager.check_update("dev-001")

    assert result is not None
    assert result["available"] is True
    assert result["version"] == "1.3.0"
    assert result["download_url"] == "/api/iot/firmware/fw-1/download"
    assert result["checksum"] == "abc"


def test_check_update_returns_none_when_no_supported_firmware():
    """Yüzden desteklenen firmware yoksa check_update mevcut firmware için
    'available': False döner (68-69)."""
    db = MagicMock()
    db.devices.find_one.return_value = {
        "_id": "dev-001",
        "device_id": "dev-001",
        "firmware_version": "1.2.3",
    }
    db.firmware.find.return_value.sort.return_value.limit.return_value = [
        {
            "_id": "fw-1",
            "version": "1.2.3",
            "device_types": ["esp32-s3"],
            "status": "available",
            "checksum_sha256": "abc",
            "download_url": "http://example.com/fw.bin",
            "size": 1024,
        }
    ]

    with patch("app.iot.ota.db", db):
        result = OTAManager.check_update("dev-001")

    assert result == {"available": False, "current_version": "1.2.3"}


# ===== get_firmware_binary (§9.46 — indirme öncesi SHA256 doğrulaması) =====

_FW_ID = "65f000000000000000000001"  # geçerli ObjectId hex (ObjectId() gerekir)


def test_get_firmware_binary_not_found_returns_none():
    """Firmware kaydı yoksa None döner (route 404 üretir)."""
    db = _db_with()
    db.firmware.find_one.return_value = None

    with patch("app.iot.ota.db", db):
        result = OTAManager.get_firmware_binary(_FW_ID)

    assert result is None
    db.firmware.find_one.assert_called_once()


def test_get_firmware_binary_verified_returns_matching_meta(tmp_path):
    """Dosya içeriği kayıtlı checksum ile eşleşirse checksum_matches=True döner."""
    binary = tmp_path / "fw.bin"
    payload = b"verified-firmware-bytes"
    binary.write_bytes(payload)
    expected = hashlib.sha256(payload).hexdigest()
    db = _db_with()
    db.firmware.find_one.return_value = {
        "_id": _FW_ID,
        "binary_path": str(binary),
        "checksum_sha256": expected,
        "version": "5.0.0",
    }

    with patch("app.iot.ota.db", db):
        meta = OTAManager.get_firmware_binary(_FW_ID)

    assert meta["path"] == str(binary)
    assert meta["checksum"] == expected
    assert meta["version"] == "5.0.0"
    assert meta["checksum_matches"] is True
    # Doğrulama zaman damgası ISO8601 olarak kaydedilir.
    assert "checksum_verified_at" in meta
    # Başarıda hata alanı eklenmez.
    assert "checksum_error" not in meta


def test_get_firmware_binary_mismatched_checksum_returns_false(tmp_path):
    """Dosya elle değiştirilmişse checksum_matches=False döner (route 409)."""
    binary = tmp_path / "fw.bin"
    binary.write_bytes(b"tampered-content")
    wrong = hashlib.sha256(b"original-content").hexdigest()
    db = _db_with()
    db.firmware.find_one.return_value = {
        "_id": _FW_ID,
        "binary_path": str(binary),
        "checksum_sha256": wrong,
        "version": "5.0.1",
    }

    with patch("app.iot.ota.db", db):
        meta = OTAManager.get_firmware_binary(_FW_ID)

    assert meta["checksum_matches"] is False
    # Uyuşmazlıkta "error" yok (dosya okundu, sadece özet farklı) → alan eklenmez.
    assert "checksum_error" not in meta


def test_get_firmware_binary_unreadable_file_includes_error(tmp_path):
    """Dosya diskte yoksa sessizce geçilmez: checksum_error gerekçesi döner (188-189)."""
    missing = str(tmp_path / "does-not-exist.bin")
    db = _db_with()
    db.firmware.find_one.return_value = {
        "_id": _FW_ID,
        "binary_path": missing,
        "checksum_sha256": hashlib.sha256(b"x").hexdigest(),
        "version": "5.0.2",
    }

    with patch("app.iot.ota.db", db):
        meta = OTAManager.get_firmware_binary(_FW_ID)

    assert meta["checksum_matches"] is False
    # OSError gerekçesi checksum_error alanına taşınır.
    assert meta["checksum_error"]
