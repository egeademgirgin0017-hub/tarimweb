import secrets
from datetime import UTC
from datetime import datetime
from datetime import timedelta

import jwt
from bson import ObjectId
from flask import Blueprint
from flask import current_app
from flask import g
from flask import jsonify
from flask import make_response
from flask import request
from werkzeug.security import check_password_hash
from werkzeug.security import generate_password_hash

from app import limiter
from app.authentication import two_factor
from app.core.auth import token_required
from app.database import db
from app.services.audit import AuditLogger
from app.services.audit import log_login
from app.services.audit import log_logout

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
    # Startup'ta oluşturulan TTL index ile aynı isim kullanılmalı; isimsiz
    # çağrı MongoDB'de "expires_at_1" adıyla ikinci bir index yaratmaya çalışıp
    # IndexOptionsConflict hatası (ve /refresh'te 503) üretiyordu.
    db.revoked_tokens.create_index(
        "expires_at", expireAfterSeconds=0, name="idx_revoked_tokens_ttl"
    )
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


from app.schemas.validation import login_schema

# Rate limit stratejisi (endpoint'e özel)
AUTH_LIMIT = "5 per minute"
API_LIMIT = "60 per minute"
IOT_LIMIT = "1000 per minute"
SEARCH_LIMIT = "30 per minute"
EXPORT_LIMIT = "10 per minute"


def g_current_user_doc():
    """token_required tarafından atanmış kullanıcı dokümanını döndürür."""
    return g.current_user


