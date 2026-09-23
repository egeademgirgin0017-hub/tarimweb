"""
Harita Servisi
=============
Konum ve harita işlemleri.
"""

from flask import Blueprint
from flask import jsonify
from flask import request

from app.core.security import user_auth_required
from app.database import db

map_service_bp = Blueprint("map_service", __name__, url_prefix="/api/map")


@map_service_bp.route("/farms", methods=["GET"])
@user_auth_required
def get_farm_locations():
    """Kullanıcı çiftliklerinin konumlarını getir."""
    user_id = request.user_id

    farms = list(db.farms.find({"user_id": user_id}))

    locations = []
    for farm in farms:
        location = farm.get("location", {}) or {}
        # Hem location dict hem kök alandaki latitude/longitude formatlarını destekle
        lat = location.get("lat") or farm.get("latitude")
        lng = location.get("lng") or farm.get("longitude")
        if lat and lng:
            locations.append(
                {
                    "farm_id": str(farm["_id"]),
                    "name": farm.get("name", "Bilinmeyen"),
                    "lat": lat,
                    "lng": lng,
                }
            )

    return jsonify({"locations": locations, "count": len(locations)}), 200


@map_service_bp.route("/devices", methods=["GET"])
@user_auth_required
def get_device_locations():
    """Kullanıcı cihazlarının konumlarını getir."""
    user_id = request.user_id

    devices = list(db.devices.find({"user_id": user_id}))

    locations = []
    for device in devices:
        location = device.get("location", {}) or {}
        lat = location.get("lat") or device.get("latitude")
        lng = location.get("lng") or device.get("longitude")
        if lat and lng:
            locations.append(
                {
                    "device_id": str(device["_id"]),
                    "name": device.get("device_name", "Bilinmeyen"),
                    "lat": lat,
                    "lng": lng,
                    "status": device.get("status", "offline"),
                }
            )

    return jsonify({"locations": locations, "count": len(locations)}), 200


@map_service_bp.route("/fields", methods=["GET"])
@user_auth_required
def get_field_boundaries():
    """Tarla sınırlarını getir."""
    user_id = request.user_id
    farm_id = request.args.get("farm_id")

    query = {"user_id": user_id}
    if farm_id:
        query["farm_id"] = farm_id

    fields = list(db.fields.find(query))

    boundaries = []
    for field in fields:
        location = field.get("location", {}) or {}
        field_boundaries = location.get("boundaries") or field.get("boundaries")
        if field_boundaries:
            boundaries.append(
                {
                    "field_id": str(field["_id"]),
                    "name": field.get("name", "Bilinmeyen"),
                    "boundaries": field_boundaries,
                    "area_hectares": field.get("area_hectares", 0),
                }
            )

    return jsonify({"fields": boundaries, "count": len(boundaries)}), 200


@map_service_bp.route("/search", methods=["GET"])
@user_auth_required
def search_location():
    """Konum ara (adres -> koordinat)."""
    query = request.args.get("q", "")

    if not query:
        return jsonify({"error": "Arama sorgusu gerekli"}), 400

    # Basit arama (gerçek geocoding API entegrasyonu için genişletilebilir)
    # Şimdi mock data döndür
    results = [
        {
            "name": f"{query}, İstanbul",
            "lat": 41.0082,
            "lng": 28.9784,
        },
        {
            "name": f"{query}, Ankara",
            "lat": 39.9334,
            "lng": 32.8597,
        },
    ]

    return jsonify({"results": results}), 200
