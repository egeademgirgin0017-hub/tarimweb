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
    """JWT üretir: token_type 'access' (API) veya 'refresh' (oturum tazeleme).

    Her token benzersiz bir jti alır; refresh token'lar logout/rotation
    sonrası jti üzerinden iptal edilebilir.
    """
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
    """Refresh token'ı jti ile iptal eder. TTL indeksi süresi geçen
    kayıtları MongoDB'de otomatik temizler."""
    try:
        payload = jwt.decode(token, current_app.config["SECRET_KEY"], algorithms=["HS256"])
    except (jwt.ExpiredSignatureError, jwt.InvalidTokenError):
        return
    jti = payload.get("jti")
    if not jti:
        return
    db.revoked_tokens.create_index("expires_at", expireAfterSeconds=0)
    db.revoked_tokens.update_one(
        {"jti": jti},
        {"$set": {"jti": jti, "expires_at": datetime.fromtimestamp(payload["exp"], tz=UTC).replace(tzinfo=None)}},
        upsert=True,
    )


def _is_revoked(jti):
    if not jti:
        return False
    return db.revoked_tokens.find_one({"jti": jti}) is not None



@auth_bp.route("/login", methods=["POST"])
@limiter.limit("5 per minute")
def login():
    data = request.get_json(silent=True) or {}
    email = data.get("email")
    password = data.get("password")

    if not email or not password:
        return jsonify({"error": "email ve password zorunludur"}), 400

    user = db.users.find_one({"email": email})

    if not user or not check_password_hash(user["password_hash"], password):
        return jsonify({"error": "Geçersiz email veya şifre"}), 401

    db.users.update_one({"_id": user["_id"]}, {"$set": {"last_login": datetime.now(UTC).replace(tzinfo=None)}})

    # Kısa ömürlü access token + uzun ömürlü refresh token
    now = datetime.now(UTC).replace(tzinfo=None)
    access_hours = current_app.config.get("JWT_ACCESS_HOURS", 2)
    refresh_days = current_app.config.get("JWT_REFRESH_DAYS", 30)
    token = _make_token(user, now + timedelta(hours=access_hours), "access")
    refresh_token = _make_token(user, now + timedelta(days=refresh_days), "refresh")

    resp = make_response(jsonify({
        "token": token,
        "refresh_token": refresh_token,
        "name": user.get("name"),
        "email": user.get("email"),
        "city": user.get("city"),
    }))
    # httpOnly JWT cookie: hem header hem cookie tabanlı auth desteklenir
    resp.set_cookie(
        current_app.config.get("JWT_COOKIE_NAME", "token"),
        token,
        httponly=True,
        samesite="Lax",
        secure=current_app.config.get("SESSION_COOKIE_SECURE", False),
        max_age=access_hours * 60 * 60,
    )
    resp.set_cookie(
        "refresh_token",
        refresh_token,
        httponly=True,
        samesite="Lax",
        secure=current_app.config.get("SESSION_COOKIE_SECURE", False),
        max_age=refresh_days * 60 * 60 * 24,
    )
    return resp, 200


@auth_bp.route("/refresh", methods=["POST"])
@limiter.limit("60 per minute")
def refresh():
    """Refresh token ile yeni access (ve refresh) token üretir.

    Gövdede refresh_token bekler; cookie tabanlı istemciler için
    httpOnly refresh_token cookie'si de kabul edilir.
    """
    data = request.get_json(silent=True) or {}
    token = data.get("refresh_token") or request.cookies.get("refresh_token")
    if not token:
        return jsonify({"error": "refresh_token eksik"}), 400

    try:
        payload = jwt.decode(token, current_app.config["SECRET_KEY"], algorithms=["HS256"])
    except jwt.ExpiredSignatureError:
        return jsonify({"error": "Oturum süresi doldu, tekrar giriş yapın"}), 401
    except jwt.InvalidTokenError:
        return jsonify({"error": "Geçersiz token"}), 401

    if payload.get("type") != "refresh":
        return jsonify({"error": "Geçersiz token"}), 401

    # İptal edilmiş (logout edilmiş / rotate edilmiş) refresh token reddedilir
    if _is_revoked(payload.get("jti")):
        return jsonify({"error": "Oturum iptal edilmiş, tekrar giriş yapın"}), 401

    user = db.users.find_one({"_id": ObjectId(payload["user_id"])})
    if not user:
        return jsonify({"error": "Kullanıcı bulunamadı"}), 401

    # Rotation: kullanılan refresh token iptal edilir (tekrar kullanım engellenir)
    _revoke_refresh_token(token)

    now = datetime.now(UTC).replace(tzinfo=None)
    access_hours = current_app.config.get("JWT_ACCESS_HOURS", 2)
    refresh_days = current_app.config.get("JWT_REFRESH_DAYS", 30)
    token = _make_token(user, now + timedelta(hours=access_hours), "access")
    refresh_token = _make_token(user, now + timedelta(days=refresh_days), "refresh")

    resp = make_response(jsonify({
        "token": token,
        "refresh_token": refresh_token,
        "name": user.get("name"),
        "email": user.get("email"),
    }))
    resp.set_cookie(
        current_app.config.get("JWT_COOKIE_NAME", "token"),
        token,
        httponly=True,
        samesite="Lax",
        secure=current_app.config.get("SESSION_COOKIE_SECURE", False),
        max_age=access_hours * 60 * 60,
    )
    resp.set_cookie(
        "refresh_token",
        refresh_token,
        httponly=True,
        samesite="Lax",
        secure=current_app.config.get("SESSION_COOKIE_SECURE", False),
        max_age=refresh_days * 60 * 60 * 24,
    )
    return resp, 200


