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

from app.core.security import decode_token
from app.core.security import decode_token_strict
from app.core.security import is_token_revoked
from app.core.security import verify_token as _verify_token  # tek kaynak (P1-1)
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
            payload = decode_token_strict(token)

            if payload.get("type") != "access":
                return jsonify({"error": "Geçersiz token tipi"}), 401

            # Token iptal edilmiş mi kontrol et (tek kaynak: security)
            if is_token_revoked(payload.get("jti")):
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
                payload = decode_token_strict(token)
                if payload.get("type") != "access":
                    return jsonify({"error": "Geçersiz token tipi"}), 401
                # Logout ile iptal edilmiş token'lar da reddedilsin
                # (token_required ile aynı kural — P1-1 birliği)
                if is_token_revoked(payload.get("jti")):
                    return jsonify({"error": "Token iptal edilmiş"}), 401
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
    # Tek doğrulama kaynağı: app.core.security.verify_token (P1-1).
    return _verify_token(token)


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
    options = {"verify_exp": verify_exp} if verify_exp is not None else {}
    return decode_token(token, options=options)
