import secrets
from datetime import UTC, datetime

from bson import ObjectId
from bson.errors import InvalidId
from flask import Blueprint, jsonify, request

from app.core.security import hash_device_token, user_auth_required
from app.database import db

devices_bp = Blueprint("devices", __name__, url_prefix="/api/devices")


@devices_bp.route("/register", methods=["POST"])
@user_auth_required
def register_device():
    data = request.get_json(silent=True) or {}

    device_name = data.get("device_name")
    location = data.get("location")
    farm_id = data.get("farm_id")  # opsiyonel

    if not device_name:
        return jsonify({"error": "device_name zorunludur"}), 400

    device_token = secrets.token_hex(32)

    # device_id alanını açıkça yaz: unique idx_devices_device_id index'i
    # olmayan alanlarda iki kayıt birden null çakışması (E11000 -> 503)
    # üretiyordu. _id ile aynı değer kullanılır (geriye dönük uyumlu).
    oid = ObjectId()
    device_doc = {
        "_id": oid,
        "device_id": str(oid),
        "user_id": request.user_id,
        "farm_id": farm_id,
        "device_name": device_name,
        "location": location,
        # Güvenlik: token plaintext saklanmaz, yalnızca SHA256 hash'i tutulur.
        # Plaintext token yalnızca kayıt yanıtında bir kez paylaşılır.
        "device_token_hash": hash_device_token(device_token),
        "status": "offline",
        "last_seen": None,
        "created_at": datetime.now(UTC).replace(tzinfo=None),
    }

    result = db.devices.insert_one(device_doc)

    return (
        jsonify(
            {
                "message": "Cihaz kaydedildi",
                "device_id": str(result.inserted_id),
                "device_token": device_token,
            }
        ),
        201,
    )



@devices_bp.route("", methods=["GET"])
@user_auth_required
def list_devices():
    # Kullanıcının kendi cihazları + henüz kullanıcıya atanmamış yetkili ESP cihazları
    # (admin panelinden eklenen ama henüz bir kullanıcıya bağlanmamış cihazlar)
    devices = list(
        db.devices.find(
            {
                "$or": [
                    {"user_id": request.user_id},
                    {"user_id": None, "authorized": True},
                    {"user_id": {"$exists": False}, "authorized": True},
                ],
            }
        )
    )
    farms = {
        str(f["_id"]): f.get("name")
        for f in db.farms.find({"user_id": request.user_id})
    }

    for d in devices:
        device_id = str(d["_id"])
        d["_id"] = device_id
        d.pop("device_token", None)
        d["farm_name"] = farms.get(d.get("farm_id")) if d.get("farm_id") else None
        if d.get("last_seen"):
            d["last_seen"] = d["last_seen"].isoformat() + "Z"
        if d.get("created_at"):
            d["created_at"] = d["created_at"].isoformat() + "Z"
        last = db.sensor_readings.find_one(
            {"metadata.device_id": device_id},
            sort=[("timestamp", -1)],
        )
        d["last_soil_moisture"] = last.get("soil_moisture") if last else None
        d["last_temperature"] = last.get("temperature") if last else None

    return jsonify({"count": len(devices), "devices": devices}), 200


@devices_bp.route("/<device_id>", methods=["GET"])
@user_auth_required
def get_device(device_id):
    try:
        oid = ObjectId(device_id)
    except (InvalidId, TypeError):
        return jsonify({"error": "Cihaz bulunamadı"}), 404

    device = db.devices.find_one({"_id": oid, "user_id": request.user_id})
    if not device:
        return jsonify({"error": "Cihaz bulunamadı"}), 404

    device["_id"] = str(device["_id"])
    device.pop("device_token", None)
    if device.get("last_seen"):
        device["last_seen"] = device["last_seen"].isoformat() + "Z"
    if device.get("created_at"):
        device["created_at"] = device["created_at"].isoformat() + "Z"
    return jsonify(device), 200