@auth_bp.route("/logout", methods=["POST"])
def logout():
    """Oturumu sonlandırır: cookie'leri temizler ve refresh token'ı
    sunucu tarafında iptal eder (çalınan token artık kullanılamaz)."""
    data = request.get_json(silent=True) or {}
    token = data.get("refresh_token") or request.cookies.get("refresh_token")
    if token:
        _revoke_refresh_token(token)
    resp = make_response(jsonify({"message": "Çıkış yapıldı"}))
    resp.delete_cookie(current_app.config.get("JWT_COOKIE_NAME", "token"))
    resp.delete_cookie("refresh_token")
    return resp, 200


@auth_bp.route("/forgot", methods=["POST"])
@limiter.limit("5 per minute")
def forgot_password():
    data = request.get_json(silent=True) or {}
    email = _email_from_contact(data.get("email") or data.get("contact"))
    if not email:
        return jsonify({"error": "email zorunludur"}), 400

    user = db.users.find_one({"email": email})
    if not user:
        return jsonify({"error": "Bu e-posta veya telefon ile kayıtlı hesap yok"}), 404

    code = f"{secrets.randbelow(1000000):06d}"
    db.users.update_one(
        {"_id": user["_id"]},
        {"$set": {
            "reset_code_hash": generate_password_hash(code),
            "reset_code_expires": datetime.now(UTC).replace(tzinfo=None) + timedelta(minutes=15),
        }},
    )

    # Kodu e-postayla gönder (telefon ile kayıtlıysa e-posta yok, atla)
    email_sent = False
    if not email.endswith("@phone.local"):
        email_sent = send_email_notification(
            email,
            "Şifre Sıfırlama Kodu",
            f"Şifre sıfırlama kodunuz: <b style=\"font-size:22px;\">{code}</b>"
            f"<br>Kod 15 dakika geçerlidir."
            f"<br><br>Bu isteği siz yapmadıysanız bu e-postayı yok sayın.",
        )

    payload = {"message": "Doğrulama kodu oluşturuldu", "email_sent": email_sent}
    # Kod yalnızca geliştirme/test modunda yanıtta döner; üretimde e-posta yolu
    debug_or_test = current_app.debug or current_app.config.get("TESTING")
    if debug_or_test:
        payload["reset_code"] = code
    elif not email_sent:
        current_app.logger.warning(
            "SMTP yapilandirilmadigi icin sifre sifirlama kodu e-posta ile "
            "gonderilemedi (kullanici: %s)", email,
        )
    return jsonify(payload), 200


@auth_bp.route("/reset", methods=["POST"])
@limiter.limit("8 per minute")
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

# ---------------- E-posta dogrulama ----------------


def _issue_email_verification(user):
    """Kullanici icin dogrulama tokeni uretir, kaydeder ve e-postalar."""
    token = secrets.token_urlsafe(32)
    db.email_tokens.insert_one({
        "user_id": str(user["_id"]),
        "token": token,
        "purpose": "email_verify",
        "created_at": datetime.now(UTC).replace(tzinfo=None),
        "expires_at": datetime.now(UTC).replace(tzinfo=None) + timedelta(hours=24),
    })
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
    """E-postadaki dogrulama linkini isler."""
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
@limiter.limit("3 per hour")
def resend_verification():
    """Dogrulama e-postasini tekrar gonder."""
    data = request.get_json(silent=True) or {}
    email = str(data.get("email") or "").strip().lower()
    user = db.users.find_one({"email": email})
    # Kullanici varligi bilgi sizdirmamak icin her durumda ayni cevap
    if user and not user.get("email_verified"):
        _issue_email_verification(user)
    return jsonify({"message": "Eger hesap dogrulanmadiysa dogrulama e-postasi gonderildi"}), 200
