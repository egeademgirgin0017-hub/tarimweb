from flask import Blueprint, request, jsonify
from werkzeug.security import generate_password_hash
from datetime import datetime
from app.database import db

users_bp = Blueprint("users", __name__, url_prefix="/api/users")


@users_bp.route("/register", methods=["POST"])
def register():
    data = request.get_json(silent=True) or {}

    name = data.get("name")
    email = data.get("email")
    password = data.get("password")

    if not name or not email or not password:
        return jsonify({"error": "name, email ve password zorunludur"}), 400

    if db.users.find_one({"email": email}):
        return jsonify({"error": "Bu email ile kayıtlı kullanıcı zaten var"}), 409

    user_doc = {
        "name": name,
        "email": email,
        "password_hash": generate_password_hash(password),
        "role": "user",
        "created_at": datetime.utcnow(),
        "last_login": None,
    }

    result = db.users.insert_one(user_doc)

    return jsonify({"message": "Kullanıcı oluşturuldu", "user_id": str(result.inserted_id)}), 201