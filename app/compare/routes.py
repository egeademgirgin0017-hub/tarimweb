"""
TOPRAK - Compare Routes (Optimized)
Karşılaştırma endpoint'leri.
"""

from flask import Blueprint, request, jsonify, g
from bson import ObjectId
from datetime import datetime, timedelta, UTC
from app.database import db
from app.core.auth import token_required
from app import limiter

compare_bp = Blueprint("compare", __name__, url_prefix="/api/compare")


@compare_bp.route("/fields", methods=["GET"])
@token_required
@limiter.limit("20 per minute")
def compare_fields():
    """Alanları karşılaştır."""
    user = g.current_user
    field_ids = request.args.get("field_ids", "").split(",")

    if len(field_ids) < 2:
        return jsonify({"error": "En az 2 alan ID gerekli"}), 400

    fields = []
    for fid in field_ids:
        field = db.fields.find_one(
            {"_id": ObjectId(fid), "owner_id": ObjectId(user["_id"])}
        )
        if field:
            field["_id"] = str(field["_id"])
            fields.append(field)

    if len(fields) < 2:
        return jsonify({"error": "Geçerli alan bulunamadı"}), 404

    # Her alan için sensör istatistikleri
    since = datetime.now(UTC).replace(tzinfo=None) - timedelta(days=7)

    comparison = []
    for field in fields:
        stats = list(
            db.sensor_data.aggregate(
                [
                    {
                        "$match": {
                            "field_id": ObjectId(field["_id"]),
                            "timestamp": {"$gte": since},
                        }
                    },
                    {
                        "$group": {
                            "_id": "$sensor_type",
                            "avg": {"$avg": "$value"},
                            "min": {"$min": "$value"},
                            "max": {"$max": "$value"},
                        }
                    },
                ]
            )
        )

        comparison.append({"field": field, "sensor_stats": stats})

    return jsonify({"comparison": comparison})


@compare_bp.route("/crops", methods=["GET"])
@token_required
@limiter.limit("20 per minute")
def compare_crops():
    """Ekinleri karşılaştır."""
    user = g.current_user
    crop_ids = request.args.get("crop_ids", "").split(",")

    if len(crop_ids) < 2:
        return jsonify({"error": "En az 2 ekin ID gerekli"}), 400

    crops = []
    for cid in crop_ids:
        crop = db.crops.find_one(
            {"_id": ObjectId(cid), "owner_id": ObjectId(user["_id"])}
        )
        if crop:
            crop["_id"] = str(crop["_id"])
            crops.append(crop)

    if len(crops) < 2:
        return jsonify({"error": "Geçerli ekin bulunamadı"}), 404

    return jsonify({"crops": crops})
