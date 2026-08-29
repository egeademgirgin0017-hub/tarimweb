from flask import Blueprint, request, jsonify, current_app, make_response
from werkzeug.security import check_password_hash, generate_password_hash
from datetime import UTC, datetime, timedelta
import jwt
import secrets
from app.database import db
from app import limiter

auth_bp = Blueprint("authentication", __name__, url_prefix="/api/authentication")


def _email_from_contact(value):
    contact = (value or "").strip()
    if not contact:
        return ""
    if "@" in contact:
        return contact
    digits = "".join(ch for ch in contact if ch.isdigit())
    return digits + "@phone.local" if digits else ""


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

    token = jwt.encode(
        {
            "user_id": str(user["_id"]),
            "exp": datetime.now(UTC).replace(tzinfo=None) + timedelta(hours=24),
        },
        current_app.config["SECRET_KEY"],
        algorithm="HS256",
    )

    resp = make_response(jsonify({
        "token": token,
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
        max_age=60 * 60 * 24,
    )
    return resp, 200


@auth_bp.route("/logout", methods=["POST"])
def logout():
    """Cookie tabanlı oturumu sonlandırır (localStorage frontend tarafından temizlenir)."""
    resp = make_response(jsonify({"message": "Çıkış yapıldı"}))
    resp.delete_cookie(current_app.config.get("JWT_COOKIE_NAME", "token"))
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
    payload = {"message": "Doğrulama kodu oluşturuldu"}
    if current_app.debug:
        payload["reset_code"] = code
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
    if len(password) < 6:
        return jsonify({"error": "Parola en az 6 karakter olmalı"}), 400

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