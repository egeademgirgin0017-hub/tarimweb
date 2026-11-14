import secrets
from datetime import UTC
from datetime import datetime
from functools import wraps

import jwt
from bson import ObjectId
from bson.errors import InvalidId
from flask import current_app
from flask import g
from flask import jsonify
from flask import request
from pymongo.errors import PyMongoError

from app.database import db


def create_token(payload, token_type="access"):  # nosec B107
    # gerekce: B107 - token_type sabit bir etiket, kimlik bilgisi degil
    """JWT token oluştur."""
    from datetime import UTC
    from datetime import datetime
    from datetime import timedelta

    import jwt

    now = datetime.now(UTC).replace(tzinfo=None)
    # P1-1: her token'da jti vardır — jti olmadan token revoke edilemez.
    payload["jti"] = payload.get("jti") or secrets.token_hex(16)
    # Süreler config'den gelir (JWT_ACCESS_HOURS / JWT_REFRESH_DAYS).
    if token_type == "access":  # nosec B105
        # gerekce: B105 - token tipi etiketi, sifre degil
        payload["exp"] = now + timedelta(
            hours=current_app.config.get("JWT_ACCESS_HOURS", 2)
        )
        payload["type"] = "access"
    else:
        payload["exp"] = now + timedelta(
            days=current_app.config.get("JWT_REFRESH_DAYS", 30)
        )
        payload["type"] = "refresh"

    payload["iat"] = now
    return jwt.encode(payload, current_app.config["SECRET_KEY"], algorithm="HS256")


def decode_token(token, options=None):
    """JWT token'ı çözer ve payload döndürür, geçersizse None."""
    try:
        return jwt.decode(
            token,
            current_app.config["SECRET_KEY"],
            algorithms=["HS256"],
            options=options or {},
        )
    except (jwt.ExpiredSignatureError, jwt.InvalidTokenError):
        return None


def decode_token_strict(token, options=None):
    """JWT token'ı çözer; hatalarda jwt exception'ları yayar.

    Yalnızca çağıranın hata türünü ayırt edip farklı HTTP mesajı
    döndürmesi gerektiği yerlerde kullanılır (ör. /refresh ucu).
    """
    return jwt.decode(
        token,
        current_app.config["SECRET_KEY"],
        algorithms=["HS256"],
        options=options or {},
    )


