"""Harita verisi modulu.

Tarla ve cihaz konumlarini harita uzerinde gostermek icin
koordinat verilerini dondurur.
"""
from flask import Blueprint, request, jsonify
from app.core.security import user_auth_required
from app.database import db

map_bp = Blueprint("map", __name__, url_prefix="/api/map")


@map_bp.route("/data", methods=["GET"])
@user_auth_required
def map_data():
    """Kullanicinin tarla ve cihaz konumlarini dondur."""
    user_id = request.user_id

    # Tarlalar (koordinatli olanlar)
    farms = list(db.farms.find({
        "user_id": user_id,
        "latitude": {"$ne": None},
        "longitude": {"$ne": None},
    }))
    farm_markers = []
    for f in farms:
        farm_markers.append({
            "type": "farm",
            "id": str(f["_id"]),
            "name": f.get("name", ""),
            "latitude": f.get("latitude"),
            "longitude": f.get("longitude"),
            "city": f.get("city"),
            "district": f.get("district"),
        })

    # Cihazlar (tarlaya bagli olanlar)
    devices = list(db.devices.find({"user_id": user_id}))
    farm_lookup = {str(f["_id"]): f for f in farms}
    device_markers = []
    for d in devices:
        farm = farm_lookup.get(d.get("farm_id"))
        lat = d.get("latitude")
        lon = d.get("longitude")
        if lat is None and farm:
            lat = farm.get("latitude")
            lon = farm.get("longitude")
        if lat is None or lon is None:
            continue
        device_markers.append({
            "type": "device",
            "id": str(d["_id"]),
            "name": d.get("device_name", ""),
            "latitude": lat,
            "longitude": lon,
            "status": d.get("status"),
            "farm_id": d.get("farm_id"),
        })

    return jsonify({
        "farms": farm_markers,
        "devices": device_markers,
        "count": len(farm_markers) + len(device_markers),
    }), 200


@map_bp.route("/farms/<farm_id>", methods=["GET"])
@user_auth_required
def farm_detail(farm_id):
    """Tek bir tarlanin harita detayini dondur."""
    from bson import ObjectId
    from bson.errors import InvalidId
    try:
        oid = ObjectId(farm_id)
    except (TypeError, ValueError, InvalidId):
        return jsonify({"error": "Tarla bulunamadi"}), 404

    farm = db.farms.find_one({"_id": oid, "user_id": request.user_id})
    if not farm:
        return jsonify({"error": "Tarla bulunamadi"}), 404

    devices = list(db.devices.find({"farm_id": farm_id, "user_id": request.user_id}))
    device_list = []
    for d in devices:
        device_list.append({
            "id": str(d["_id"]),
            "name": d.get("device_name", ""),
            "status": d.get("status"),
            "last_seen": d.get("last_seen"),
        })

    return jsonify({
        "farm": {
            "id": str(farm["_id"]),
            "name": farm.get("name"),
            "latitude": farm.get("latitude"),
            "longitude": farm.get("longitude"),
            "city": farm.get("city"),
            "district": farm.get("district"),
        },
        "devices": device_list,
    }), 200