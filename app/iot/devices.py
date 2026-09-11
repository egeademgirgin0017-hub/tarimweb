"""
IoT Yönetim Sistemi
====================
IoT cihazları ve protokolleri.
"""

from flask import Blueprint, jsonify, request
from app.core.security import user_auth_required
from app.database import db
from datetime import datetime
from bson import ObjectId

iot_management_bp = Blueprint("iot_management", __name__, url_prefix="/api/iot")


@iot_management_bp.route("/devices", methods=["GET"])
@user_auth_required
def list_iot_devices():
    """IoT cihazlarını listele."""
    try:
        devices = list(db.devices.find({"user_id": request.user_id}).sort("created_at", -1))
        
        for device in devices:
            device["_id"] = str(device["_id"])
            if "created_at" in device:
                device["created_at"] = device["created_at"].isoformat()
            if "last_seen" in device:
                device["last_seen"] = device["last_seen"].isoformat()
        
        return jsonify({"devices": devices, "count": len(devices)}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@iot_management_bp.route("/devices/<device_id>/status", methods=["GET"])
@user_auth_required
def get_device_status(device_id):
    """IoT cihaz durumunu getir."""
    try:
        device = db.devices.find_one({"_id": ObjectId(device_id), "user_id": request.user_id})
        
        if not device:
            return jsonify({"error": "Cihaz bulunamadı"}), 404
        
        # Son sensör verileri
        latest_reading = db.sensor_readings.find_one(
            {"device_id": device.get("device_id")},
            sort=[("timestamp", -1)]
        )
        
        status = {
            "device_id": str(device["_id"]),
            "device_name": device.get("device_name"),
            "status": device.get("status", "offline"),
            "last_seen": device.get("last_seen"),
            "latest_reading": latest_reading,
        }
        
        return jsonify(status), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@iot_management_bp.route("/devices/<device_id>/command", methods=["POST"])
@user_auth_required
def send_command(device_id):
    """IoT cihaza komut gönder."""
    try:
        data = request.get_json()
        command = data.get("command")
        
        # Komut kaydı
        command_record = {
            "device_id": device_id,
            "user_id": request.user_id,
            "command": command,
            "status": "sent",
            "sent_at": datetime.utcnow(),
        }
        
        db.device_commands.insert_one(command_record)
        
        return jsonify({"message": "Komut gönderildi", "command": command_record}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@iot_management_bp.route("/mqtt/config", methods=["GET"])
@user_auth_required
def get_mqtt_config():
    """MQTP konfigürasyonunu getir."""
    from app.core.config import Config
    
    config = {
        "broker": Config.MQTT_BROKER if hasattr(Config, 'MQTT_BROKER') else "localhost",
        "port": Config.MQTT_PORT if hasattr(Config, 'MQTT_PORT') else 1883,
        "username": Config.MQTT_USERNAME if hasattr(Config, 'MQTT_USERNAME') else "",
        "topic_prefix": f"user/{request.user_id}",
    }
    
    return jsonify(config), 200
