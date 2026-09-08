from flask import Blueprint, request, jsonify, current_app, make_response
from werkzeug.security import check_password_hash, generate_password_hash
from datetime import UTC, datetime, timedelta
import jwt
import secrets
from bson import ObjectId
from app.database import db
from app import limiter
from app.services.notifications import send_email_notification

auth_bp = Blueprint("authentication", __name__, url_prefix="/api/authentication")


def _email_from_contact(value):
    contact = (value or "").strip()
    if not contact:
        return ""
    if "@" in contact:
        return contact
    digits = "".join(ch for ch in contact if ch.isdigit())
    return digits + "@phone.local" if digits else ""


def _make_token(user, expires_at, token_type):
    return jwt.encode(
        {
            "user_id": str(user["_id"]),
            "type": token_type,
            "jti": secrets.token_hex(16),
            "exp": expires_at,
        },
        current_app.config["SECRET_KEY"],
        algorithm="HS256",
    )


def _revoke_refresh_token(token):
    try:
        payload = jwt.decode(
            token, current_app.config["SECRET_KEY"], algorithms=["HS256"]
        )
    except (jwt.ExpiredSignatureError, jwt.InvalidTokenError):
        return
    jti = payload.get("jti")
    if not jti:
        return
    db.revoked_tokens.create_index("expires_at", expireAfterSeconds=0)
    db.revoked_tokens.update_one(
        {"jti": jti},
        {
            "$set": {
                "jti": jti,
                "expires_at": datetime.fromtimestamp(payload["exp"], tz=UTC).replace(
                    tzinfo=None
                ),
            }
        },
        upsert=True,
    )


def _is_revoked(jti):
    if not jti:
        return False
    return db.revoked_tokens.find_one({"jti": jti}) is not None


from app.schemas.validation import login_schema, register_schema

# Rate limit stratejisi (endpoint'e özel)
AUTH_LIMIT = "5 per minute"
API_LIMIT = "60 per minute"
IOT_LIMIT = "1000 per minute"
SEARCH_LIMIT = "30 per minute"
EXPORT_LIMIT = "10 per minute"


@auth_bp.route("/login", methods=["POST"])
@limiter.limit(AUTH_LIMIT)
def login():
    """Kullanıcı girişi."""
    data = request.get_json(silent=True) or {}

    # Input validation
    errors = login_schema.validate(data)
    if errors:
        return (
            jsonify(
                {"success": False, "error": "Dogrulama hatasi", "messages": errors}
            ),
            400,
        )

    validated = login_schema.load(data)
    email = validated["email"]
    password = validated["password"]

    user = db.users.find_one({"email": email})

    if not user or not check_password_hash(user["password_hash"], password):
        return jsonify({"error": "Geçersiz email veya şifre"}), 401

    db.users.update_one(
        {"_id": user["_id"]},
        {"$set": {"last_login": datetime.now(UTC).replace(tzinfo=None)}},
    )

    now = datetime.now(UTC).replace(tzinfo=None)
    access_hours = current_app.config.get("JWT_ACCESS_HOURS", 2)
    refresh_days = current_app.config.get("JWT_REFRESH_DAYS", 30)
    token = _make_token(user, now + timedelta(hours=access_hours), "access")
    refresh_token = _make_token(user, now + timedelta(days=refresh_days), "refresh")

    resp = make_response(
        jsonify(
            {
                "token": token,
                "refresh_token": refresh_token,
                "name": user.get("name"),
                "email": user.get("email"),
                "city": user.get("city"),
            }
        )
    )
    resp.set_cookie(
        current_app.config.get("JWT_COOKIE_NAME", "token"),
        token,
        httponly=True,
        secure=current_app.config.get("SESSION_COOKIE_SECURE", False),
        samesite="Lax",
        max_age=int(timedelta(hours=access_hours).total_seconds()),
    )
    # Sessiz oturum yenileme (session.js) için refresh_token cookie'si şart
    resp.set_cookie(
        "refresh_token",
        refresh_token,
        httponly=True,
        secure=current_app.config.get("SESSION_COOKIE_SECURE", False),
        samesite="Lax",
        max_age=int(timedelta(days=refresh_days).total_seconds()),
        path="/api/authentication",
    )
    return resp


