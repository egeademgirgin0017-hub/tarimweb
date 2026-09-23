"""Admin: ciftlik/tarla yonetimi."""

from datetime import UTC
from datetime import datetime

from bson import ObjectId
from bson.errors import InvalidId
from flask import jsonify
from flask import request

from app.admin import admin_bp
from app.admin.helpers import _require_admin
from app.core.security import user_auth_required
from app.database import db


@admin_bp.route("/farms", methods=["GET"])
@user_auth_required
def list_farms_admin():
    """Tüm tarlaları listele (sadece admin)."""
    if not _require_admin(request.user_id):
        return jsonify({"error": "Yetkisiz erişim"}), 403

    farms = list(db.farms.find({}).sort("created_at", -1))

    # Optimizasyon: farm başına ayrı kullanıcı/cihaz sorgusu (N+1) yerine
    # toplu $in sorgularıyla lookup haritaları oluştur.
    def _valid_object_ids(values):
        oids = []
        for v in values:
            try:
                oids.append(ObjectId(v))
            except (InvalidId, TypeError):
                pass
        return oids

    user_oids = _valid_object_ids({f["user_id"] for f in farms if f.get("user_id")})
    users_by_id = (
        {
            str(u["_id"]): u.get("name")
            for u in db.users.find({"_id": {"$in": user_oids}}, {"name": 1})
        }
        if user_oids
        else {}
    )

    device_oids = _valid_object_ids(
        {f["device_id"] for f in farms if f.get("device_id")}
    )
    devices_by_id = (
        {
            str(d["_id"]): d.get("device_name")
            for d in db.devices.find({"_id": {"$in": device_oids}}, {"device_name": 1})
        }
        if device_oids
        else {}
    )

    result = []
    for f in farms:
        created = f.get("created_at")
        result.append(
            {
                "_id": str(f["_id"]),
                "name": f.get("name"),
                "city": f.get("city"),
                "district": f.get("district"),
                "user_id": f.get("user_id"),
                "owner_name": users_by_id.get(f.get("user_id")),
                "device_id": f.get("device_id"),
                "device_name": devices_by_id.get(f.get("device_id")),
                "created_at": (
                    created.isoformat() + "Z" if isinstance(created, datetime) else None
                ),
            }
        )

    return jsonify({"count": len(result), "farms": result}), 200


@admin_bp.route("/farms", methods=["POST"])
@user_auth_required
def create_farm_admin():
    """Yeni tarla ekle (sadece admin).

    name opsiyoneldir — verilmezse kullanıcı kendi ismini verebilir.
    user_id verilirse tarla o kullanıcıya atanır; verilmezse havuzda bekler
    ve isim veren kullanıcı tarafından sahiplenilir.
    """
    if not _require_admin(request.user_id):
        return jsonify({"error": "Yetkisiz erişim"}), 403

    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip()
    city = data.get("city")
    district = data.get("district")
    latitude = data.get("latitude")
    longitude = data.get("longitude")
    user_id = data.get("user_id")  # opsiyonel: kullanıcı ataması
    device_id = data.get("device_id")  # opsiyonel: cihaz bağlama

    if not city:
        return jsonify({"error": "city (il) zorunludur"}), 400

    # Kullanıcı ataması doğrula
    if user_id:
        try:
            user_oid = ObjectId(user_id)
        except (InvalidId, TypeError):
            return jsonify({"error": "Kullanıcı bulunamadı"}), 404
        if not db.users.find_one({"_id": user_oid}):
            return jsonify({"error": "Kullanıcı bulunamadı"}), 404

    farm_doc = {
        "name": name or "İsimsiz Tarla",
        "city": city,
        "district": district,
        "latitude": latitude,
        "longitude": longitude,
        "user_id": user_id,
        "created_by": request.user_id,
        "created_at": datetime.now(UTC).replace(tzinfo=None),
    }

    # Cihaz bağlama
    selected_device = None
    if device_id:
        try:
            dev_oid = ObjectId(device_id)
        except (InvalidId, TypeError):
            return jsonify({"error": "Cihaz bulunamadı"}), 404
        device = db.devices.find_one({"_id": dev_oid})
        if not device:
            return jsonify({"error": "Cihaz bulunamadı"}), 404
        if device.get("farm_id"):
            return jsonify({"error": "Bu cihaz zaten bir tarlaya bağlı"}), 409
        selected_device = device
        farm_doc["device_id"] = str(dev_oid)
        farm_doc["city"] = device.get("city") or city
        farm_doc["district"] = device.get("district") or district
        farm_doc["latitude"] = device.get("latitude") or latitude
        farm_doc["longitude"] = device.get("longitude") or longitude

    result = db.farms.insert_one(farm_doc)
    farm_id_str = str(result.inserted_id)

    # Cihazı tarlaya bağla
    if selected_device is not None:
        device_updates = {"farm_id": farm_id_str}
        if user_id:
            device_updates["user_id"] = user_id
        db.devices.update_one({"_id": selected_device["_id"]}, {"$set": device_updates})

    return (
        jsonify(
            {
                "message": "Tarla eklendi",
                "farm_id": farm_id_str,
                "name": farm_doc["name"],
            }
        ),
        201,
    )


@admin_bp.route("/farms/<farm_id>", methods=["DELETE"])
@user_auth_required
def delete_farm_admin(farm_id):
    """Tarla sil (sadece admin)."""
    if not _require_admin(request.user_id):
        return jsonify({"error": "Yetkisiz erişim"}), 403

    try:
        oid = ObjectId(farm_id)
    except (InvalidId, TypeError):
        return jsonify({"error": "Tarla bulunamadı"}), 404

    farm = db.farms.find_one({"_id": oid})
    if not farm:
        return jsonify({"error": "Tarla bulunamadı"}), 404

    farm_id_str = str(oid)
    # Tarlaya bağlı cihazların bağlantısını kaldır
    db.devices.update_many(
        {"farm_id": farm_id_str}, {"$unset": {"farm_id": "", "user_id": ""}}
    )

    db.farms.delete_one({"_id": oid})
    return jsonify({"message": "Tarla silindi"}), 200
