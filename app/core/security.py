from functools import wraps
from flask import request, jsonify, current_app
import jwt
from app.database import db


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