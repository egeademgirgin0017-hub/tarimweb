"""
Cihaz Yönetim Sistemi
======================
Cihaz ekleme, listeleme, güncelleme, silme.
"""

from flask import Blueprint, jsonify, request
from app.core.security import user_auth_required
from app.database import db
from datetime import datetime
from bson import ObjectId
from bson.errors import InvalidId

devices_management_bp = Blueprint("devices_management", __name__, url_prefix="/api/devices-management")


@devices_management_bp.route("", methods=["GET"])
@user_auth_required
def list_devices():
    """Kullanıcı cihazlarını listele."""
    try:
        user_id = request.user_id
        farm_id = request.args.get("farm_id")
        
        query = {"user_id": user_id}
        if farm_id:
            query["farm_id"] = farm_id
        
        devices = list(db.devices.find(query).sort("created_at", -1))
        
        for device in devices:
            device["_id"] = str(device["_id"])
            if "created_at" in device:
                device["created_at"] = device["created_at"].isoformat()
            if "last_seen" in device:
                device["last_seen"] = device["last_seen"].isoformat()
        
        return jsonify({"devices": devices, "count": len(devices)}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@devices_management_bp.route("", methods=["POST"])
@user_auth_required
def add_device():
    """Yeni cihaz ekle."""
    try:
        data = request.get_json()
        
        device = {
            "user_id": request.user_id,
            "farm_id": data.get("farm_id"),
            "field_id": data.get("field_id"),
            "device_name": data.get("device_name"),
            "device_type": data.get("device_type", "esp32-s3"),
            "device_id": data.get("device_id"),
            "device_token": data.get("device_token"),
            "status": data.get("status", "offline"),
            "authorized": data.get("authorized", True),
            "location": data.get("location", {}),
            "created_at": datetime.utcnow(),
        }
        
        result = db.devices.insert_one(device)
        device["_id"] = str(result.inserted_id)
        
        return jsonify({"message": "Cihaz eklendi", "device": device}), 201
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@devices_management_bp.route("/<device_id>", methods=["PUT"])
@user_auth_required
def update_device(device_id):
    """Cihaz güncelle."""
    try:
        data = request.get_json()
        oid = ObjectId(device_id)
        
        update_data = {}
        for key in ["device_name", "device_type", "status", "authorized", "location", "farm_id", "field_id"]:
            if key in data:
                update_data[key] = data[key]
        
        update_data["updated_at"] = datetime.utcnow()
        
        result = db.devices.update_one(
            {"_id": oid, "user_id": request.user_id},
            {"$set": update_data}
        )
        
        if result.matched_count == 0:
            return jsonify({"error": "Cihaz bulunamadı"}), 404
        
        return jsonify({"message": "Cihaz güncellendi"}), 200
    except (InvalidId, Exception) as e:
        return jsonify({"error": str(e)}), 500


@devices_management_bp.route("/<device_id>", methods=["DELETE"])
@user_auth_required
def delete_device(device_id):
    """Cihaz sil."""
    try:
        oid = ObjectId(device_id)
        result = db.devices.delete_one({"_id": oid, "user_id": request.user_id})
        
        if result.deleted_count == 0:
            return jsonify({"error": "Cihaz bulunamadı"}), 404
        
        return jsonify({"message": "Cihaz silindi"}), 200
    except (InvalidId, Exception) as e:
        return jsonify({"error": str(e)}), 500


@devices_management_bp.route("/<device_id>", methods=["GET"])
@user_auth_required
def get_device(device_id):
    """Cihaz detaylarını getir."""
    try:
        oid = ObjectId(device_id)
        device = db.devices.find_one({"_id": oid, "user_id": request.user_id})
        
        if not device:
            return jsonify({"error": "Cihaz bulunamadı"}), 404
        
        device["_id"] = str(device["_id"])
        if "created_at" in device:
            device["created_at"] = device["created_at"].isoformat()
        if "last_seen" in device:
            device["last_seen"] = device["last_seen"].isoformat()
        
        return jsonify(device), 200
    except (InvalidId, Exception) as e:
        return jsonify({"error": str(e)}), 500
