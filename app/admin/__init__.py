"""Admin paneli modülü."""
from datetime import UTC, datetime
from flask import Blueprint, request, jsonify
from bson import ObjectId
from bson.errors import InvalidId
from app.database import db
from app.core.security import user_auth_required

admin_bp = Blueprint("admin", __name__, url_prefix="/api/admin")


def _require_admin(user_id):
    """Admin yetkisi kontrolü."""
    try:
        user = db.users.find_one({"_id": ObjectId(user_id)})
    except (InvalidId, TypeError):
        return None
    if not user or user.get("role") != "admin":
        return None
    return user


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

    results = []
    for u in users:
        results.append({
            "user_id": str(u["_id"]),
            "name": u.get("name"),
            "email": u.get("email"),
            "city": u.get("city"),
            "role": u.get("role", "user"),
            "created_at": u.get("created_at").isoformat() + "Z" if isinstance(u.get("created_at"), datetime) else None,
            "last_login": u.get("last_login").isoformat() + "Z" if isinstance(u.get("last_login"), datetime) else None,
        })

    return jsonify({
        "count": len(results),
        "total": total,
        "page": page,
        "per_page": per_page,
        "users": results
    }), 200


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

    return jsonify({"message": "Rol güncellendi", "user_id": user_id, "role": role}), 200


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


@admin_bp.route("/overview", methods=["GET"])
@user_auth_required
def admin_overview():
    """Kullanici bazli tarla ve cihaz takibi (admin)."""
    if not _require_admin(request.user_id):
        return jsonify({"error": "Yetkisiz erişim"}), 403

    users = list(db.users.find({}, {"name": 1, "email": 1, "city": 1, "role": 1}))
    overview = []
    for u in users:
        uid = str(u["_id"])
        farms = list(db.farms.find({"user_id": uid}))
        devices = list(db.devices.find({"user_id": uid}))

        farm_list = []
        farm_name_by_id = {}
        for f in farms:
            fid = str(f["_id"])
            farm_name_by_id[fid] = f.get("name")
            farm_list.append({
                "name": f.get("name"),
                "city": f.get("city"),
                "district": f.get("district"),
                "latitude": f.get("latitude"),
                "longitude": f.get("longitude"),
            })

        device_list = []
        online = 0
        for d in devices:
            if d.get("status") == "online":
                online += 1
            device_list.append({
                "name": d.get("device_name"),
                "status": d.get("status"),
                "location": d.get("location"),
                "farm": farm_name_by_id.get(str(d.get("farm_id"))) if d.get("farm_id") else None,
                "last_seen": d.get("last_seen").isoformat() + "Z" if isinstance(d.get("last_seen"), datetime) else None,
            })

        overview.append({
            "user_id": uid,
            "name": u.get("name"),
            "email": u.get("email"),
            "city": u.get("city"),
            "role": u.get("role", "user"),
            "farm_count": len(farm_list),
            "device_count": len(device_list),
            "online_devices": online,
            "farms": farm_list,
            "devices": device_list,
        })

    return jsonify({
        "count": len(overview),
        "users": overview,
    }), 200


@admin_bp.route("/stats", methods=["GET"])
@user_auth_required
def admin_stats():
    """Platform istatistikleri (admin)."""
    if not _require_admin(request.user_id):
        return jsonify({"error": "Yetkisiz erişim"}), 403

    stats = {
        "total_users": db.users.count_documents({}),
        "total_farms": db.farms.count_documents({}),
        "total_devices": db.devices.count_documents({}),
        "total_readings": db.sensor_readings.count_documents({}),
        "total_crops": db.crops.count_documents({}),
        "total_valves": db.irrigation.count_documents({}),
        "total_notifications": db.notifications.count_documents({}),
        "online_devices": db.devices.count_documents({"status": "online"}),
    }

    return jsonify(stats), 200
