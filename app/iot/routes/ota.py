"""IoT OTA (Over-The-Air) update endpoints.

Routes:
- POST /ota/check                          - firmware version check (device auth)
- POST /ota/report                         - OTA report upload (device auth)
- GET  /firmware/<firmware_id>/download    - firmware download (device auth)
"""

import logging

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
        return jsonify(ApiResponse(success=False, error="device_id gerekli").__dict__), 400

    fw = OTAManager.check_update(device_id)
    if not fw:
        return jsonify(ApiResponse(success=False, error="Cihaz bulunamadi").__dict__), 404

    return jsonify(ApiResponse(success=True, data={
        "device_id": device_id,
        "device_firmware": fw.get("current_version", "unknown"),
        "latest_firmware": fw.get("version"),
        "available": fw.get("available", False),
        "update_url": fw.get("download_url"),
    }).__dict__)


@iot_bp.route("/ota/report", methods=["POST"])
@limiter.limit("60 per minute")
@device_auth_required
def ota_report():
    """Upload OTA update report from device."""
    data = request.get_json(silent=True) or {}
    device_id = data.get("device_id")

    if not device_id:
        return jsonify(ApiResponse(success=False, error="device_id gerekli").__dict__), 400

    # complete_update() is `firmware_version` (target firmware) parameter;
    # device shipments use "device_firmware" or "target_firmware", so
    # accept either of those fields (plus the historical "firmware_version").
    target_firmware = (
        data.get("device_firmware")
        or data.get("target_firmware")
        or data.get("firmware_version")
    )
    if not target_firmware:
        return jsonify(ApiResponse(success=False, error="firmware_version gerekli").__dict__), 400

    success = bool(data.get("success", False))

    report = {
        "device_id": device_id,
        "device_firmware": data.get("device_firmware"),
        "target_firmware": data.get("target_firmware"),
        "status": data.get("status", "unknown"),
        "duration_seconds": data.get("duration_seconds"),
        "signed": data.get("signed", False),
        "timestamp": data.get("timestamp") or None,
    }

    result = OTAManager.complete_update(
        device_id,
        target_firmware,
        success,
        error_msg=data.get("error", ""),
    )

    # Send notification to admin
    from app.services import notifications
    try:
        notifications.evaluate_reading(device_id, report)
    except Exception as e:
        logger.warning(f"OTA report notification failed: {e}")

    return jsonify(ApiResponse(success=True, data={
        "device_id": device_id,
        "report": report,
        "result": result,
    }).__dict__)


@iot_bp.route("/firmware/<firmware_id>/download", methods=["GET"])
@limiter.limit("10 per minute")
@device_auth_required
def firmware_download(firmware_id):
    """Download firmware binary for update."""
    fw = OTAManager.get_firmware_binary(firmware_id)
    if not fw:
        return jsonify(ApiResponse(success=False, error="Firmware bulunamadi").__dict__), 404

    # Bütünlük kontrolü (9.46): dosya icerigi kayitli checksum ile
    # eslesmiyorsa dagitim yapilmaz.
    if not fw.get("checksum_matches", False):
        logger.error(
            "Firmware butunluk dogrulamasi basarisiz: %s (beklenen=%s, hata=%s)",
            fw.get("path"),
            fw.get("checksum"),
            fw.get("checksum_error", "eslesmedi"),
        )
        return jsonify(ApiResponse(success=False, error="Firmware butunluk dogrulamasi basarisiz").__dict__), 409

    try:
        return send_file(
            fw["path"],
            mimetype="application/octet-stream",
            as_attachment=True,
            download_name=f"{firmware_id}.bin",
        )
    except Exception as e:
        logger.error(f"Firmware download failed: {e}")
        return jsonify(ApiResponse(success=False, error="Firmware okuma hatasi").__dict__), 500