@auth_bp.route("/refresh", methods=["POST"])
@limiter.limit("120 per minute")  # 60 -> 120
def refresh():
    data = request.get_json(silent=True) or {}
    token = data.get("refresh_token") or request.cookies.get("refresh_token")
    if not token:
        return jsonify({"error": "refresh_token gerekli"}), 400
    try:
        payload = jwt.decode(
            token, current_app.config["SECRET_KEY"], algorithms=["HS256"]
        )
    except jwt.ExpiredSignatureError:
        return jsonify({"error": "Refresh token süresi dolmuş"}), 401
    except jwt.InvalidTokenError:
        return jsonify({"error": "Geçersiz refresh token"}), 401
    if payload.get("type") != "refresh":
        return jsonify({"error": "Token tipi refresh değil"}), 401
    if _is_revoked(payload.get("jti")):
        return jsonify({"error": "Token iptal edilmiş"}), 401
    user = db.users.find_one({"_id": ObjectId(payload["user_id"])})
    if not user:
        return jsonify({"error": "Kullanıcı bulunamadı"}), 404
    now = datetime.now(UTC).replace(tzinfo=None)
    access_hours = current_app.config.get("JWT_ACCESS_HOURS", 2)
    refresh_days = current_app.config.get("JWT_REFRESH_DAYS", 30)
    new_token = _make_token(user, now + timedelta(hours=access_hours), "access")
    new_refresh = _make_token(user, now + timedelta(days=refresh_days), "refresh")
    _revoke_refresh_token(token)
    resp = make_response(
        jsonify(
            {
                "token": new_token,
                "refresh_token": new_refresh,
            }
        )
    )
    resp.set_cookie(
        current_app.config.get("JWT_COOKIE_NAME", "token"),
        new_token,
        httponly=True,
        secure=current_app.config.get("SESSION_COOKIE_SECURE", False),
        samesite="Lax",
        max_age=int(timedelta(hours=access_hours).total_seconds()),
    )
    # Rotasyon: yeni refresh token'ı da cookie olarak tazele
    resp.set_cookie(
        "refresh_token",
        new_refresh,
        httponly=True,
        secure=current_app.config.get("SESSION_COOKIE_SECURE", False),
        samesite="Lax",
        max_age=int(timedelta(days=refresh_days).total_seconds()),
        path="/api/authentication",
    )
    return resp


@auth_bp.route("/logout", methods=["POST"])
def logout():
    token = request.cookies.get("refresh_token") or (
        request.get_json(silent=True) or {}
    ).get("refresh_token")
    if token:
        _revoke_refresh_token(token)
    resp = make_response(jsonify({"message": "Çıkış yapıldı"}))
    resp.delete_cookie(current_app.config.get("JWT_COOKIE_NAME", "token"))
    resp.delete_cookie("refresh_token")
    return resp


@auth_bp.route("/me", methods=["GET"])
@limiter.limit("60 per minute")
def me():
    """Giriş yapan kullanıcının bilgilerini döndürür."""
    from flask import g
    from app.core.auth import get_current_user

    user = get_current_user()
    if not user:
        return jsonify({"error": "Yetkisiz"}), 401
    return jsonify(
        {
            "id": str(user["_id"]),
            "name": user.get("name"),
            "email": user.get("email"),
            "city": user.get("city"),
            "email_verified": user.get("email_verified", False),
        }
    )


