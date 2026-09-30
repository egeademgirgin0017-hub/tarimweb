"""
TOPRAK - Users Routes (Optimized)
Kullanıcı yönetimi endpoint'leri.
"""

import logging
from datetime import UTC
from datetime import datetime

from bson import ObjectId
from bson.errors import InvalidId
from flask import Blueprint
from flask import g
from flask import jsonify
from flask import request
from werkzeug.security import generate_password_hash

from app import limiter
from app.core.auth import token_required
from app.database import db
from app.email_templates import send_email_in_background as _send_email_in_background
from app.schemas.validation import register_schema
from app.services.notifications import THRESHOLD_LIMITS
from app.services.notifications import _user_thresholds

logger = logging.getLogger(__name__)

users_bp = Blueprint("users", __name__, url_prefix="/api/users")

# Yeni kullanıcılar için varsayılan bildirim/tercih ayarları.
# Frontend (ayarlar.html) ve mobil uygulama bu anahtarları kullanır.
DEFAULT_USER_SETTINGS = {
    "alert_soil_low": True,
    "alert_soil_high": True,
    "alert_high_temp": True,
    "alert_low_temp": True,
    "alert_humidity": True,
    "alert_device_offline": True,
    "alert_irrigation_done": True,
    "weekly_email": True,
    "monthly_email": False,
    "email_on_alert": True,
    "push_notifications": True,
    "irrigation_alerts": True,
}

# /api/users/preferences üzerinden yönetilebilen anahtarlar.
PREFERENCES_KEYS = {
    "weekly_email",
    "monthly_email",
    "email_on_alert",
    "push_notifications",
    "irrigation_alerts",
}

# /api/users/thresholds üzerinden yönetilebilen uyarı eşikleri.
# Tek kaynak ilkesi: anahtarlar bildirim servisindeki sınırlarla (THRESHOLD_LIMITS)
# birebir hizalıdır; sınırlar orada değişirse burası otomatik uyar.
THRESHOLD_KEYS = tuple(THRESHOLD_LIMITS)


# Arka plan e-posta gonderiminin tek kaynagi app.email_templates.
# send_email_in_background yukarida import edildi; gonderim kuyrugu ve
# thread yasam dongusu orada yonetilir (bu dosyada kopya tutulmaz).


def _merged_settings(user) -> dict:
    """Varsayılan ayarlar + kullanıcı üzerindeki mevcut ayarları birleştirir."""
    merged = DEFAULT_USER_SETTINGS.copy()
    if isinstance(user.get("settings"), dict):
        merged.update(user["settings"])
    return merged


@users_bp.route("/preferences", methods=["GET", "PUT"])
@token_required
@limiter.limit("60 per minute")
def preferences():
    """E-posta/push bildirim tercihlerini getirir ya da günceller."""
    user = g.current_user

    if request.method == "GET":
        merged = _merged_settings(user)
        prefs = {k: merged.get(k) for k in PREFERENCES_KEYS}
        return jsonify({"preferences": prefs})

    # PUT
    data = request.get_json(silent=True) or {}
    valid = {k: v for k, v in data.items() if k in PREFERENCES_KEYS}
    if not valid:
        return jsonify({"error": "Geçersiz tercih anahtarları"}), 400

    updated_settings = _merged_settings(user)
    updated_settings.update(valid)

    db.users.update_one(
        {"_id": ObjectId(user["_id"])},
        {
            "$set": {
                "settings": updated_settings,
                "updated_at": datetime.now(UTC).replace(tzinfo=None),
            }
        },
    )

    merged = _merged_settings(db.users.find_one({"_id": ObjectId(user["_id"])}))
    prefs = {k: merged.get(k) for k in PREFERENCES_KEYS}
    return jsonify({"preferences": prefs, "updated": list(valid.keys())})


