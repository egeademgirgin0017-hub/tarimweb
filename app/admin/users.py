"""Admin: kullanici yonetimi endpointleri."""

from bson import ObjectId
from bson.errors import InvalidId
from flask import jsonify
from flask import request

from app.admin import admin_bp
from app.admin.helpers import _require_admin
from app.admin.helpers import _serialize_user
from app.core.security import user_auth_required
from app.database import db


@admin_bp.route("/users", methods=["GET"])
@user_auth_required
def list_users():
    """Tüm kullanıcıları listele (admin)."""
    if not _require_admin(request.user_id):
        return jsonify({"error": "Yetkisiz erişim"}), 403

    page = max(1, request.args.get("page", 1, type=int))
    per_page = min(100, max(1, request.args.get("per_page", 20, type=int)))
    skip = (page - 1) * per_page

    total = db.users.count_documents({})
    users = list(db.users.find().skip(skip).limit(per_page).sort("created_at", -1))

    results = [_serialize_user(u) for u in users]

    return (
        jsonify(
            {
                "count": len(results),
                "total": total,
                "page": page,
                "per_page": per_page,
                "users": results,
            }
        ),
        200,
    )


@admin_bp.route("/users/<user_id>/role", methods=["PATCH"])
@user_auth_required
def update_user_role(user_id):
    """Kullanıcı rolünü güncelle (admin)."""
    if not _require_admin(request.user_id):
        return jsonify({"error": "Yetkisiz erişim"}), 403

    try:
        oid = ObjectId(user_id)
    except (InvalidId, TypeError):
        return jsonify({"error": "Kullanıcı bulunamadı"}), 404

    data = request.get_json(silent=True) or {}
    role = data.get("role")

    if role not in ("user", "admin", "viewer"):
        return jsonify({"error": "Gecersiz rol. user, admin veya viewer olmali"}), 400

    result = db.users.update_one({"_id": oid}, {"$set": {"role": role}})
    if result.matched_count == 0:
        return jsonify({"error": "Kullanıcı bulunamadı"}), 404

    return (
        jsonify({"message": "Rol güncellendi", "user_id": user_id, "role": role}),
        200,
    )


@admin_bp.route("/users/<user_id>", methods=["DELETE"])
@user_auth_required
def delete_user(user_id):
    """Kullanıcı sil (admin) - ilişkili verilerle birlikte."""
    if not _require_admin(request.user_id):
        return jsonify({"error": "Yetkisiz erişim"}), 403

    try:
        oid = ObjectId(user_id)
    except (InvalidId, TypeError):
        return jsonify({"error": "Kullanıcı bulunamadı"}), 404

    # Admin kendini silemez
    if str(oid) == request.user_id:
        return jsonify({"error": "Kendi hesabınızı silemezsiniz"}), 400

    # İlişkili verileri sil
    db.devices.delete_many({"user_id": user_id})
    db.farms.delete_many({"user_id": user_id})
    db.fields.delete_many({"user_id": user_id})
    db.crops.delete_many({"user_id": user_id})
    db.irrigation.delete_many({"user_id": user_id})
    db.notifications.delete_many({"user_id": user_id})
    db.sensor_readings.delete_many({"metadata.user_id": user_id})

    # Kullanıcıyı sil
    result = db.users.delete_one({"_id": oid})
    if result.deleted_count == 0:
        return jsonify({"error": "Kullanıcı bulunamadı"}), 404

    return jsonify({"message": "Kullanıcı ve ilişkili veriler silindi"}), 200
