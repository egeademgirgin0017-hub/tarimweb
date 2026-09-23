"""Admin: IoT cihaz yonetimi (kayit, yetkilendirme, silme, istatistik)."""

import secrets
from datetime import UTC
from datetime import datetime

from bson import ObjectId
from bson.errors import InvalidId
from flask import jsonify
from flask import request

from app.admin import admin_bp
from app.admin.helpers import _require_admin
from app.admin.helpers import _serialize_device
from app.core.security import hash_device_token
from app.core.security import user_auth_required
from app.database import db


@admin_bp.route("/devices", methods=["GET"])
@user_auth_required
def list_devices():
    """Tüm cihazları listele (admin)."""
    if not _require_admin(request.user_id):
        return jsonify({"error": "Yetkisiz erişim"}), 403

    page = max(1, request.args.get("page", 1, type=int))
    per_page = min(100, max(1, request.args.get("per_page", 20, type=int)))
    skip = (page - 1) * per_page

    total = db.devices.count_documents({})
    devices = list(db.devices.find().skip(skip).limit(per_page).sort("created_at", -1))

    results = [_serialize_device(d) for d in devices]

    return (
        jsonify(
            {
                "count": len(results),
                "total": total,
                "page": page,
                "per_page": per_page,
                "devices": results,
            }
        ),
        200,
    )


@admin_bp.route("/devices/register", methods=["POST"])
@user_auth_required
def register_device_admin():
    """Yeni bir cihaz kaydet (admin). Aynı device_id ile çakışma → 409."""
    if not _require_admin(request.user_id):
        return jsonify({"error": "Yetkisiz erişim"}), 403

    data = request.get_json(silent=True) or {}
    device_unique_id = data.get("device_id")
    device_name = data.get("device_name")
    device_type = data.get("device_type")
    user_id = data.get("user_id")  # opsiyonel: kullanıcı ataması
    farm_id = data.get("farm_id")  # opsiyonel: tarla ataması
    location = data.get("location")
    city = data.get("city")
    district = data.get("district")

    if not device_unique_id:
        return (
            jsonify(
                {"error": "device_id zorunludur (ESP32 tarafından rapor edilen kimlik)"}
            ),
            400,
        )
    if not device_name:
        return jsonify({"error": "device_name zorunludur"}), 400

    # İl/ilçe verildiyse location alanını otomatik birleştir
    if not location and (city or district):
        location = ", ".join(x for x in (city, district) if x)

    # Aynı device_id'ye sahip cihaz zaten varsa 409 (çakışma) dön
    existing = db.devices.find_one({"device_id": device_unique_id})
    if existing:
        return (
            jsonify(
                {
                    "error": "Bu cihaz ID zaten kayitli",
                    "device_id": str(existing["_id"]),
                    "device_unique_id": device_unique_id,
                }
            ),
            409,
        )

    device_token = secrets.token_hex(32)

    device_doc = {
        "device_id": device_unique_id,
        # Güvenlik: token plaintext saklanmaz, yalnızca SHA256 hash'i tutulur.
        "device_token_hash": hash_device_token(device_token),
        "device_name": device_name,
        "device_type": device_type,
        "user_id": user_id,
        "farm_id": farm_id,
        "location": location,
        "city": city,
        "district": district,
        "status": "offline",
        "authorized": True,  # admin tarafıdan kaydolduğu için otomatik yetkili
        "registered_by": request.user_id,
        "authorized_at": datetime.now(UTC).replace(tzinfo=None),
        "last_seen": None,
        "created_at": datetime.now(UTC).replace(tzinfo=None),
    }

    result = db.devices.insert_one(device_doc)

    return (
        jsonify(
            {
                "message": "Cihaz kaydedildi",
                "device_id": str(result.inserted_id),
                "device_token": device_token,
                "device_unique_id": device_unique_id,
                "authorized": True,
            }
        ),
        201,
    )


@admin_bp.route("/devices/<device_id>", methods=["DELETE"])
@user_auth_required
def delete_device_admin(device_id):
    """Cihaz sil (sadece admin). device_id ObjectId ya da ESP32 device_unique_id olabilir."""
    if not _require_admin(request.user_id):
        return jsonify({"error": "Yetkisiz erişim"}), 403

    # ObjectId mi yoksa device_id string mi?
    try:
        oid = ObjectId(device_id)
        query = {"_id": oid}
    except (InvalidId, TypeError):
        query = {"device_id": device_id}

    existing = db.devices.find_one(query)
    if not existing:
        return jsonify({"error": "Cihaz bulunamadi"}), 404

    db.devices.delete_one(query)
    # İlgili sensör verilerini de temizle
    uid = existing.get("device_id") or str(existing.get("_id"))
    db.sensor_readings.delete_many({"metadata.device_id": uid})

    return jsonify({"message": "Cihaz silindi", "device_id": str(existing["_id"])}), 200


@admin_bp.route("/devices/<device_id>/authorize", methods=["PATCH"])
@user_auth_required
def authorize_device(device_id):
    """Cihazı yetkilendir veya yetkisizleştir (admin)."""
    if not _require_admin(request.user_id):
        return jsonify({"error": "Yetkisiz erişim"}), 403

    try:
        oid = ObjectId(device_id)
        query = {"_id": oid}
    except (InvalidId, TypeError):
        query = {"device_id": device_id}

    device = db.devices.find_one(query)
    if not device:
        return jsonify({"error": "Cihaz bulunamadi"}), 404

    data = request.get_json(silent=True) or {}
    action = data.get("action", "authorize")

    if action == "authorize":
        db.devices.update_one(
            query,
            {
                "$set": {
                    "authorized": True,
                    "authorized_at": datetime.now(UTC).replace(tzinfo=None),
                }
            },
        )
        return jsonify({"message": "Cihaz yetklilestirildi", "authorized": True}), 200
    elif action == "unauthorize":
        db.devices.update_one(query, {"$set": {"authorized": False}})
        return (
            jsonify({"message": "Cihaz yetkisizlestirildi", "authorized": False}),
            200,
        )
    else:
        return jsonify({"error": "action 'authorize' veya 'unauthorize' olmali"}), 400


@admin_bp.route("/devices/pending", methods=["GET"])
@user_auth_required
def list_pending_devices():
    """Yetkisiz (beklemede) cihazları listele (admin)."""
    if not _require_admin(request.user_id):
        return jsonify({"error": "Yetkisiz erişim"}), 403

    devices = list(
        db.devices.find({"authorized": {"$ne": True}}).sort("created_at", -1)
    )
    results = [_serialize_device(d) for d in devices]
    return jsonify({"count": len(results), "devices": results}), 200


@admin_bp.route("/devices/stats", methods=["GET"])
@user_auth_required
def device_stats_admin():
    """Cihaz istatistikleri (admin)."""
    if not _require_admin(request.user_id):
        return jsonify({"error": "Yetkisiz erişim"}), 403

    stats = {
        "total_devices": db.devices.count_documents({}),
        "authorized_devices": db.devices.count_documents({"authorized": True}),
        "unauthorized_devices": db.devices.count_documents(
            {"authorized": {"$ne": True}}
        ),
        "online_devices": db.devices.count_documents({"status": "online"}),
        "offline_devices": db.devices.count_documents({"status": {"$ne": "online"}}),
    }
    return jsonify(stats), 200