@users_bp.route("/thresholds", methods=["GET", "PUT"])
@token_required
@limiter.limit("60 per minute")
def thresholds():
    """Uyarı eşiklerini getirir/günceller (/api/users/thresholds).

    Frontend (ayarlar.html) ve mobil uygulama bu yolu kullanır. Değerler
    bildirim servisiyle aynı sınırlardan (THRESHOLD_LIMITS) doğrulanır;
    kısmi güncelleme desteklenir, yalnız bilinen anahtarlar kabul edilir.
    """
    user = g.current_user

    if request.method == "GET":
        return jsonify({"thresholds": _user_thresholds(user["_id"])})

    # PUT
    data = request.get_json(silent=True) or {}
    if not isinstance(data, dict):
        return jsonify({"error": "Geçersiz istek gövdesi"}), 400

    incoming = {}
    invalid = []
    for key in THRESHOLD_KEYS:
        if key not in data:
            continue
        value = data[key]
        lo, hi = THRESHOLD_LIMITS[key]
        if (
            isinstance(value, (int, float))
            and not isinstance(value, bool)
            and lo <= value <= hi
        ):
            incoming[key] = value
        else:
            invalid.append(key)

    if invalid:
        return (
            jsonify({"error": f"Geçersiz eşik değeri: {', '.join(sorted(invalid))}"}),
            400,
        )
    if not incoming:
        return jsonify({"error": "Geçersiz eşik anahtarları"}), 400

    stored = db.users.find_one({"_id": ObjectId(user["_id"])}, {"thresholds": 1}) or {}
    merged = {
        k: v for k, v in (stored.get("thresholds") or {}).items() if k in THRESHOLD_KEYS
    }
    merged.update(incoming)

    db.users.update_one(
        {"_id": ObjectId(user["_id"])},
        {
            "$set": {
                "thresholds": merged,
                "updated_at": datetime.now(UTC).replace(tzinfo=None),
            }
        },
    )

    return jsonify(
        {
            "thresholds": _user_thresholds(user["_id"]),
            "updated": sorted(incoming.keys()),
        }
    )


@users_bp.route("/<user_id>", methods=["GET", "PATCH"])
@token_required
@limiter.limit("60 per minute")
def get_or_update_user(user_id):
    """Belirli bir kullanıcının kaydını getirir/günceller (yalnızca kendi kaydı)."""
    try:
        oid = ObjectId(user_id)
    except (InvalidId, TypeError):
        return jsonify({"error": "Geçersiz kullanıcı kimliği"}), 400

    # RBAC: kullanıcı yalnızca kendi kaydına erişebilir
    if str(g.current_user["_id"]) != str(oid):
        return jsonify({"error": "Bu kaynağa erişim yetkiniz yok"}), 403

    if request.method == "GET":
        user = db.users.find_one({"_id": oid})
        if not user:
            return jsonify({"error": "Kullanıcı bulunamadı"}), 404
        return jsonify(
            {
                "id": str(user["_id"]),
                "name": user.get("name"),
                "email": user.get("email"),
                "phone": user.get("phone"),
                "city": user.get("city"),
                "created_at": user.get("created_at"),
            }
        )

    # PATCH: profil alanlarını güncelle (allowed_fields ile aynı set)
    data = request.get_json(silent=True) or {}
    update_fields = {}
    for field in ("name", "phone", "city", "timezone"):
        if field in data:
            update_fields[field] = data[field]

    if not update_fields:
        return jsonify({"error": "Güncellenecek veri gerekli"}), 400

    update_fields["updated_at"] = datetime.now(UTC).replace(tzinfo=None)
    db.users.update_one({"_id": oid}, {"$set": update_fields})
    return jsonify({"message": "Profil güncellendi"})


@users_bp.route("/me", methods=["GET", "PATCH"])
@token_required
@limiter.limit("60 per minute")
def me():
    """Giriş yapan kullanıcının bilgilerini getirir / günceller (/api/users/me)."""
    user = g.current_user

    if request.method == "GET":
        return jsonify(
            {
                "id": str(user["_id"]),
                "name": user.get("name"),
                "email": user.get("email"),
                "phone": user.get("phone"),
                "city": user.get("city"),
                "email_verified": user.get("email_verified", False),
                "created_at": user.get("created_at"),
                "last_login": user.get("last_login"),
                "settings": user.get("settings", {}),
            }
        )

    # PATCH: kullanıcı bilgilerini güncelle
    data = request.get_json(silent=True) or {}
    if not data:
        return jsonify({"error": "Güncellenecek veri gerekli"}), 400

    allowed_fields = ["name", "phone", "city"]
    update_fields = {}
    for field in allowed_fields:
        if field in data:
            update_fields[field] = data[field]

    if isinstance(data.get("settings"), dict):
        current_settings = user.get("settings", {}) or {}
        current_settings.update(data["settings"])
        update_fields["settings"] = current_settings

    if not update_fields:
        return jsonify({"error": "Geçersiz alanlar"}), 400

    update_fields["updated_at"] = datetime.now(UTC).replace(tzinfo=None)

    db.users.update_one(
        {"_id": ObjectId(user["_id"])},
        {"$set": update_fields},
    )

    updated = db.users.find_one({"_id": ObjectId(user["_id"])})
    return jsonify(
        {
            "id": str(updated["_id"]),
            "name": updated.get("name"),
            "email": updated.get("email"),
            "phone": updated.get("phone"),
            "city": updated.get("city"),
            "email_verified": updated.get("email_verified", False),
            "created_at": updated.get("created_at"),
            "last_login": updated.get("last_login"),
            "settings": updated.get("settings", {}),
        }
    )