@auth_bp.route("/login", methods=["POST"])
@limiter.limit(AUTH_LIMIT)
def login():
    """Kullanıcı girişi."""
    data = request.get_json(silent=True) or {}

    # ── Brute force koruması (account-specific failed attempt tracking) ──
    from datetime import datetime
    from datetime import timedelta

    # Bu dict süper basit bir in-memory fallback — production'da Redis önerilir
    _failed_attempts: dict = getattr(current_app, "_failed_login_attempts", {})
    _lockouts: dict = getattr(current_app, "_locked_accounts", {})

    email = (data.get("email") or "").strip().lower()
    if email:
        now = datetime.utcnow()
        # Kilitli hesap kontrolü
        if email in _lockouts:
            lock_info = _lockouts[email]
            if lock_info["locked_until"] > now:
                remaining = (lock_info["locked_until"] - now).seconds
                AuditLogger.log(
                    action="login_blocked_locked",
                    details={
                        "email": email,
                        "remaining_seconds": remaining,
                        "ip": request.remote_addr,
                    },
                )
                return (
                    jsonify(
                        {
                            "error": "Hesap geçici olarak kilitlenmiştir. Lütfen bekleyin."
                        }
                    ),
                    429,
                )
            else:
                # Kilit süresi doldu — temizle
                del _lockouts[email]
                _failed_attempts.pop(email, None)

        # Failed attempt'ları temizle (30 dakika eski olanlar)
        cutoff = now - timedelta(minutes=30)
        _failed_attempts[email] = [
            t for t in _failed_attempts.get(email, []) if t > cutoff
        ]

    # 2FA kodları şema dışıdır — doğrulamadan AYIKLA
    totp_code = (data.pop("totp_code", "") or "").strip()
    recovery_code = (data.pop("recovery_code", "") or "").strip()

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
        # Failed attempt'ı kaydet
        now = datetime.utcnow()
        _failed_attempts.setdefault(email, []).append(now)
        # Son 15 dakikadaki failed sayısını say
        recent = [
            t
            for t in _failed_attempts.get(email, [])
            if t > now - timedelta(minutes=15)
        ]
        if len(recent) >= 5:
            # Hesap kilitlen (15 dakika)
            _lockouts[email] = {"locked_until": now + timedelta(minutes=15)}
            current_app._failed_login_attempts = _failed_attempts
            current_app._locked_accounts = _lockouts
            AuditLogger.log(
                action="login_account_locked",
                details={
                    "email": email,
                    "failed_attempts": len(recent),
                    "ip": request.remote_addr,
                },
            )
            return (
                jsonify(
                    {
                        "error": "Hesap güvenlik nedeniyle kilitlenmiştir. 15 dakika bekleyin."
                    }
                ),
                429,
            )

        current_app._failed_login_attempts = _failed_attempts
        AuditLogger.log(
            action="user_login_failed",
            details={
                "email": email,
                "ip": request.remote_addr,
                "reason": "invalid_credentials",
            },
        )
        return jsonify({"error": "Geçersiz email veya şifre"}), 401

    # --- İki adımlı doğrulama (2FA) ---
    if user.get("twofa_enabled"):
        if not totp_code and not recovery_code:
            return (
                jsonify(
                    {
                        "error": "İki adımlı doğrulama kodu gerekli",
                        "requires_2fa": True,
                    }
                ),
                401,
            )
        code_ok = two_factor.verify_code(user.get("twofa_secret", ""), totp_code)
        if not code_ok and recovery_code:
            code_ok = two_factor.consume_recovery_code(str(user["_id"]), recovery_code)
        if not code_ok:
            return (
                jsonify(
                    {
                        "error": "Geçersiz 2FA kodu",
                        "requires_2fa": True,
                    }
                ),
                401,
            )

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
    # Audit: başarılı giriş kaydı
    log_login(str(user["_id"]))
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
    """Çıkış yap — access + refresh token'ları iptal et (blacklist'e ekle)."""
    # Refresh token (cookie veya body)
    refresh_token = request.cookies.get("refresh_token") or (
        request.get_json(silent=True) or {}
    ).get("refresh_token")
    # Access token (header veya cookie)
    auth_header = request.headers.get("Authorization", "")
    access_token = None
    if auth_header.startswith("Bearer "):
        access_token = auth_header[7:]
    if not access_token:
        access_token = request.cookies.get(
            current_app.config.get("JWT_COOKIE_NAME", "token")
        )

    user_id = None

    # Access token'ı blacklist'e ekle (jti ile)
    if access_token:
        try:
            payload = jwt.decode(
                access_token,
                current_app.config["SECRET_KEY"],
                algorithms=["HS256"],
                options={"verify_exp": False},
            )
            jti = payload.get("jti")
            if jti:
                expires_at = datetime.fromtimestamp(
                    payload.get("exp", 0), tz=UTC
                ).replace(tzinfo=None)
                db.revoked_tokens.update_one(
                    {"jti": jti},
                    {"$set": {"jti": jti, "expires_at": expires_at}},
                    upsert=True,
                )
            user_id = payload.get("user_id")
        except jwt.InvalidTokenError:
            pass

    # Refresh token'ı revoke et
    if refresh_token:
        _revoke_refresh_token(refresh_token)
        # Refresh token payload'ından da user_id al (opsiyonel)
        try:
            payload = jwt.decode(
                refresh_token,
                current_app.config["SECRET_KEY"],
                algorithms=["HS256"],
                options={"verify_exp": False},
            )
            rid = payload.get("user_id")
            if rid and not user_id:
                user_id = rid
        except jwt.InvalidTokenError:
            pass

    if user_id:
        log_logout(user_id)

    resp = make_response(jsonify({"message": "Çıkış yapıldı"}))
    resp.delete_cookie(current_app.config.get("JWT_COOKIE_NAME", "token"))
    resp.delete_cookie("refresh_token")
    return resp


@auth_bp.route("/me", methods=["GET"])
@limiter.limit("60 per minute")
def me():
    """Giriş yapan kullanıcının bilgilerini döndürür."""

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
    # User enumeration engeli: kayıtlı olup olmadığı belli edilmez.
    if user:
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

        if current_app.config.get("TESTING"):
            resp_payload = {"message": "E-posta kayıtlıysa sıfırlama kodu gönderildi"}
            resp_payload["reset_code"] = str(code)
            return jsonify(resp_payload), 200
    return jsonify({"message": "E-posta kayıtlıysa sıfırlama kodu gönderildi"}), 200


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


# --- İki Adımlı Doğrulama (2FA / TOTP) -------------------------------------


