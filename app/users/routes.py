import re

from flask import Blueprint, request, jsonify, current_app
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
    "alert_high_temp": True,
    "alert_low_light": True,
    "weekly_email": True,
    "monthly_email": False,
    "email_on_alert": True,
    "push_notifications": True,
    "irrigation_alerts": True,
}

# Kullanici bazli uyar esikleri: bildirim servisi bu degerleri kullanir.
DEFAULT_THRESHOLDS = {
    "soil_low": 25,    # toprak nemi bu degerin altina duserse uyari (%)
    "high_temp": 40,   # sicaklik bu degerin ustune cikarsa uyari (°C)
    "low_light": 50,   # isik bu degerin altina duserse uyari (lux x)
}
THRESHOLD_LIMITS = {
    "soil_low": (5, 80),
    "high_temp": (25, 60),
    "low_light": (0, 500),
}


def _normalize_thresholds(stored):
    """Kayitli esikleri varsayilanlarla birlestirip sinirlara ceker."""
    out = dict(DEFAULT_THRESHOLDS)
    stored = stored or {}
    for key in DEFAULT_THRESHOLDS:
        value = stored.get(key)
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            lo, hi = THRESHOLD_LIMITS[key]
            out[key] = min(hi, max(lo, value))
    return out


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
        "email_verified": False,
        "settings": dict(DEFAULT_SETTINGS),
        "created_at": datetime.now(UTC).replace(tzinfo=None),
        "last_login": None,
    }

    result = db.users.insert_one(user_doc)

    # Dogrulama e-postasi gonder (hata kaydi olsa da kayit basarili kalsin)
    try:
        from app.authentication.routes import _issue_email_verification
        _issue_email_verification({
            "_id": result.inserted_id,
            "email": email,
            "name": name,
        })
    except Exception:
        current_app.logger.exception("Kayit dogrulama e-postasi gonderilemedi")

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


@users_bp.route("/preferences", methods=["GET"])
@user_auth_required
def get_preferences():
    """Kullanicinin e-posta ve bildirim tercihlerini dondur."""
    user = db.users.find_one({"_id": ObjectId(request.user_id)}, {"settings": 1})
    if not user:
        return jsonify({"error": "Kullanıcı bulunamadı"}), 404
    settings = dict(DEFAULT_SETTINGS)
    settings.update(user.get("settings") or {})
    return jsonify({"preferences": settings}), 200


@users_bp.route("/preferences", methods=["PUT"])
@user_auth_required
def update_preferences():
    """E-posta ve bildirim tercihlerini guncelle.

    Gonderilen anahtarlar DEFAULT_SETTINGS icinde olanlarla sinirlidir.
    orn: {"weekly_email": true, "email_on_alert": false}
    """
    data = request.get_json(silent=True) or {}
    try:
        oid = ObjectId(request.user_id)
    except (InvalidId, TypeError):
        return jsonify({"error": "Kullanıcı bulunamadı"}), 404

    updates = {key: bool(data[key]) for key in DEFAULT_SETTINGS if key in data}
    if not updates:
        return jsonify({"error": "Gecerli tercih anahtari bulunamadi"}), 400

    # Mevcut ayarlarla birlestir
    current = db.users.find_one({"_id": oid}, {"settings": 1}) or {}
    merged = dict(DEFAULT_SETTINGS)
    merged.update(current.get("settings") or {})
    merged.update(updates)

    db.users.update_one({"_id": oid}, {"$set": {"settings": merged}})
    return jsonify({"preferences": merged, "updated": sorted(updates)}), 200


@users_bp.route("/thresholds", methods=["GET"])
@user_auth_required
def get_thresholds():
    """Kullanicinin uyar esiklerini dondur."""
    user = db.users.find_one({"_id": ObjectId(request.user_id)}, {"thresholds": 1})
    if not user:
        return jsonify({"error": "Kullanıcı bulunamadı"}), 404
    return jsonify({"thresholds": _normalize_thresholds(user.get("thresholds"))}), 200


@users_bp.route("/thresholds", methods=["PUT"])
@user_auth_required
def update_thresholds():
    """Uyar esiklerini guncelle.

    orn: {"soil_low": 30, "high_temp": 38, "low_light": 40}
    Degerler THRESHOLD_LIMITS araligina cekilir, gecersiz anahtarlar reddedilir.
    """
    data = request.get_json(silent=True) or {}
    try:
        oid = ObjectId(request.user_id)
    except (InvalidId, TypeError):
        return jsonify({"error": "Kullanıcı bulunamadı"}), 404

    updates = {}
    for key in DEFAULT_THRESHOLDS:
        if key not in data:
            continue
        value = data[key]
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return jsonify({"error": f"{key} sayısal bir değer olmalı"}), 400
        lo, hi = THRESHOLD_LIMITS[key]
        if not (lo <= value <= hi):
            return jsonify({
                "error": f"{key} {lo}-{hi} aralığında olmalı (alınan: {value})"
            }), 400
        updates[key] = value

    if not updates:
        return jsonify({"error": "Geçerli eşik anahtarı bulunamadı"}), 400

    db.users.update_one({"_id": oid}, {"$set": {"thresholds": updates}})
    user = db.users.find_one({"_id": oid}, {"thresholds": 1}) or {}
    return jsonify({
        "thresholds": _normalize_thresholds(user.get("thresholds")),
        "updated": sorted(updates),
    }), 200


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