@devices_bp.route("/<device_id>", methods=["PATCH"])
@user_auth_required
def update_device(device_id):
    try:
        oid = ObjectId(device_id)
    except (InvalidId, TypeError):
        return jsonify({"error": "Cihaz bulunamadı"}), 404

    device = db.devices.find_one({"_id": oid, "user_id": request.user_id})
    if not device:
        return jsonify({"error": "Cihaz bulunamadı"}), 404

    data = request.get_json(silent=True) or {}
    updates = {}
    if "device_name" in data:
        updates["device_name"] = str(data["device_name"]).strip()
    if "location" in data:
        updates["location"] = str(data["location"]).strip() or None
    if "farm_id" in data:
        updates["farm_id"] = data.get("farm_id") or None
    if "status" in data:
        status = str(data["status"]).strip().lower()
        if status in ("online", "offline"):
            updates["status"] = status

    if updates:
        db.devices.update_one({"_id": oid}, {"$set": updates})
        device.update(updates)

    device["_id"] = str(device["_id"])
    device.pop("device_token", None)
    for key in ("last_seen", "created_at"):
        if isinstance(device.get(key), datetime):
            device[key] = device[key].isoformat() + "Z"
    return jsonify(device), 200


@devices_bp.route("/<device_id>", methods=["DELETE"])
@user_auth_required
def delete_device(device_id):
    try:
        oid = ObjectId(device_id)
    except (InvalidId, TypeError):
        return jsonify({"error": "Cihaz bulunamadı"}), 404

    result = db.devices.delete_one({"_id": oid, "user_id": request.user_id})
    if result.deleted_count == 0:
        return jsonify({"error": "Cihaz bulunamadı"}), 404
    return jsonify({"message": "Cihaz silindi"}), 200


@devices_bp.route("/<device_id>/stats", methods=["GET"])
@user_auth_required
def device_stats(device_id):
    """Cihaz istatistikleri (son 24 saat)."""
    try:
        oid = ObjectId(device_id)
    except (InvalidId, TypeError):
        return jsonify({"error": "Cihaz bulunamadı"}), 404
    device = db.devices.find_one({"_id": oid, "user_id": request.user_id})
    if not device:
        return jsonify({"error": "Cihaz bulunamadı"}), 404
    device_id_str = str(device["_id"])
    from datetime import timedelta

    since = datetime.now(UTC).replace(tzinfo=None) - timedelta(hours=24)
    readings = list(
        db.sensor_readings.find(
            {"metadata.device_id": device_id_str, "timestamp": {"$gte": since}}
        ).sort("timestamp", -1)
    )
    stats = {
        "device_id": device_id_str,
        "device_name": device.get("device_name"),
        "status": device.get("status"),
        "total_readings": len(readings),
        "period_hours": 24,
    }
    if readings:
        soil_values = [
            r.get("soil_moisture")
            for r in readings
            if r.get("soil_moisture") is not None
        ]
        temp_values = [
            r.get("temperature") for r in readings if r.get("temperature") is not None
        ]
        humidity_values = [
            r.get("humidity") for r in readings if r.get("humidity") is not None
        ]
        stats["soil_moisture"] = {
            "avg": (
                round(sum(soil_values) / len(soil_values), 1) if soil_values else None
            ),
            "min": min(soil_values) if soil_values else None,
            "max": max(soil_values) if soil_values else None,
            "latest": soil_values[0] if soil_values else None,
        }
        stats["temperature"] = {
            "avg": (
                round(sum(temp_values) / len(temp_values), 1) if temp_values else None
            ),
            "min": min(temp_values) if temp_values else None,
            "max": max(temp_values) if temp_values else None,
            "latest": temp_values[0] if temp_values else None,
        }
        stats["humidity"] = {
            "avg": (
                round(sum(humidity_values) / len(humidity_values), 1)
                if humidity_values
                else None
            ),
            "min": min(humidity_values) if humidity_values else None,
            "max": max(humidity_values) if humidity_values else None,
            "latest": humidity_values[0] if humidity_values else None,
        }
        stats["last_reading_at"] = (
            readings[0]["timestamp"].isoformat() + "Z"
            if readings[0].get("timestamp")
            else None
        )
    return jsonify(stats), 200
