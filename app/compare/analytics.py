"""
Karşılaştırma Servisi
=====================
Çiftlik, tarla, mahsul karşılaştırma.
"""

from bson import ObjectId
from flask import Blueprint
from flask import jsonify
from flask import request

from app.core.security import user_auth_required
from app.database import db

compare_service_bp = Blueprint("compare_service", __name__, url_prefix="/api/compare")


@compare_service_bp.route("/farms", methods=["POST"])
@user_auth_required
def compare_farms():
    """Çiftlikleri karşılaştır."""
    try:
        data = request.get_json()
        farm_ids = data.get("farm_ids", [])

        if len(farm_ids) < 2:
            return jsonify({"error": "En az 2 çiftlik gerekli"}), 400

        farms = []
        for farm_id in farm_ids:
            farm = db.farms.find_one(
                {"_id": ObjectId(farm_id), "user_id": request.user_id}
            )
            if farm:
                farm["_id"] = str(farm["_id"])
                farms.append(farm)

        return jsonify({"farms": farms, "count": len(farms)}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@compare_service_bp.route("/crops", methods=["POST"])
@user_auth_required
def compare_crops():
    """Mahsulleri karşılaştır."""
    try:
        data = request.get_json()
        crop_ids = data.get("crop_ids", [])

        if len(crop_ids) < 2:
            return jsonify({"error": "En az 2 mahsul gerekli"}), 400

        crops = []
        for crop_id in crop_ids:
            crop = db.crops.find_one(
                {"_id": ObjectId(crop_id), "user_id": request.user_id}
            )
            if crop:
                crop["_id"] = str(crop["_id"])
                crops.append(crop)

        return jsonify({"crops": crops, "count": len(crops)}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@compare_service_bp.route("/yield", methods=["GET"])
@user_auth_required
def compare_yield():
    """Verim karşılaştırması."""
    try:
        farm_id = request.args.get("farm_id")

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
    except Exception as e:
        return jsonify({"error": str(e)}), 500
