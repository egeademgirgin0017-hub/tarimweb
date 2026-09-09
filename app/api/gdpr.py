"""
GDPR Compliance - Veri indirme, hesap silme, gizlilik hakları.
"""

import json
from datetime import UTC, datetime

from bson import ObjectId
from flask import Blueprint, jsonify, request

from app import limiter
from app.core.auth import token_required
from app.database import db
from app.schemas.response import success_response, error_response

gdpr_bp = Blueprint("gdpr", __name__, url_prefix="/api/gdpr")


@gdpr_bp.route("/export", methods=["GET"])
@token_required
@limiter.limit("3 per day")
def export_user_data():
    """Kullanıcı tüm verilerini dışa aktar (GDPR - Veri taşınabilirliği)."""
    from flask import g
    user = g.current_user
    user_id = ObjectId(user["_id"])
    
    # Tüm kullanıcı verilerini topla
    export_data = {
        "export_info": {
            "exported_at": datetime.now(UTC).isoformat(),
            "format_version": "1.0",
        },
        "user_profile": {
            "name": user.get("name"),
            "email": user.get("email"),
            "role": user.get("role"),
            "created_at": str(user.get("created_at", "")),
            "preferences": user.get("preferences", {}),
        },
        "farms": [],
        "devices": [],
        "sensor_readings": [],
        "notifications": [],
        "irrigation_logs": [],
    }
    
    # Çiftlikler
    for farm in db.farms.find({"user_id": user_id}):
        farm["_id"] = str(farm["_id"])
        export_data["farms"].append(farm)
    
    # Cihazlar
    for device in db.devices.find({"user_id": user_id}):
        device["_id"] = str(device["_id"])
        export_data["devices"].append(device)
    
    # Sensör verileri (son 1000)
    for reading in db.sensor_readings.find({"metadata.user_id": str(user_id)}).limit(1000):
        reading["_id"] = str(reading["_id"])
        export_data["sensor_readings"].append(reading)
    
    # Bildirimler
    for notif in db.notifications.find({"user_id": user_id}).limit(500):
        notif["_id"] = str(notif["_id"])
        export_data["notifications"].append(notif)
    
    return jsonify(export_data)


@gdpr_bp.route("/delete-account", methods=["DELETE"])
@token_required
@limiter.limit("1 per day")
def delete_account():
    """Hesabı ve tüm verileri kalıcı olarak sil (GDPR - Unutma hakkı)."""
    from flask import g
    user = g.current_user
    user_id = ObjectId(user["_id"])
    
    # Doğrulama için şifre/tekrar auth iste
    data = request.get_json(silent=True) or {}
    confirmation = data.get("confirmation", "")
    
    if confirmation != "DELETE_MY_ACCOUNT":
        return error_response(
            "Onay gerekiyor. {'confirmation': 'DELETE_MY_ACCOUNT'} gönderin.",
            400,
        )
    
    # Tüm verileri sil
    collections_to_clean = [
        ("farms", {"user_id": user_id}),
        ("devices", {"user_id": user_id}),
        ("fields", {"user_id": user_id}),
        ("crops", {"user_id": user_id}),
        ("irrigation", {"user_id": user_id}),
        ("notifications", {"user_id": user_id}),
        ("sensor_readings", {"metadata.user_id": str(user_id)}),
        ("audit_logs", {"user_id": user_id}),
    ]
    
    deleted_counts = {}
    for collection_name, query in collections_to_clean:
        result = db[collection_name].delete_many(query)
        deleted_counts[collection_name] = result.deleted_count
    
    # Kullanıcıyı sil
    db.users.delete_one({"_id": user_id})
    
    return success_response(
        message="Hesabınız ve tüm verileriniz kalıcı olarak silindi.",
        data={"deleted_records": deleted_counts},
    )


@gdpr_bp.route("/privacy-policy", methods=["GET"])
@limiter.exempt
def privacy_policy():
    """Gizlilik politikası."""
    return success_response(
        data={
            "version": "1.0",
            "last_updated": "2026-09-09",
            "data_collected": [
                "Ad, e-posta (kimlik doğrulama)",
                "Çiftlik ve tarla verileri",
                "Sensör okumaları (IoT cihazlardan)",
                "Kullanım logları (güvenlik için)",
            ],
            "data_usage": [
                "Hizmet sunumu",
                "Tarım analizi ve tahmin",
                "Bildirim gönderme",
            ],
            "your_rights": [
                "Veri indirme (/api/gdpr/export)",
                "Hesap silme (/api/gdpr/delete-account)",
                "Veri düzeltme (PUT /api/users/me)",
            ],
        }
    )
