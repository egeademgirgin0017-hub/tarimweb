"""IoT OTA (Over-The-Air) update endpoints.

Routes:
- POST /ota/check                          - firmware version check (device auth)
- POST /ota/report                         - OTA report upload (device auth)
- GET  /firmware/<firmware_id>/download    - firmware download (device auth)
"""

import logging
import os

from flask import Blueprint
from flask import jsonify
from flask import request
from flask import send_file

from app import limiter
from app.core.security import device_auth_required
from app.iot.ota import OTAManager
from app.schemas import ApiResponse

logger = logging.getLogger(__name__)

iot_bp = Blueprint("iot_ota", __name__, url_prefix="/api/iot")


@iot_bp.route("/ota/check", methods=["POST"])
@limiter.limit("30 per minute")
@device_auth_required
def ota_check():
    """Check available firmware version for device."""
    data = request.get_json(silent=True) or {}
    device_id = data.get("device_id")

    if not device_id:
        return (
            jsonify(ApiResponse(success=False, error="device_id gerekli").__dict__),
            400,
        )

    fw = OTAManager.check_update(device_id)
    if not fw:
        return (
            jsonify(ApiResponse(success=False, error="Cihaz bulunamadi").__dict__),
            404,
        )

    # Sözleşme: `check_update` çıktısı DOĞRUDAN dönür (available/version/
    # changelog/checksum/download_url). Yeniden sarmak alan adlarını
    # değiştirir ve cihaz istemcisi (test_2fa_ota_audit: data["version"],
    # data["download_url"]) bozuk yük görür.
    return jsonify(ApiResponse(success=True, data=fw).__dict__)


@iot_bp.route("/ota/report", methods=["POST"])
@limiter.limit("60 per minute")
@device_auth_required
def ota_report():
    """Cihaz OTA sonucunu bildirir (basari/basarisizlik)."""
    data = request.get_json(silent=True) or {}
    device_id = data.get("device_id")
    version = data.get("firmware_version")
    if not device_id or not version:
        return (
            jsonify(
                ApiResponse(
                    success=False, error="device_id ve firmware_version gerekli"
                ).__dict__
            ),
            400,
        )

    success = bool(data.get("success", False))
    result = OTAManager.complete_update(
        device_id, version, success, data.get("error", "")
    )
    return jsonify(ApiResponse(success=True, data=result).__dict__)


@iot_bp.route("/firmware/<firmware_id>/download", methods=["GET"])
@limiter.limit("10 per minute")
@device_auth_required
def firmware_download(firmware_id):
    """Firmware binary indirme (ESP32 bootloader, token zorunlu)."""
    info = OTAManager.get_firmware_binary(firmware_id)
    if not info:
        return (
            jsonify(ApiResponse(success=False, error="Firmware bulunamadi").__dict__),
            404,
        )

    binary_path = info["path"]
    if not os.path.isfile(binary_path):
        logger.error("Firmware dosyasi diskte yok: %s", binary_path)
        return (
            jsonify(
                ApiResponse(
                    success=False, error="Firmware dosyasi mevcut degil"
                ).__dict__
            ),
            404,
        )

    # Bütünlük kontrolü (9.46): dosya diskte var ama içeriği kayıtlı SHA256 ile
    # eşleşmiyorsa (değiştirilmiş/karışmış dosya) dağıtım yapılmamalı.
    # `get_firmware_binary` doğrulamayı yapıp `checksum_matches` döndürür.
    if not info.get("checksum_matches", False):
        logger.error(
            "Firmware butunluk dogrulamasi basarisiz: %s (beklenen=%s, hesaplanan=%s)",
            binary_path,
            info.get("checksum"),
            info.get("checksum_error", "eslesmedi"),
        )
        return (
            jsonify(
                ApiResponse(
                    success=False,
                    error="Firmware butunluk dogrulamasi basarisiz",
                ).__dict__
            ),
            409,
        )

    return send_file(
        binary_path,
        mimetype="application/octet-stream",
        as_attachment=False,
        download_name=f"toprak-firmware-{info['version']}.bin",
    )