@auth_bp.route("/2fa/status", methods=["GET"])
@token_required
def twofa_status():
    """Kullanıcının 2FA durumunu döndürür."""
    user = g_current_user_doc()
    return jsonify({"twofa_enabled": bool(user.get("twofa_enabled"))}), 200


def _qr_data_uri(uri):
    """otpauth URI'sini QR PNG data-URI'ine çevirir (qrcode paketi varsa)."""
    try:
        import io

        import qrcode

        buf = io.BytesIO()
        img = qrcode.make(uri)
        img.save(buf, format="PNG")
        import base64

        return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()
    except Exception:  # pragma: no cover - qrcode kurulu degilse
        return ""


@auth_bp.route("/2fa/setup", methods=["POST"])
@token_required
def twofa_setup():
    """Yeni TOTP secret üretir (pending) + otpauth URI döndürür."""
    user = g_current_user_doc()
    if user.get("twofa_enabled"):
        return jsonify({"error": "2FA zaten aktif. Önce devre dışı bırakın."}), 400

    secret = two_factor.generate_secret()
    db.users.update_one(
        {"_id": user["_id"]},
        {"$set": {"pending_2fa_secret": secret}},
    )
    uri = two_factor.provisioning_uri(user.get("email", ""), secret)
    return (
        jsonify(
            {
                "secret": secret,
                "otpauth_uri": uri,
                "qr_data_uri": _qr_data_uri(uri),
                "message": "Kodu authenticator uygulamanıza ekleyin ve /2fa/enable ile onaylayın.",
            }
        ),
        200,
    )


@auth_bp.route("/2fa/enable", methods=["POST"])
@token_required
def twofa_enable():
    """Pending secret'i doğrular, 2FA'yı aktifleştirir ve recovery kodları döndürür."""
    user = g_current_user_doc()
    if user.get("twofa_enabled"):
        return jsonify({"error": "2FA zaten aktif."}), 400

    secret = user.get("pending_2fa_secret")
    if not secret:
        return jsonify({"error": "Önce /2fa/setup çağırın."}), 400

    data = request.get_json(silent=True) or {}
    code = str(data.get("code") or "")
    if not two_factor.verify_code(secret, code):
        return jsonify({"error": "Geçersiz doğrulama kodu"}), 401

    plain_codes, hashed_codes = two_factor.generate_recovery_codes()
    db.users.update_one(
        {"_id": user["_id"]},
        {
            "$set": {
                "twofa_secret": secret,
                "twofa_enabled": True,
                "twofa_recovery": hashed_codes,
            },
            # gerekce: B105 - $unset anahtari "secret" ici, deger bilerek bos string
            "$unset": {"pending_2fa_secret": ""},  # nosec B105
        },
    )
    return (
        jsonify(
            {
                "message": "2FA etkinleştirildi. Recovery kodlarını güvenli bir yerde saklayın.",
                "recovery_codes": plain_codes,
            }
        ),
        200,
    )


@auth_bp.route("/2fa/disable", methods=["POST"])
@token_required
def twofa_disable():
    """Mevcut TOTP kodu veya recovery kodu ile 2FA'yı devre dışı bırakır."""
    user = g_current_user_doc()
    if not user.get("twofa_enabled"):
        return jsonify({"error": "2FA zaten kapalı."}), 400

    data = request.get_json(silent=True) or {}
    code = str(data.get("code") or "")
    recovery = str(data.get("recovery_code") or "")

    ok = two_factor.verify_code(user.get("twofa_secret", ""), code)
    if not ok and recovery:
        ok = two_factor.consume_recovery_code(str(user["_id"]), recovery)
    if not ok:
        return jsonify({"error": "Geçersiz kod"}), 401

    twofa_fields = ("twofa_secret", "twofa_enabled", "twofa_recovery")
    db.users.update_one(
        {"_id": user["_id"]}, {"$unset": dict.fromkeys(twofa_fields, "")}
    )
    return jsonify({"message": "2FA devre dışı bırakıldı."}), 200