@users_bp.route("/profile", methods=["GET"])
@token_required
@limiter.limit("60 per minute")
def get_profile():
    """Kullanıcı profilini getir."""
    user = g.current_user

    return jsonify(
        {
            "id": str(user["_id"]),
            "name": user.get("name"),
            "email": user.get("email"),
            "phone": user.get("phone"),
            "city": user.get("city"),
            "email_verified": user.get("email_verified", False),
            "created_at": user.get("created_at"),
            "last_login": user.get("last_login"),
        }
    )


@users_bp.route("/profile", methods=["PUT"])
@token_required
@limiter.limit("10 per minute")
def update_profile():
    """Kullanıcı profilini güncelle."""
    user = g.current_user
    data = request.get_json()

    if not data:
        return jsonify({"error": "Güncellenecek veri gerekli"}), 400

    update_fields = {}
    allowed_fields = ["name", "phone", "city"]

    for field in allowed_fields:
        if field in data:
            update_fields[field] = data[field]

    if not update_fields:
        return jsonify({"error": "Geçersiz alanlar"}), 400

    update_fields["updated_at"] = datetime.now(UTC).replace(tzinfo=None)

    db.users.update_one({"_id": ObjectId(user["_id"])}, {"$set": update_fields})

    return jsonify({"message": "Profil güncellendi"})


@users_bp.route("/change-password", methods=["PUT"])
@token_required
@limiter.limit("5 per minute")
def change_password():
    """Şifre değiştir."""
    user = g.current_user
    data = request.get_json()

    if not data or not data.get("current_password") or not data.get("new_password"):
        return jsonify({"error": "current_password ve new_password gerekli"}), 400

    if len(data["new_password"]) < 8:
        return jsonify({"error": "Yeni şifre en az 8 karakter olmalı"}), 400

    from werkzeug.security import check_password_hash

    if not check_password_hash(user["password_hash"], data["current_password"]):
        return jsonify({"error": "Mevcut şifre yanlış"}), 401

    db.users.update_one(
        {"_id": ObjectId(user["_id"])},
        {
            "$set": {
                "password_hash": generate_password_hash(data["new_password"]),
                "updated_at": datetime.now(UTC).replace(tzinfo=None),
            }
        },
    )

    return jsonify({"message": "Şifre güncellendi"})


@users_bp.route("/register", methods=["POST"])
@limiter.limit("3 per minute")
def register():
    """Yeni kullanıcı kaydı."""
    data = request.get_json(silent=True) or {}

    # Input validation
    errors = register_schema.validate(data)
    if errors:
        return (
            jsonify(
                {"success": False, "error": "Dogrulama hatasi", "messages": errors}
            ),
            400,
        )

    validated = register_schema.load(data)
    email = validated["email"].lower().strip()
    password = validated["password"]
    name = validated["name"].strip()
    phone = validated.get("phone", "")
    city = validated.get("city", "")

    existing = db.users.find_one({"email": email})
    if existing:
        return jsonify({"error": "Bu e-posta zaten kayıtlı"}), 409

    user = {
        "name": name,
        "email": email,
        "password_hash": generate_password_hash(password),
        "phone": phone,
        "city": city,
        "email_verified": False,
        "settings": DEFAULT_USER_SETTINGS.copy(),
        "created_at": datetime.now(UTC).replace(tzinfo=None),
        "updated_at": datetime.now(UTC).replace(tzinfo=None),
    }

    result = db.users.insert_one(user)
    user["_id"] = str(result.inserted_id)

    # Dogrulama + hos geldin e-postalari senkron SMTP bekleyebilir (hata durumunda
    # SMTP_TIMEOUT'a kadar); kayit akisini yavastirmamalari icin arka plana alinir.
    # Import hatalari istek icinde yakalanir ki yanlis modul kurgusu hemen gorulsun.
    from flask import current_app as _current_app

    app_obj = _current_app._get_current_object()

    try:
        from app.authentication.routes import _issue_email_verification
    except ImportError as exc:
        logger.warning("Dogrulama e-postasi modulu yuklenemedi: %s", exc)
    else:
        _send_email_in_background(
            _issue_email_verification, user, label="dogrulama", app=app_obj
        )

    try:
        from app.email_templates import send_welcome_email
    except ImportError as exc:
        logger.warning("Hos geldin e-postasi modulu yuklenemedi: %s", exc)
    else:
        _send_email_in_background(
            send_welcome_email,
            user["email"],
            user["name"],
            label="hos-geldin",
            app=app_obj,
        )

    return jsonify({"message": "Kayıt başarılı", "user_id": user["_id"]}), 201
