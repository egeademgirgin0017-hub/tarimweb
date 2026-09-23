"""
Arama Servisi
=============
Genel arama işlemleri.
"""

from flask import Blueprint
from flask import jsonify
from flask import request

from app.core.security import user_auth_required
from app.database import db

search_service_bp = Blueprint("search_service", __name__, url_prefix="/api/search")


@search_service_bp.route("/all", methods=["GET"])
@user_auth_required
def global_search():
    """Genel arama."""
    query = request.args.get("q", "")

    if not query:
        return jsonify({"error": "Arama sorgusu gerekli"}), 400

    user_id = request.user_id
    results = {
        "farms": [],
        "fields": [],
        "devices": [],
        "crops": [],
    }

    # Çiftliklerde ara
    for farm in db.farms.find(
        {"user_id": user_id, "name": {"$regex": query, "$options": "i"}}
    ):
        results["farms"].append(
            {
                "id": str(farm["_id"]),
                "name": farm.get("name"),
                "type": "farm",
            }
        )

    # Tarlalarda ara
    for field in db.fields.find(
        {"user_id": user_id, "name": {"$regex": query, "$options": "i"}}
    ):
        results["fields"].append(
            {
                "id": str(field["_id"]),
                "name": field.get("name"),
                "type": "field",
            }
        )

    # Cihazlarda ara
    for device in db.devices.find(
        {"user_id": user_id, "device_name": {"$regex": query, "$options": "i"}}
    ):
        results["devices"].append(
            {
                "id": str(device["_id"]),
                "name": device.get("device_name"),
                "type": "device",
            }
        )

    # Mahsullerde ara
    for crop in db.crops.find(
        {"user_id": user_id, "name": {"$regex": query, "$options": "i"}}
    ):
        results["crops"].append(
            {
                "id": str(crop["_id"]),
                "name": crop.get("name"),
                "type": "crop",
            }
        )

    total = (
        len(results["farms"])
        + len(results["fields"])
        + len(results["devices"])
        + len(results["crops"])
    )

    return jsonify({"query": query, "results": results, "total": total}), 200


@search_service_bp.route("/farms", methods=["GET"])
@user_auth_required
def search_farms():
    """Çiftlik ara."""
    query = request.args.get("q", "")
    user_id = request.user_id

    farms = list(
        db.farms.find(
            {"user_id": user_id, "name": {"$regex": query, "$options": "i"}}
        ).limit(20)
    )

    for farm in farms:
        farm["_id"] = str(farm["_id"])

    return jsonify({"farms": farms, "count": len(farms)}), 200


@search_service_bp.route("/devices", methods=["GET"])
@user_auth_required
def search_devices():
    """Cihaz ara."""
    query = request.args.get("q", "")
    user_id = request.user_id

    devices = list(
        db.devices.find(
            {"user_id": user_id, "device_name": {"$regex": query, "$options": "i"}}
        ).limit(20)
    )

    for device in devices:
        device["_id"] = str(device["_id"])

    return jsonify({"devices": devices, "count": len(devices)}), 200
