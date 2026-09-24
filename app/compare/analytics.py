"""
Karşılaştırma Servisi
=====================
Çiftlik, tarla, mahsul karşılaştırma.
"""

from bson import ObjectId
from bson.errors import InvalidId
from flask import Blueprint
from flask import jsonify
from flask import request
from pymongo.errors import PyMongoError

from app.core.security import user_auth_required
from app.database import db

compare_service_bp = Blueprint("compare_service", __name__, url_prefix="/api/compare")


@compare_service_bp.route("/farms", methods=["POST"])
@user_auth_required
def compare_farms():
    """Çiftlikleri karşılaştır."""
    data = request.get_json(silent=True)
    farm_ids = data.get("farm_ids", []) if isinstance(data, dict) else []
    if not isinstance(farm_ids, list) or len(farm_ids) < 2:
        return jsonify({"error": "En az 2 çiftlik gerekli"}), 400
    try:
        farm_oids = [ObjectId(farm_id) for farm_id in farm_ids]
    except (InvalidId, TypeError):
        return jsonify({"error": "Geçersiz çiftlik kimliği"}), 400

    try:
        farms = []
        for farm_oid in farm_oids:
            farm = db.farms.find_one({"_id": farm_oid, "user_id": request.user_id})
            if farm:
                farm["_id"] = str(farm["_id"])
                farms.append(farm)

        return jsonify({"farms": farms, "count": len(farms)}), 200
    except (PyMongoError, TypeError, ValueError, AttributeError) as exc:
        return jsonify({"error": str(exc)}), 500


@compare_service_bp.route("/crops", methods=["POST"])
@user_auth_required
def compare_crops():
    """Mahsulleri karşılaştır."""
    data = request.get_json(silent=True)
    crop_ids = data.get("crop_ids", []) if isinstance(data, dict) else []
    if not isinstance(crop_ids, list) or len(crop_ids) < 2:
        return jsonify({"error": "En az 2 mahsul gerekli"}), 400
    try:
        crop_oids = [ObjectId(crop_id) for crop_id in crop_ids]
    except (InvalidId, TypeError):
        return jsonify({"error": "Geçersiz mahsul kimliği"}), 400

    try:
        crops = []
        for crop_oid in crop_oids:
            crop = db.crops.find_one({"_id": crop_oid, "user_id": request.user_id})
            if crop:
                crop["_id"] = str(crop["_id"])
                crops.append(crop)

        return jsonify({"crops": crops, "count": len(crops)}), 200
    except (PyMongoError, TypeError, ValueError, AttributeError) as exc:
        return jsonify({"error": str(exc)}), 500


@compare_service_bp.route("/yield", methods=["GET"])
@user_auth_required
def compare_yield():
    """Verim karşılaştırması."""
    try:
        pipeline = [
            {"$match": {"user_id": request.user_id}},
            {
                "$group": {
                    "_id": "$farm_id",
                    "total_yield": {"$sum": "$yield_amount"},
                    "crop_count": {"$sum": 1},
                }
            },
            {"$sort": {"total_yield": -1}},
        ]

        results = list(db.crops.aggregate(pipeline))

        return jsonify({"yield_comparison": results}), 200
    except (PyMongoError, TypeError, ValueError, AttributeError) as exc:
        return jsonify({"error": str(exc)}), 500
