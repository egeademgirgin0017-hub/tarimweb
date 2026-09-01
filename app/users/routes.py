import re

from flask import Blueprint, request, jsonify
from werkzeug.security import generate_password_hash
from datetime import UTC, datetime
from bson import ObjectId
from bson.errors import InvalidId
from app.database import db
from app.core.security import user_auth_required

users_bp = Blueprint("users", __name__, url_prefix="/api/users")

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MIN_PASSWORD_LENGTH = 8

DEFAULT_SETTINGS = {
    "alert_soil_low": True,
    "alert_device_offline": True,
    "alert_irrigation_done": False,
    "weekly_email": True,
}


def _public_user(user):
    settings = dict(DEFAULT_SETTINGS)
    settings.update(user.get("settings") or {})
    return {
        "user_id": str(user["_id"]),
        "name": user.get("name"),
        "email": user.get("email"),
        "city": user.get("city"),
        "settings": settings,
    }


@users_bp.route("/register", methods=["POST"])
def register():
    data = request.get_json(silent=True) or {}

    name = data.get("name")
    email = data.get("email")
    password = data.get("password")
    city = data.get("city")


    name = str(name).strip()
    email = str(email).strip().lower()

    if not (1 <= len(name) <= 80):
        return jsonify({"error": "name 1-80 karakter olmalı"}), 400
    if not EMAIL_RE.match(email) or len(email) > 254:
        return jsonify({"error": "Geçerli bir email adresi girin"}), 400
    if len(password) < MIN_PASSWORD_LENGTH:
        return jsonify({
            "error": f"Şifre en az {MIN_PASSWORD_LENGTH} karakter olmalı",
        }), 400

    if not name or not email or not password:
        return jsonify({"error": "name, email ve password zorunludur"}), 400

    if db.users.find_one({"email": email}):
        return jsonify({"error": "Bu email ile kayıtlı kullanıcı zaten var"}), 409

    user_doc = {
        "name": name,
        "email": email,
        "city": city,
        "password_hash": generate_password_hash(password),
        "role": "user",
        "settings": dict(DEFAULT_SETTINGS),
        "created_at": datetime.now(UTC).replace(tzinfo=None),
        "last_login": None,
    }

    result = db.users.insert_one(user_doc)

    return jsonify({"message": "Kullanıcı oluşturuldu", "user_id": str(result.inserted_id)}), 201


@users_bp.route("/me", methods=["GET"])
@user_auth_required
def get_me():
    try:
        user = db.users.find_one({"_id": ObjectId(request.user_id)})
    except (InvalidId, TypeError):
        user = None
    if not user:
        return jsonify({"error": "Kullanıcı bulunamadı"}), 404
    return jsonify(_public_user(user)), 200


@users_bp.route("/me", methods=["PATCH"])
@user_auth_required
def update_me():
    data = request.get_json(silent=True) or {}
    try:
        oid = ObjectId(request.user_id)
    except (InvalidId, TypeError):
        return jsonify({"error": "Kullanıcı bulunamadı"}), 404

    updates = {}
    if "name" in data and data["name"]:
        updates["name"] = str(data["name"]).strip()
    if "city" in data:
        updates["city"] = (str(data["city"]).strip() or None)
    if "settings" in data and isinstance(data["settings"], dict):
        merged = dict(DEFAULT_SETTINGS)
        current = db.users.find_one({"_id": oid}, {"settings": 1}) or {}
        merged.update(current.get("settings") or {})
        for key in DEFAULT_SETTINGS:
            if key in data["settings"]:
                merged[key] = bool(data["settings"][key])
        updates["settings"] = merged

    if updates:
        db.users.update_one({"_id": oid}, {"$set": updates})

    user = db.users.find_one({"_id": oid})
    if not user:
        return jsonify({"error": "Kullanıcı bulunamadı"}), 404
    return jsonify(_public_user(user)), 200

@users_bp.route("/search", methods=["GET"])
@user_auth_required
def search_users():
    """Kullanici arama (admin yetkisi gerekli)."""
    # Admin yetkisi kontrolu
    current_user = db.users.find_one({"_id": ObjectId(request.user_id)})
    if not current_user or current_user.get("role") != "admin":
        return jsonify({"error": "Yetkisiz erisim"}), 403

    query = request.args.get("q", "").strip()
    if not query:
        return jsonify({"count": 0, "users": []}), 200

    # Email veya isme gore ara
    users = list(db.users.find({
        "$or": [
            {"email": {"$regex": query, "$options": "i"}},
            {"name": {"$regex": query, "$options": "i"}}
        ]
    }).limit(50))

    results = []
    for u in users:
        results.append({
            "user_id": str(u["_id"]),
            "name": u.get("name"),
            "email": u.get("email"),
            "city": u.get("city"),
            "role": u.get("role", "user"),
            "created_at": u.get("created_at").isoformat() + "Z" if isinstance(u.get("created_at"), datetime) else None,
        })

    return jsonify({"count": len(results), "users": results}), 200
