import re
import unicodedata

from flask import Blueprint, request, jsonify
from datetime import UTC, datetime
from bson import ObjectId
from bson.errors import InvalidId
from app.database import db
from app.core.security import user_auth_required


def _norm_name(value):
    """Turkce karakter/aksiyan duyarsiz isim normalizasyonu."""
    if not value:
        return ""
    text = unicodedata.normalize("NFD", str(value).lower())
    text = "".join(c for c in text if unicodedata.category(c) != "Mn")
    text = text.replace("\u0131", "i").replace("\u0130", "i")
    return re.sub(r"\s+", " ", text).strip()


farms_bp = Blueprint("farms", __name__, url_prefix="/api/farms")


@farms_bp.route("", methods=["POST"])
@user_auth_required
def create_farm():
    data = request.get_json(silent=True) or {}

    name = data.get("name")
    city = data.get("city")
    district = data.get("district")
    latitude = data.get("latitude")
    longitude = data.get("longitude")

    if not name:
        return jsonify({"error": "name zorunludur"}), 400

    # Il/ilce secilmisse koordinatlari sehirler koleksiyonundan otomatik doldur
    if (latitude is None or longitude is None) and city:
        sehir = next((d for d in db.sehirler.find({}) if _norm_name(d.get("name")) == _norm_name(city)), None)
        if sehir:
            if district:
                for ilce in sehir.get("ilceler", []):
                    if _norm_name(ilce.get("name")) == _norm_name(district) and ilce.get("latitude") is not None:
                        latitude = ilce.get("latitude")
                        longitude = ilce.get("longitude")
                        break
            if latitude is None and sehir.get("latitude") is not None:
                latitude = sehir.get("latitude")
                longitude = sehir.get("longitude")

    farm_doc = {
        "user_id": request.user_id,
        "name": name,
        "city": city,
        "district": district,
        "latitude": latitude,
        "longitude": longitude,
        "created_at": datetime.now(UTC).replace(tzinfo=None),
    }

    result = db.farms.insert_one(farm_doc)

    return jsonify({"message": "Tarla oluşturuldu", "farm_id": str(result.inserted_id)}), 201


@farms_bp.route("", methods=["GET"])
@user_auth_required
def list_farms():
    farms = list(db.farms.find({"user_id": request.user_id}))

    for f in farms:
        f["_id"] = str(f["_id"])
        if isinstance(f.get("created_at"), datetime):
            f["created_at"] = f["created_at"].isoformat() + "Z"

    return jsonify({"count": len(farms), "farms": farms}), 200


@farms_bp.route("/<farm_id>", methods=["GET"])
@user_auth_required
def get_farm(farm_id):
    try:
        oid = ObjectId(farm_id)
    except (InvalidId, TypeError):
        return jsonify({"error": "Tarla bulunamadı"}), 404

    farm = db.farms.find_one({"_id": oid, "user_id": request.user_id})

    if not farm:
        return jsonify({"error": "Tarla bulunamadı"}), 404

    farm["_id"] = str(farm["_id"])
    if isinstance(farm.get("created_at"), datetime):
        farm["created_at"] = farm["created_at"].isoformat() + "Z"
    return jsonify(farm), 200


@farms_bp.route("/<farm_id>", methods=["PATCH"])
@user_auth_required
def update_farm(farm_id):
    try:
        oid = ObjectId(farm_id)
    except (InvalidId, TypeError):
        return jsonify({"error": "Tarla bulunamadı"}), 404

    farm = db.farms.find_one({"_id": oid, "user_id": request.user_id})
    if not farm:
        return jsonify({"error": "Tarla bulunamadı"}), 404

    data = request.get_json(silent=True) or {}
    updates = {}
    if "name" in data:
        updates["name"] = str(data["name"]).strip()
    if "city" in data:
        updates["city"] = str(data["city"]).strip() or None
    if "district" in data:
        updates["district"] = str(data["district"]).strip() or None
    if "latitude" in data:
        try:
            updates["latitude"] = float(data["latitude"])
        except (TypeError, ValueError):
            pass
    if "longitude" in data:
        try:
            updates["longitude"] = float(data["longitude"])
        except (TypeError, ValueError):
            pass

    if updates:
        db.farms.update_one({"_id": oid}, {"$set": updates})
        farm.update(updates)

    farm["_id"] = str(farm["_id"])
    if isinstance(farm.get("created_at"), datetime):
        farm["created_at"] = farm["created_at"].isoformat() + "Z"
    return jsonify(farm), 200


@farms_bp.route("/<farm_id>", methods=["DELETE"])
@user_auth_required
def delete_farm(farm_id):
    try:
        oid = ObjectId(farm_id)
    except (InvalidId, TypeError):
        return jsonify({"error": "Tarla bulunamadı"}), 404

    result = db.farms.delete_one({"_id": oid, "user_id": request.user_id})
    if result.deleted_count == 0:
        return jsonify({"error": "Tarla bulunamadı"}), 404
    return jsonify({"message": "Tarla silindi"}), 200


@farms_bp.route("/<farm_id>/stats", methods=["GET"])
@user_auth_required
def farm_stats(farm_id):
    """Tarla ozeti - cihazlar, sensor okumaları ve sulama bilgileri."""
    try:
        oid = ObjectId(farm_id)
    except (InvalidId, TypeError):
        return jsonify({"error": "Tarla bulunamadi"}), 404

    farm = db.farms.find_one({"_id": oid, "user_id": request.user_id})
    if not farm:
        return jsonify({"error": "Tarla bulunamadi"}), 404

    farm_id_str = str(farm["_id"])

    # Tarlaya bagli cihazlar
    devices = list(db.devices.find({"farm_id": farm_id_str, "user_id": request.user_id}))
    device_ids = [str(d["_id"]) for d in devices]

    # Sensor okumalari sayisi
    total_readings = db.sensor_readings.count_documents({"metadata.device_id": {"$in": device_ids}})

    # Sulama vanaları
    valves = list(db.irrigation.find({"farm_id": farm_id_str, "user_id": request.user_id}))

    stats = {
        "farm_id": farm_id_str,
        "farm_name": farm.get("name"),
        "city": farm.get("city"),
        "district": farm.get("district"),
        "device_count": len(devices),
        "devices": [{"id": str(d["_id"]), "name": d.get("device_name"), "status": d.get("status")} for d in devices],
        "total_readings": total_readings,
        "valve_count": len(valves),
        "valves": [{"id": str(v["_id"]), "name": v.get("name"), "status": v.get("status")} for v in valves],
    }

    return jsonify(stats), 200
