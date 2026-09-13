from functools import wraps

import bcrypt
from bson import ObjectId
from flask import current_app, jsonify, request
import jwt

from app.database import db


def create_token(payload, token_type="access"):  # nosec B107 - JWT token tipi sabiti, kimlik bilgisi degil
    """JWT token oluştur."""
    from datetime import UTC, datetime, timedelta

    import jwt

    now = datetime.now(UTC).replace(tzinfo=None)
    if token_type == "access":  # nosec B105 - JWT token tipi sabiti, sifre degil
        payload["exp"] = now + timedelta(hours=2)
        payload["type"] = "access"
    else:
        payload["exp"] = now + timedelta(days=30)
        payload["type"] = "refresh"

    payload["iat"] = now
    return jwt.encode(payload, current_app.config["SECRET_KEY"], algorithm="HS256")


def hash_password(password):
    """Şifre hashle."""
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def verify_password(password, hashed):
    """Şifre doğrula."""
    return bcrypt.checkpw(password.encode(), hashed.encode())


def decode_token(token):
    """JWT token'ı çözer ve payload döndürür, geçersizse None."""
    try:
        return jwt.decode(token, current_app.config["SECRET_KEY"], algorithms=["HS256"])
    except (jwt.ExpiredSignatureError, jwt.InvalidTokenError):
        return None


def verify_device_token():
    """Header'dan device-token'ı okuyup kayıtlı cihazı döndürür, yoksa None."""
    token = request.headers.get("device-token")
    if not token:
        return None
    return db.devices.find_one({"device_token": token})


def device_auth_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        device = verify_device_token()
        if not device:
            return jsonify({"error": "Geçersiz veya eksik device-token"}), 401
        request.device = device
        return f(*args, **kwargs)

    return decorated


def user_auth_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        auth_header = request.headers.get("Authorization", "")

        if not auth_header.startswith("Bearer "):
            token = request.cookies.get(current_app.config.get("JWT_COOKIE_NAME", "token"))
            if not token:
                return jsonify({"error": "Yetkilendirme token'ı eksik"}), 401
        else:
            token = auth_header.split(" ", 1)[1]

        try:
            payload = jwt.decode(token, current_app.config["SECRET_KEY"], algorithms=["HS256"])
        except jwt.ExpiredSignatureError:
            return jsonify({"error": "Token süresi doldu"}), 401
        except jwt.InvalidTokenError:
            return jsonify({"error": "Geçersiz token"}), 401

        # Refresh token'lar yalnızca /api/authentication/refresh ucunda
        # geçerlidir; API erişimi için asla kabul edilmez
        if payload.get("type") == "refresh":
            return jsonify({"error": "Geçersiz token"}), 401

        request.user_id = payload["user_id"]
        return f(*args, **kwargs)

    return decorated


def role_required(*roles):
    """Belirli rollere sahip kullanıcıların erişimini kısıtlar.

    Kullanım: @role_required("admin") veya @role_required("admin", "viewer")
    """

    def decorator(f):
        @wraps(f)
        def decorated(*args, **kwargs):
            user = db.users.find_one({"_id": ObjectId(request.user_id)})
            if not user:
                return jsonify({"error": "Kullanıcı bulunamadı"}), 404
            if user.get("role", "user") not in roles:
                return jsonify({"error": "Bu işlem için yetkiniz yok"}), 403
            request.user = user
            return f(*args, **kwargs)

        return decorated

    return decorator
