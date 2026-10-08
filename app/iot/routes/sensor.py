"""IoT sensor data endpoints.

Routes:
- POST /heartbeat                         - device heartbeat (auto-register)
- POST /data                              - sensor data upload (device auth)
"""
import logging
from datetime import UTC, datetime

from flask import Blueprint
from flask import jsonify
from flask import request

from app import limiter
from app.core.security import device_auth_required
from app.database import db
from app.iot.manager import iot_manager
from app.schemas import ApiResponse

logger = logging.getLogger(__name__)

iot_bp = Blueprint("iot_sensor", __name__, url_prefix="/api/iot")


def _ensure_device_registered(device_id, device_type="esp32", **extra):
    """Return existing device or None (no auto-register for security)."""
    device = db.devices.find_one({"device_id": device_id})
    if device:
        return device, False
    return None, False


@iot_bp.route("/heartbeat", methods=["POST"])
@limiter.limit("60 per minute")
def heartbeat():
    """Device heartbeat - auto-register + authorization check."""
    data = request.get_json()
    if not data:
        return jsonify(ApiResponse(success=False, error="JSON body gerekli").__dict__), 400
    device_id = data.get("device_id")
    if not device_id:
        return jsonify(ApiResponse(success=False, error="device_id gerekli").__dict__), 400

    # 1) Cihaz kaydli mi? Yoksa hatirlatma mesaji (DB write engeli)
    device, _was_new = _ensure_device_registered(
        device_id,
        device_type=data.get("device_type", "esp32"),
        firmware_version=data.get("firmware_version"),
        ip_address=request.remote_addr,
        location=data.get("location"),
    )
    if device is None:
        return jsonify(ApiResponse(success=False, error="Cihaz kayitli degil. Once kullanici/admin panelinden kaydedin.",
                                    data={"device_id": device_id, "authorized": False}).__dict__), 404

    # 2) Yetki kontrolü - admin onay gelene kadar veri kabul etme
    if not device.get("authorized", False):
        return jsonify(ApiResponse(success=False, error="Cihaz yetkisi yok. Admin panelinden yetkilendirin.").__dict__), 403

    # 3) Yetkili heartbeat guncelle
    iot_manager.heartbeat(
        device_id=device_id,
        device_type=data.get("device_type", "esp32"),
        battery_level=data.get("battery_level"),
        firmware_version=data.get("firmware_version"),
        signal_strength=data.get("rssi"),
        ip_address=request.remote_addr,
    )

    # 4) Bekleyen komutlar kontrol et
    commands = iot_manager.get_pending_commands(device_id)

    return jsonify(ApiResponse(success=True, data={
        "commands": commands,
        "device_name": device.get("device_name"),
        "user_id": device.get("user_id"),
    }).__dict__)


@iot_bp.route("/data", methods=["POST"])
@limiter.limit("120 per minute")
@device_auth_required
def sensor_data():
    """Receive sensor data from authenticated device."""
    data = request.get_json(silent=True) or {}
    payload = data.get("payload", {})

    # Normalize device_id from common locations
    device_id = data.get("device_id") or payload.get("device_id") or request.remote_addr

    # Extract reading fields with fallbacks
    reading = {
        "battery": payload.get("battery_level", payload.get("battery")),
        "temperature": payload.get("temperature", payload.get("temp")),
        "humidity": payload.get("humidity", payload.get("humi")),
        "soil_moisture": payload.get("soil_moisture", payload.get("moisture")),
        "light": payload.get("light", payload.get("lux")),
        "raw": payload.get("raw", {}),
    }

    # Save to DB
    db.sensor_readings.insert_one({
        "device_id": device_id,
        "timestamp": datetime.now(tz=UTC),
        "reading": reading,
        "source": payload.get("source", "unknown"),
    })

    # Optional: broadcast to websocket
    from app.services.websocket import broadcast_sensor_data
    broadcast_sensor_data(device_id, reading, timestamp=datetime.now(tz=UTC))

    return jsonify(ApiResponse(success=True, data={
        "device_id": device_id,
        "timestamp": datetime.now(tz=UTC).isoformat(),
        "reading": reading,
    }).__dict__)
