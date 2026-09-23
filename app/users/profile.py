"""
Kullanıcı Yönetim Sistemi
==========================
Kullanıcı profili ve ayarlar.
"""

from datetime import UTC
from datetime import datetime

from bson import ObjectId
from flask import Blueprint
from flask import jsonify
from flask import request

from app.core.security import user_auth_required
from app.database import db

users_service_bp = Blueprint("users_service", __name__, url_prefix="/api/users")


@users_service_bp.route("/profile", methods=["GET"])
@user_auth_required
def get_profile():
    """Kullanıcı profilini getir."""
    user = db.users.find_one({"_id": ObjectId(request.user_id)})

    if not user:
        return jsonify({"error": "Kullanıcı bulunamadı"}), 404

    profile = {
        "user_id": str(user["_id"]),
        "name": user.get("name"),
        "email": user.get("email"),
        "role": user.get("role", "user"),
        "created_at": (
            user.get("created_at").isoformat() if user.get("created_at") else None
        ),
        "last_login": (
            user.get("last_login").isoformat() if user.get("last_login") else None
        ),
    }

    return jsonify(profile), 200


@users_service_bp.route("/profile", methods=["PUT"])
@user_auth_required
def update_profile():
    """Kullanıcı profilini güncelle."""
    data = request.get_json()

    update_data = {}
    for key in ["name", "email"]:
        if key in data:
            update_data[key] = data[key]

    update_data["updated_at"] = datetime.now(UTC).replace(tzinfo=None)

    db.users.update_one({"_id": ObjectId(request.user_id)}, {"$set": update_data})

    return jsonify({"message": "Profil güncellendi"}), 200


@users_service_bp.route("/preferences", methods=["GET"])
@user_auth_required
def get_preferences():
    """Kullanıcı tercihlerini getir."""
    user = db.users.find_one({"_id": ObjectId(request.user_id)})

    preferences = user.get(
        "preferences",
        {
            "theme": "light",
            "language": "tr",
            "notifications_enabled": True,
        },
    )

    return jsonify(preferences), 200


@users_service_bp.route("/preferences", methods=["PUT"])
@user_auth_required
def update_preferences():
    """Kullanıcı tercihlerini güncelle."""
    data = request.get_json()

    db.users.update_one(
        {"_id": ObjectId(request.user_id)},
        {
            "$set": {
                "preferences": data,
                "updated_at": datetime.now(UTC).replace(tzinfo=None),
            }
        },
    )

    return jsonify({"message": "Tercihler güncellendi"}), 200


@users_service_bp.route("/stats", methods=["GET"])
@user_auth_required
def get_user_stats():
    """Kullanıcı istatistikleri."""
    user_id = request.user_id

    stats = {
        "farms_count": db.farms.count_documents({"user_id": user_id}),
        "fields_count": db.fields.count_documents({"user_id": user_id}),
        "devices_count": db.devices.count_documents({"user_id": user_id}),
        "crops_count": db.crops.count_documents({"user_id": user_id}),
    }

    return jsonify(stats), 200
