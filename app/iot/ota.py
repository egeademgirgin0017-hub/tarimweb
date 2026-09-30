"""
OTA (Over-The-Air) Manager - Firmware updates for IoT devices.
"""

import hashlib
import logging
from datetime import UTC
from datetime import datetime
from typing import Optional

from bson import ObjectId

from app.database import db

logger = logging.getLogger(__name__)


class OTAManager:
    """Manage over-the-air firmware updates."""

    @staticmethod
    def upload_firmware(
        version: str,
        binary_path: str,
        changelog: str = "",
        device_types: Optional[list] = None,
    ) -> dict:
        """Register a new firmware version."""
        # Calculate checksum
        with open(binary_path, "rb") as f:
            checksum = hashlib.sha256(f.read()).hexdigest()

        firmware = {
            "version": version,
            "changelog": changelog,
            "checksum_sha256": checksum,
            "binary_path": binary_path,
            "device_types": device_types or ["esp32-s3"],
            "status": "available",
            "created_at": datetime.now(UTC),
        }

        result = db.firmware.insert_one(firmware)
        firmware["_id"] = result.inserted_id
        logger.info(f"Firmware v{version} uploaded (checksum: {checksum[:16]}...)")
        return firmware

    @staticmethod
    def check_update(device_id: str) -> Optional[dict]:
        """Check if an update is available for a device (semver karşılaştırma)."""
        device = db.devices.find_one({"device_id": device_id})
        if not device:
            return None

        current_version = str(device.get("firmware_version", "1.0.0"))
        device_type = device.get("device_type", "esp32-s3")

        candidates = list(
            db.firmware.find({"device_types": device_type, "status": "available"})
            .sort("created_at", -1)
            .limit(20)
        )

        def _parse(v):
            try:
                from packaging.version import InvalidVersion
                from packaging.version import Version
            except ImportError:
                return None
            try:
                return Version(str(v))
            except (InvalidVersion, TypeError):
                return None

        current_parsed = _parse(current_version)
        best = None
        best_parsed = None
        for fw in candidates:
            parsed = _parse(fw.get("version", ""))
            if parsed is None:
                continue
            if current_parsed is not None and parsed <= current_parsed:
                continue
            if best_parsed is None or parsed > best_parsed:
                best, best_parsed = fw, parsed

        if best_parsed is None:
            return {"available": False, "current_version": current_version}

        latest = best
        if latest:
            return {
                "available": True,
                "version": latest["version"],
                "changelog": latest.get("changelog", ""),
                "checksum": latest["checksum_sha256"],
                "download_url": f"/api/iot/firmware/{str(latest['_id'])}/download",
            }

        return {"available": False, "current_version": current_version}

    @staticmethod
    def start_update(device_id: str, firmware_version: str) -> dict:
        """Mark an update as in-progress for a device."""
        result = db.ota_updates.insert_one(
            {
                "device_id": device_id,
                "firmware_version": firmware_version,
                "status": "in_progress",
                "started_at": datetime.now(UTC),
            }
        )
        logger.info(f"OTA update started: {device_id} -> v{firmware_version}")
        return {"update_id": str(result.inserted_id), "status": "in_progress"}

    @staticmethod
    def complete_update(
        device_id: str, firmware_version: str, success: bool, error_msg: str = ""
    ) -> Optional[dict]:
        """Mark an OTA update as completed or failed."""
        status = "completed" if success else "failed"

        db.ota_updates.update_one(
            {"device_id": device_id, "firmware_version": firmware_version},
            {
                "$set": {
                    "status": status,
                    "completed_at": datetime.now(UTC),
                    "error": error_msg,
                },
                "$setOnInsert": {
                    "device_id": device_id,
                    "firmware_version": firmware_version,
                    "started_at": datetime.now(UTC),
                },
            },
            upsert=True,
        )

        if success:
            db.devices.update_one(
                {"device_id": device_id},
                {"$set": {"firmware_version": firmware_version}},
            )

        logger.info(f"OTA update {status}: {device_id} -> v{firmware_version}")
        return {"device_id": device_id, "version": firmware_version, "status": status}

    @staticmethod
    def get_update_history(device_id: str) -> list:
        """Get OTA update history for a device."""
        return list(
            db.ota_updates.find({"device_id": device_id}).sort("started_at", -1)
        )

    @staticmethod
    def get_firmware_binary(firmware_id: str) -> Optional[dict]:
        """Get firmware binary metadata for download.

        Dogrulama (9.46): bu metot yalnizca path + kayitli checksum'u
        donuyordu; dosya icerigi HICBIR zaman dogrulanmiyordu. Simdi
        `verify_firmware_checksum` cagriliyor: dosya disk hatasi, yanlis
        dosya veya elle degisiklikle bozulmus ise `checksum_matches=False`
        doner. firmware_download bu baytigi kontrol edip dagitimi durdurur.

        DIKKAT: sunucu tarafi kontrol asil guvenlik siniridir. Cihaz da
        dogrulamalidir (cihaz tarafinda o kod repoda YOK); sunucu
        dogrulamasi tek basina yeterli degildir, cihaz firmware guvenligi
        hala acik bir borc olarak kalir.
        """
        firmware = db.firmware.find_one({"_id": ObjectId(firmware_id)})
        if not firmware:
            return None

        meta = {
            "path": firmware["binary_path"],
            "checksum": firmware["checksum_sha256"],
            "version": firmware["version"],
        }

        # Dogrulama yapilamazsa (dosya yok/erisilemiyor) bunu sessizce
        # gecmeyelim: en az bir gerekce don.
        verification = verify_firmware_checksum(
            firmware["binary_path"], firmware["checksum_sha256"]
        )
        meta["checksum_matches"] = verification["ok"]
        meta["checksum_verified_at"] = datetime.now(UTC).isoformat()
        if verification.get("error"):
            meta["checksum_error"] = verification["error"]
        return meta


def verify_firmware_checksum(binary_path: str, expected_sha256: str) -> dict:
    """
    Firmware binary'nin SHA256 ozetini hesaplar ve beklenen degerle karsilastirir.
    OTA imza dogrulamasinin sunucu tarafi: ozet eslesmezse dagitim reddedilir.
    """
    import hashlib

    result = {
        "path": binary_path,
        "ok": False,
        "computed": None,
        "expected": expected_sha256,
    }
    try:
        h = hashlib.sha256()
        with open(binary_path, "rb") as fh:
            for chunk in iter(lambda: fh.read(65536), b""):
                h.update(chunk)
        result["computed"] = h.hexdigest()
        result["ok"] = (
            str(result["computed"]).lower() == (expected_sha256 or "").lower()
        )
    except OSError as exc:
        result["error"] = str(exc)
    return result
