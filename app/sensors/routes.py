import random
from datetime import UTC
from datetime import datetime
from datetime import timedelta

from bson import ObjectId
from bson.errors import InvalidId
from flask import Blueprint
from flask import current_app
from flask import jsonify
from flask import request

from app.core.security import device_auth_required
from app.core.security import user_auth_required
from app.database import db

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
        "timestamp": datetime.now(UTC).replace(tzinfo=None),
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
        {
            "$set": {
                "status": "online",
                "last_seen": datetime.now(UTC).replace(tzinfo=None),
            }
        },
    )

    # WebSocket ile canlı veri gönder
    try:
        from app.services.websocket import broadcast_sensor_data

        broadcast_sensor_data(device["user_id"], str(device["_id"]), reading)
    except (ImportError, RuntimeError, TypeError, ValueError, AttributeError) as exc:
        # WebSocket yayını başarısız olsa da veri kaydedilmiş olur;
        # ama hatayı yutmayalım, loglayalım
        current_app.logger.warning("WebSocket yayın hatası: %s", exc)

    # Kullanıcı ayarlarındaki eşikleri değerlendir, bildirim üret
    from app.services.notifications import evaluate_reading

    evaluate_reading(device["user_id"], str(device["_id"]), device.get("farm_id"), data)

    return jsonify({"message": "Veri kaydedildi"}), 201


DEMO_BASE = {
    "temperature": 24,
    "humidity": 61,
    "soil_moisture": 38,
    "light": 720,
}


def _owned_device(device_id, user_id):
    try:
        oid = ObjectId(device_id)
    except (InvalidId, TypeError):
        return None
    return db.devices.find_one({"_id": oid, "user_id": user_id})


@sensors_bp.route("/simulate", methods=["POST"])
@user_auth_required
def simulate_sensor_data():
    """ESP yokken test-requests/send_sensor_data.json ile aynı sözleşmeye sahte okuma basar."""
    data = request.get_json(silent=True) or {}
    device_id = data.get("device_id")
    try:
        count = int(data.get("count", 12))
    except (TypeError, ValueError):
        return jsonify({"error": "count sayısal olmalı"}), 400

    count = max(2, min(count, 50))
    if not device_id:
        return jsonify({"error": "device_id zorunludur"}), 400

    device = _owned_device(device_id, request.user_id)
    if not device:
        return jsonify({"error": "Cihaz bulunamadı"}), 404

    now = datetime.now(UTC).replace(tzinfo=None)
    docs = []
    for i in range(count):
        soil = max(
            0, min(100, round(DEMO_BASE["soil_moisture"] + random.uniform(-8, 8), 1))
        )
        humidity = max(
            0, min(100, round(DEMO_BASE["humidity"] + random.uniform(-5, 5), 1))
        )
        temperature = max(
            -40, min(60, round(DEMO_BASE["temperature"] + random.uniform(-2, 2), 1))
        )
        light = max(0, min(100000, round(DEMO_BASE["light"] + random.uniform(-80, 80))))
        docs.append(
            {
                "timestamp": now - timedelta(minutes=(count - 1 - i) * 10),
                "metadata": {
                    "device_id": str(device["_id"]),
                    "user_id": device["user_id"],
                },
                "temperature": temperature,
                "humidity": humidity,
                "soil_moisture": soil,
                "light": light,
            }
        )

    db.sensor_readings.insert_many(docs)
    db.devices.update_one(
        {"_id": device["_id"]},
        {
            "$set": {
                "status": "online",
                "last_seen": datetime.now(UTC).replace(tzinfo=None),
            }
        },
    )

    return jsonify({"message": "Sahte ölçümler kaydedildi", "count": count}), 201


@sensors_bp.route("/data/<device_id>", methods=["GET"])
@user_auth_required
def get_sensor_data(device_id):
    device = _owned_device(device_id, request.user_id)
    if not device:
        return jsonify({"error": "Cihaz bulunamadı"}), 404

    try:
        limit = int(request.args.get("limit", 50))
    except (TypeError, ValueError):
        limit = 50
    limit = max(1, min(limit, 200))

    readings = list(
        db.sensor_readings.find({"metadata.device_id": device_id})
        .sort("timestamp", -1)
        .limit(limit)
    )

    for r in readings:
        r["_id"] = str(r["_id"])

    return jsonify({"count": len(readings), "readings": readings}), 200
