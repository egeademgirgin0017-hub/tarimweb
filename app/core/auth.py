"""
TOPRAK - Authentication & Authorization
Token doğrulama ve kullanıcı yetkilendirme.
"""

from functools import wraps

import jwt
from bson import ObjectId
from flask import current_app
from flask import g
from flask import jsonify
from flask import request

from app.database import db


def token_required(f):
    """Token doğrula ve kullanıcı bilgisini g.current_user'a ata.

    Decorator olarak kullanılır: @token_required
    """

    @wraps(f)
    def decorated(*args, **kwargs):
        token = None

        # Header'dan token al
        auth_header = request.headers.get("Authorization", "")
        if auth_header.startswith("Bearer "):
            token = auth_header[7:]

        # Cookie'den token al (fallback)
        if not token:
            token = request.cookies.get(
                current_app.config.get("JWT_COOKIE_NAME", "token")
            )

        if not token:
            return jsonify({"error": "Yetkilendirme token'ı eksik"}), 401

        try:
            payload = jwt.decode(
                token, current_app.config["SECRET_KEY"], algorithms=["HS256"]
            )

            if payload.get("type") != "access":
                return jsonify({"error": "Geçersiz token tipi"}), 401

            # Token iptal edilmiş mi kontrol et
            jti = payload.get("jti")
            if jti and db.revoked_tokens.find_one({"jti": jti}):
                return jsonify({"error": "Token iptal edilmiş"}), 401

            user = db.users.find_one({"_id": ObjectId(payload["user_id"])})
            if not user:
                return jsonify({"error": "Kullanıcı bulunamadı"}), 404

            g.current_user = user
            return f(*args, **kwargs)

        except jwt.ExpiredSignatureError:
            return jsonify({"error": "Token süresi doldu"}), 401
        except jwt.InvalidTokenError:
            return jsonify({"error": "Geçersiz token"}), 401

    return decorated


def admin_required(f):
    """Admin yetkisi kontrolü decorator'ı.

    Kullanım: @admin_required
    """

    @wraps(f)
    def decorated(*args, **kwargs):
        user = g.get("current_user")

        if not user:
            # Token doğrulamayı dene
            token = None
            auth_header = request.headers.get("Authorization", "")
            if auth_header.startswith("Bearer "):
                token = auth_header[7:]
            if not token:
                token = request.cookies.get(
                    current_app.config.get("JWT_COOKIE_NAME", "token")
                )

            if not token:
                return jsonify({"error": "Yetkilendirme token'ı eksik"}), 401

            try:
                payload = jwt.decode(
                    token, current_app.config["SECRET_KEY"], algorithms=["HS256"]
                )
                if payload.get("type") != "access":
                    return jsonify({"error": "Geçersiz token tipi"}), 401
                user = db.users.find_one({"_id": ObjectId(payload["user_id"])})
                if not user:
                    return jsonify({"error": "Kullanıcı bulunamadı"}), 404
                g.current_user = user
            except (jwt.ExpiredSignatureError, jwt.InvalidTokenError):
                return jsonify({"error": "Geçersiz token"}), 401

        if not (
            g.current_user.get("is_admin", False)
            or g.current_user.get("role") == "admin"
        ):
            return jsonify({"error": "Bu işlem için admin yetkisi gerekli"}), 403

        return f(*args, **kwargs)

    return decorated


def verify_token(token):
    """Token doğrula ve payload döndür.

    Args:
        token: JWT token string

    Returns:
        dict: Token payload veya None (geçersizse)
    """
    try:
        payload = jwt.decode(
            token, current_app.config["SECRET_KEY"], algorithms=["HS256"]
        )

        if payload.get("type") != "access":
            return None

        # Token iptal edilmiş mi kontrol et
        jti = payload.get("jti")
        if jti and db.revoked_tokens.find_one({"jti": jti}):
            return None

        return payload

    except (jwt.ExpiredSignatureError, jwt.InvalidTokenError):
        return None


def get_current_user():
    """Mevcut kullanıcıyı döndür (token'dan).

    Returns:
        dict: Kullanıcı dokümanı veya None
    """
    token = None

    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        token = auth_header[7:]

    if not token:
        token = request.cookies.get(current_app.config.get("JWT_COOKIE_NAME", "token"))

    if not token:
        return None

    payload = verify_token(token)
    if not payload:
        return None

    return db.users.find_one({"_id": ObjectId(payload["user_id"])})


def _get_token_payload(token, verify_exp=True):
    """Token'ı decode edip payload döndürür (expired kontrolü isteğe bağlı).

    Args:
        token: JWT token string
        verify_exp: expires kontrolü yapılsın mı (default True)

    Returns:
        dict: Payload veya None (decode edilemezse)
    """
    try:
        options = {"verify_exp": verify_exp} if verify_exp is not None else {}
        return jwt.decode(
            token,
            current_app.config["SECRET_KEY"],
            algorithms=["HS256"],
            options=options,
        )
    except jwt.InvalidTokenError:
        return None
