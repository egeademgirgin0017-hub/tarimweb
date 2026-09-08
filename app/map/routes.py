"""
TOPRAK - Map Routes (Optimized)
Harita verileri endpoint'leri.
"""

from bson import ObjectId
from flask import Blueprint, g, jsonify, request

from app import limiter
from app.core.auth import token_required
from app.database import db
from app.services.cache import cache

map_bp = Blueprint("map", __name__, url_prefix="/api/map")


@map_bp.route("/farms", methods=["GET"])
@token_required
@limiter.limit("30 per minute")
def get_map_farms():
    """Harita için çiftlik konumları (cached)."""
    user = g.current_user
    cache_key = f"map:farms:{user['_id']}"

    cached = cache.get(cache_key)
    if cached:
        return jsonify(cached)

    farms = list(
        db.farms.find(
            {
                "owner_id": ObjectId(user["_id"]),
                "location": {"$exists": True, "$ne": {}},
            }
        )
    )

    result = []
    for farm in farms:
        if "coordinates" in farm.get("location", {}):
            result.append(
                {
                    "id": str(farm["_id"]),
                    "name": farm.get("name"),
                    "coordinates": farm["location"]["coordinates"],
                    "field_count": db.fields.count_documents({"farm_id": farm["_id"]}),
                }
            )

    cache.set(cache_key, result, ttl=300)
    return jsonify(result)


@map_bp.route("/fields", methods=["GET"])
@token_required
@limiter.limit("30 per minute")
def get_map_fields():
    """Harita için alan konumları."""
    user = g.current_user
    farm_id = request.args.get("farm_id")

    query = {"owner_id": ObjectId(user["_id"])}
    if farm_id:
        query["farm_id"] = ObjectId(farm_id)

    fields = list(db.fields.find(query))

    result = []
    for field in fields:
        if "coordinates" in field.get("location", {}):
            result.append(
                {
                    "id": str(field["_id"]),
                    "name": field.get("name"),
                    "coordinates": field["location"]["coordinates"],
                    "area": field.get("area_hectare"),
                    "farm_id": str(field.get("farm_id", "")),
                }
            )

    return jsonify(result)


@map_bp.route("/devices", methods=["GET"])
@token_required
@limiter.limit("30 per minute")
def get_map_devices():
    """Harita için cihaz konumları."""
    user = g.current_user
    field_id = request.args.get("field_id")

    query = {"owner_id": ObjectId(user["_id"])}
    if field_id:
        query["field_id"] = ObjectId(field_id)

    devices = list(db.devices.find(query))

    result = []
    for device in devices:
        if "coordinates" in device.get("location", {}):
            result.append(
                {
                    "id": str(device["_id"]),
                    "name": device.get("name"),
                    "device_id": device.get("device_id"),
                    "coordinates": device["location"]["coordinates"],
                    "status": device.get("status"),
                    "battery": device.get("battery_level"),
                }
            )

    return jsonify(result)
