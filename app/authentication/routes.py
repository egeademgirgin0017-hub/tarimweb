from flask import Blueprint, request, jsonify, current_app
from werkzeug.security import check_password_hash
from datetime import datetime, timedelta
import jwt
from app.database import db
from app import limiter

auth_bp = Blueprint("authentication", __name__, url_prefix="/api/authentication")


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

    db.users.update_one({"_id": user["_id"]}, {"$set": {"last_login": datetime.utcnow()}})

    token = jwt.encode(
        {
            "user_id": str(user["_id"]),
            "exp": datetime.utcnow() + timedelta(hours=24),
        },
        current_app.config["SECRET_KEY"],
        algorithm="HS256",
    )

    return jsonify({
        "token": token,
        "name": user.get("name"),
        "email": user.get("email"),
        "city": user.get("city"),
    }), 200