def encode_auth_token(user, expires_at, token_type):
    """Kullanıcı dokümanından JWT üretir — uygulamadaki TEK mint noktası (P1-1).

    jti her token'da vardır (yoksa revoke edilemez). Bitiş zamanı çağıran
    verir; süre kontratı JWT_ACCESS_HOURS / JWT_REFRESH_DAYS sahibindedir.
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


def is_token_revoked(jti):
    """jti revoked_tokens koleksiyonunda mı? (jti yoksa False.)"""
    if not jti:
        return False
    return db.revoked_tokens.find_one({"jti": jti}) is not None


def revoke_token(token):
    """Token'ı (süresi dolmuş olsa bile) revoke listesine ekle.

    Returns:
        dict | None: payload; çözümlenemeyen token'da None.
    """
    try:
        payload = jwt.decode(
            token,
            current_app.config["SECRET_KEY"],
            algorithms=["HS256"],
            options={"verify_exp": False},
        )
    except jwt.InvalidTokenError:
        return None
    jti = payload.get("jti")
    if not jti:
        return payload
    doc = {"jti": jti}
    if payload.get("exp"):
        doc["expires_at"] = datetime.fromtimestamp(payload["exp"], tz=UTC).replace(
            tzinfo=None
        )
    # Startup'ta oluşturulan TTL index ile aynı isim kullanılmalı; isimsiz
    # çağrı MongoDB'de "expires_at_1" adıyla ikinci bir index yaratmaya çalışıp
    # IndexOptionsConflict hatası (ve /refresh'te 503) üretiyordu.
    db.revoked_tokens.create_index(
        "expires_at", expireAfterSeconds=0, name="idx_revoked_tokens_ttl"
    )
    db.revoked_tokens.update_one({"jti": jti}, {"$set": doc}, upsert=True)
    return payload


def verify_token(token):
    """Access token'ı doğrula; payload veya None döndür.

    Uygulamadaki TEK doğrulama kaynağı (app.core.auth import eder).
    """
    payload = decode_token(token)
    if not payload or payload.get("type") != "access":
        return None
    if is_token_revoked(payload.get("jti")):
        return None
    return payload


def hash_device_token(token: str) -> str:
    """Device token'ın SHA256 özetini döndürür (DB'de yalnızca hash saklanır)."""
    import hashlib

    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def verify_device_token():
    """Header'dan device-token'ı okuyup kayıtlı cihazı döndürür, yoksa None.

    Güvenlik: DB'de token plaintext değil SHA256 hash olarak saklanır
    (device_token_hash). Geriye dönük uyumluluk için plaintext token'lı
    eski cihaz kayıtları ilk doğrulamada otomatik olarak hash'e taşınır.
    """
    token = request.headers.get("device-token")
    if not token:
        return None
    token_hash = hash_device_token(token)
    device = db.devices.find_one({"device_token_hash": token_hash})
    if device:
        return device
    # Legacy: plaintext device_token alanlı eski kayıt — hash'e geçir ve temizle
    legacy = db.devices.find_one({"device_token": token})
    if legacy:
        db.devices.update_one(
            {"_id": legacy["_id"]},
            {
                "$set": {"device_token_hash": token_hash},
                "$unset": {"device_token": ""},  # nosec B105
                # gerekce: B105 - MongoDB $unset sozdizimi, bos string kasitli
            },
        )
        legacy.pop("device_token", None)
        legacy["device_token_hash"] = token_hash
        return legacy
    return None


def _claimed_device_id():
    """İstekteki cihaz sahipliği iddiasını döndürür (body veya URL parametresi)."""
    data = request.get_json(silent=True) or {}
    claimed = data.get("device_id")
    if not claimed:
        claimed = request.view_args.get("device_id") if request.view_args else None
    return claimed


def device_auth_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        token = request.headers.get("device-token")
        if not token:
            return jsonify({"error": "Geçersiz veya eksik device-token"}), 401

        device = verify_device_token()
        claimed = _claimed_device_id()

        if device:
            # Token tanınıyor: başka bir cihazın adına işlem yapılmasın
            if claimed and device.get("device_id") != str(claimed):
                return jsonify({"error": "device_id, token sahibiyle eşleşmiyor"}), 403
            request.device = device
            # comms_api endpoint'leri doğrudan device_id/farm_id okur
            request.device_id = device.get("device_id")
            request.farm_id = device.get("farm_id")
            return f(*args, **kwargs)

        # Token hiçbir cihaza ait değil: iddia edilen cihaz mevcutsa bu
        # "yanlış anahtar" demektir (403); hiçbiri yoksa kimlik yok (401).
        if claimed and db.devices.find_one({"device_id": str(claimed)}):
            return jsonify({"error": "device-token bu cihaza ait değil"}), 403
        return jsonify({"error": "Geçersiz veya eksik device-token"}), 401

    return decorated


def user_auth_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        auth_header = request.headers.get("Authorization", "")

        if not auth_header.startswith("Bearer "):
            token = request.cookies.get(
                current_app.config.get("JWT_COOKIE_NAME", "token")
            )
            if not token:
                return jsonify({"error": "Yetkilendirme token'ı eksik"}), 401
        else:
            token = auth_header.split(" ", 1)[1]

        try:
            payload = decode_token_strict(token)
        except jwt.ExpiredSignatureError:
            return jsonify({"error": "Token süresi doldu"}), 401
        except jwt.InvalidTokenError:
            return jsonify({"error": "Geçersiz token"}), 401

        # Refresh token'lar yalnızca /api/authentication/refresh ucunda
        # geçerlidir; API erişimi için asla kabul edilmez
        if payload.get("type") == "refresh":
            return jsonify({"error": "Geçersiz token"}), 401

        # Logout ile iptal edilmiş token'ları reddet (token_required ile aynı kural)
        if is_token_revoked(payload.get("jti")):
            return jsonify({"error": "Token iptal edilmiş"}), 401

        user_id = payload.get("user_id")
        if not user_id:
            return jsonify({"error": "Geçersiz token"}), 401

        try:
            user = db.users.find_one({"_id": ObjectId(user_id)})
        except (InvalidId, TypeError, PyMongoError):
            return jsonify({"error": "Geçersiz token"}), 401
        if not user:
            return jsonify({"error": "Kullanıcı bulunamadı"}), 404

        request.user_id = str(user["_id"])
        request.user = user
        g.current_user = user
        return f(*args, **kwargs)

    return decorated


def role_required(*roles):
    """Belirli rollere sahip kullanıcıların erişimini kısıtlar.

    Kullanım: @role_required("admin") veya @role_required("admin", "viewer")
    """

    def decorator(f):
        @wraps(f)
        def decorated(*args, **kwargs):
            try:
                user = db.users.find_one({"_id": ObjectId(request.user_id)})
            except (InvalidId, TypeError, PyMongoError):
                return jsonify({"error": "Geçersiz token"}), 401
            if not user:
                return jsonify({"error": "Kullanıcı bulunamadı"}), 404
            if user.get("role", "user") not in roles:
                return jsonify({"error": "Bu işlem için yetkiniz yok"}), 403
            request.user = user
            return f(*args, **kwargs)

        return decorated

    return decorator
