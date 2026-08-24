from flask import Blueprint, request, jsonify
from datetime import datetime
from app.database import db
from app.core.security import device_auth_required

sensors_bp = Blueprint("sensors", __name__, url_prefix="/api/sensors")

VALID_RANGES = {
    "temperature": (-40, 60),
    "humidity": (0, 100),
    "soil_moisture": (0, 100),
    "light": (0, 100000),
}


def validate_reading(data):
    errors = []
    for field, (low, high) in VALID_RANGES.items():
        value = data.get(field)
        if value is None:
            continue
        if not isinstance(value, (int, float)):
            errors.append(f"{field} sayısal olmalı")
            continue
        if value < low or value > high:
            errors.append(f"{field} beklenen aralık dışında ({low} - {high})")
    return errors


@sensors_bp.route("/data", methods=["POST"])
@device_auth_required
def send_sensor_data():
    data = request.get_json(silent=True) or {}
    device = request.device

    errors = validate_reading(data)
    if errors:
        return jsonify({"error": "Geçersiz sensör verisi", "details": errors}), 400

    reading = {
        "timestamp": datetime.utcnow(),
        "metadata": {
            "device_id": str(device["_id"]),
            "user_id": device["user_id"],
        },
        "temperature": data.get("temperature"),
        "humidity": data.get("humidity"),
        "soil_moisture": data.get("soil_moisture"),
        "light": data.get("light"),
    }

    db.sensor_readings.insert_one(reading)

    db.devices.update_one(
        {"_id": device["_id"]},
        {"$set": {"status": "online", "last_seen": datetime.utcnow()}}
    )

    return jsonify({"message": "Veri kaydedildi"}), 201


@sensors_bp.route("/data/<device_id>", methods=["GET"])
def get_sensor_data(device_id):
    limit = int(request.args.get("limit", 50))

    readings = list(
        db.sensor_readings
        .find({"metadata.device_id": device_id})
        .sort("timestamp", -1)
        .limit(limit)
    )

    for r in readings:
        r["_id"] = str(r["_id"])

    return jsonify({"count": len(readings), "readings": readings}), 200