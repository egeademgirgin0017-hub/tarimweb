"""
TOPRAK - Search Routes (Optimized)
Arama endpoint'leri.
"""

from bson import ObjectId
from flask import Blueprint, g, jsonify, request

from app import limiter
from app.core.auth import token_required
from app.database import db

search_bp = Blueprint("search", __name__, url_prefix="/api/search")


@search_bp.route("", methods=["GET"])
@token_required
@limiter.limit("30 per minute")
def search():
    """Genel arama."""
    user = g.current_user
    query = request.args.get("q", "").strip()

    if not query or len(query) < 2:
        return jsonify({"error": "Arama sorgusu en az 2 karakter olmalı"}), 400

    results = {"farms": [], "fields": [], "devices": [], "crops": []}

    # Çiftlik ara
    results["farms"] = list(
        db.farms.find(
            {
                "owner_id": ObjectId(user["_id"]),
                "name": {"$regex": query, "$options": "i"},
            }
        ).limit(10)
    )

    # Alan ara
    results["fields"] = list(
        db.fields.find(
            {
                "owner_id": ObjectId(user["_id"]),
                "name": {"$regex": query, "$options": "i"},
            }
        ).limit(10)
    )

    # Cihaz ara
    results["devices"] = list(
        db.devices.find(
            {
                "owner_id": ObjectId(user["_id"]),
                "$or": [
                    {"name": {"$regex": query, "$options": "i"}},
                    {"device_id": {"$regex": query, "$options": "i"}},
                ],
            }
        ).limit(10)
    )

    # Ekin ara
    results["crops"] = list(
        db.crops.find(
            {
                "owner_id": ObjectId(user["_id"]),
                "type": {"$regex": query, "$options": "i"},
            }
        ).limit(10)
    )

    # ID'leri string'e çevir
    for category in results:
        for item in results[category]:
            item["_id"] = str(item["_id"])

    return jsonify(results)
