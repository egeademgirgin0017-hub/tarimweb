"""IoT device management endpoints.

Routes:
- GET  /devices                          - list devices (admin)
- GET  /devices/<device_id>              - get device (admin)
- POST /devices/<device_id>/command      - send command (admin)
- GET  /stats                            - IoT stats (admin)
- GET  /health                           - IoT health (admin)
- _ensure_device_registered              - helper
"""

import logging
from datetime import UTC
from datetime import datetime

from flask import Blueprint
from flask import jsonify
from flask import request

from app import limiter
from app.core.security import device_auth_required
from app.core.security import role_required
from app.core.security import user_auth_required
from app.database import db
from app.iot.manager import iot_manager
from app.schemas import ApiResponse

logger = logging.getLogger(__name__)

iot_bp = Blueprint("iot_device", __name__, url_prefix="/api/iot")


def _ensure_device_registered(device_id, device_type="esp32", **extra):
    """Return existing device or None (no auto-register for security)."""
    device = db.devices.find_one({"device_id": device_id})
    if device:
        return device, False
    return None, False


@iot_bp.route("/devices", methods=["GET"])
@user_auth_required
@role_required("admin")
def list_devices():
    """Return all registered IoT devices (admin only)."""
    page = request.args.get("page", 1, type=int)
    per_page = request.args.get("per_page", 50, type=int)
    devices = list(
        db.devices.find({})
        .sort("registered_at", -1)
        .skip((page - 1) * per_page)
        .limit(per_page)
    )
    for d in devices:
        d["_id"] = str(d.get("_id"))
    return jsonify(
        ApiResponse(
            success=True, data={"devices": devices, "page": page, "per_page": per_page}
        ).__dict__
    )


@iot_bp.route("/devices/<device_id>", methods=["GET"])
@user_auth_required
@role_required("admin")
def get_device(device_id):
    """Return a single device details."""
    device = db.devices.find_one({"device_id": device_id})
    if not device:
        return (
            jsonify(ApiResponse(success=False, error="Cihaz bulunamadı").__dict__),
            404,
        )
    device["_id"] = str(device.get("_id"))
    return jsonify(ApiResponse(success=True, data={"device": device}).__dict__)


@iot_bp.route("/devices/<device_id>/command", methods=["POST"])
@user_auth_required
@role_required("admin")
def send_command(device_id):
    """Send a command to a registered device (admin only)."""
    data = request.get_json(silent=True) or {}
    command = data.get("command")
    payload = data.get("payload", {})
    if not command:
        return (
            jsonify(ApiResponse(success=False, error="command gerekli").__dict__),
            400,
        )
    ok = iot_manager.send_command(device_id, command, payload)
    if not ok:
        return (
            jsonify(ApiResponse(success=False, error="Komut gonderilemedi").__dict__),
            500,
        )
    return jsonify(
        ApiResponse(
            success=True,
            data={"device_id": device_id, "command": command, "payload": payload},
        ).__dict__
    )


@iot_bp.route("/stats", methods=["GET"])
@user_auth_required
@role_required("admin")
def iot_stats():
    """IoT istatistikleri (yalnizca admin)."""
    return jsonify(ApiResponse(success=True, data=iot_manager.get_stats()).__dict__)


@iot_bp.route("/health", methods=["GET"])
@user_auth_required
def iot_health():
    """IoT modülü sağlık durumu"""
    stats = iot_manager.get_stats()
    stale_devices = iot_manager.check_stale_devices()

    return jsonify(
        ApiResponse(
            success=True,
            data={
                "stats": stats,
                "stale_devices": stale_devices,
                "status": "healthy" if stats["online"] > 0 else "degraded",
            },
        ).__dict__
    )
