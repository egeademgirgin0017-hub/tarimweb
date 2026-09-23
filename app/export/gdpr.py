"""
Veri Dışa Aktarma Servisi
==========================
JSON, CSV, XML formatında veri dışa aktarma.
"""

import json

from bson import ObjectId
from flask import Blueprint
from flask import jsonify
from flask import make_response
from flask import request

from app.core.security import user_auth_required
from app.database import db

export_service_bp = Blueprint("export_service", __name__, url_prefix="/api/export")


@export_service_bp.route("/user-data", methods=["GET"])
@user_auth_required
def export_user_data():
    """Kullanıcı verilerini dışa aktar (GDPR uyumlu)."""
    user_id = request.user_id

    user = db.users.find_one({"_id": ObjectId(user_id)})
    if not user:
        return jsonify({"error": "Kullanıcı bulunamadı"}), 404

    # Kullanıcı verilerini topla
    export_data = {
        "user": {
            "name": user.get("name"),
            "email": user.get("email"),
            "created_at": (
                user.get("created_at").isoformat() if user.get("created_at") else None
            ),
        },
        "farms": [],
        "devices": [],
        "notifications": [],
    }

    # Çiftlikler
    for farm in db.farms.find({"user_id": user_id}):
        export_data["farms"].append(
            {
                "name": farm.get("name"),
                "location": farm.get("location"),
                "created_at": (
                    farm.get("created_at").isoformat()
                    if farm.get("created_at")
                    else None
                ),
            }
        )

    # Cihazlar
    for device in db.devices.find({"user_id": user_id}):
        export_data["devices"].append(
            {
                "device_name": device.get("device_name"),
                "device_type": device.get("device_type"),
                "status": device.get("status"),
            }
        )

    # Bildirimler
    for notification in db.notifications.find({"user_id": user_id}).limit(100):
        export_data["notifications"].append(
            {
                "title": notification.get("title"),
                "message": notification.get("message"),
                "timestamp": (
                    notification.get("timestamp").isoformat()
                    if notification.get("timestamp")
                    else None
                ),
            }
        )

    response = make_response(json.dumps(export_data, indent=2, ensure_ascii=False))
    response.headers["Content-Type"] = "application/json; charset=utf-8"
    response.headers["Content-Disposition"] = (
        f"attachment; filename=user_data_{user_id}.json"
    )

    return response


@export_service_bp.route("/delete-account", methods=["DELETE"])
@user_auth_required
def delete_user_data():
    """Kullanıcı verilerini sil (GDPR uyumlu)."""
    user_id = request.user_id

    # Tüm kullanıcı verilerini sil
    db.farms.delete_many({"user_id": user_id})
    db.fields.delete_many({"user_id": user_id})
    db.devices.delete_many({"user_id": user_id})
    db.crops.delete_many({"user_id": user_id})
    db.notifications.delete_many({"user_id": user_id})
    db.sensor_readings.delete_many({"user_id": user_id})
    db.users.delete_one({"_id": ObjectId(user_id)})

    return jsonify({"message": "Hesap ve tüm veriler silindi"}), 200