@auth_bp.route("/forgot", methods=["POST"])
@limiter.limit("10 per minute")  # 5 -> 10
def forgot_password():
    data = request.get_json(silent=True) or {}
    email = _email_from_contact(data.get("email") or data.get("contact"))
    if not email:
        return jsonify({"error": "email veya telefon gerekli"}), 400
    user = db.users.find_one({"email": email})
    if not user:
        return jsonify({"error": "Kullanıcı bulunamadı"}), 404
    code = secrets.randbelow(900000) + 100000
    db.users.update_one(
        {"_id": user["_id"]},
        {
            "$set": {
                "reset_code_hash": generate_password_hash(str(code)),
                "reset_code_expires": datetime.now(UTC).replace(tzinfo=None)
                + timedelta(minutes=15),
            }
        },
    )
    try:
        from app.email_templates import send_password_reset as _send

        _send(email, user.get("name", ""), str(code))
    except Exception:
        current_app.logger.exception("Şifre sıfırlama e-postası gönderilemedi")

    resp_payload = {"message": "E-posta kayıtlıysa sıfırlama kodu gönderildi"}
    # Test ortamında kodu doğrudan yanıta ekle (SMTP yok).
    # Üretimde asla döndürülmez.
    if current_app.config.get("TESTING"):
        resp_payload["reset_code"] = str(code)
    return jsonify(resp_payload), 200


@auth_bp.route("/reset", methods=["POST"])
@limiter.limit("15 per minute")  # 8 -> 15
def reset_password():
    data = request.get_json(silent=True) or {}
    email = _email_from_contact(data.get("email") or data.get("contact"))
    code = str(data.get("code") or "").strip()
    password = data.get("password") or ""

    if not email or not code or not password:
        return jsonify({"error": "email, code ve password zorunludur"}), 400
    if len(password) < 8:
        return jsonify({"error": "Parola en az 8 karakter olmalı"}), 400

    user = db.users.find_one({"email": email})
    expires = user.get("reset_code_expires") if user else None
    if (
        not user
        or not user.get("reset_code_hash")
        or not expires
        or expires < datetime.now(UTC).replace(tzinfo=None)
        or not check_password_hash(user["reset_code_hash"], code)
    ):
        return jsonify({"error": "Kod geçersiz veya süresi doldu"}), 400

    db.users.update_one(
        {"_id": user["_id"]},
        {
            "$set": {"password_hash": generate_password_hash(password)},
            "$unset": {"reset_code_hash": "", "reset_code_expires": ""},
        },
    )
    return jsonify({"message": "Şifre güncellendi"}), 200


def _issue_email_verification(user):
    token = secrets.token_urlsafe(32)
    db.email_tokens.insert_one(
        {
            "user_id": str(user["_id"]),
            "token": token,
            "purpose": "email_verify",
            "created_at": datetime.now(UTC).replace(tzinfo=None),
            "expires_at": datetime.now(UTC).replace(tzinfo=None) + timedelta(hours=24),
        }
    )
    base_url = current_app.config.get("PUBLIC_BASE_URL", "http://127.0.0.1:5000")
    verify_url = f"{base_url}/api/authentication/verify-email/{token}"
    try:
        from app.email_templates import send_email_verification as _send

        _send(user["email"], user.get("name", ""), verify_url)
    except Exception:
        current_app.logger.exception("Dogrulama e-postasi gonderilemedi")
    return token


@auth_bp.route("/verify-email/<token>", methods=["GET"])
def verify_email(token):
    if not token:
        return jsonify({"error": "Token gerekli"}), 400
    rec = db.email_tokens.find_one({"token": token, "purpose": "email_verify"})
    if not rec:
        return jsonify({"error": "Gecersiz veya kullanilmis dogrulama linki"}), 400
    expires = rec.get("expires_at")
    if expires and expires < datetime.now(UTC).replace(tzinfo=None):
        return jsonify({"error": "Dogrulama linkinin suresi dolmus"}), 400
    db.users.update_one(
        {"_id": ObjectId(rec["user_id"])},
        {"$set": {"email_verified": True}},
    )
    db.email_tokens.delete_one({"_id": rec["_id"]})
    return jsonify({"message": "E-posta dogrulandi"}), 200


@auth_bp.route("/resend-verification", methods=["POST"])
@limiter.limit("5 per hour")  # 3 -> 5
def resend_verification():
    data = request.get_json(silent=True) or {}
    email = str(data.get("email") or "").strip().lower()
    user = db.users.find_one({"email": email})
    if user and not user.get("email_verified"):
        _issue_email_verification(user)
    return (
        jsonify(
            {"message": "Eger hesap dogrulanmadiysa dogrulama e-postasi gonderildi"}
        ),
        200,
    )
