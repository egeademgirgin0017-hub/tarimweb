from flask import Blueprint, request, jsonify
from datetime import UTC, datetime
from bson import ObjectId
from app.database import db
from app.core.security import user_auth_required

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

    return jsonify({"count": len(farms), "farms": farms}), 200


@farms_bp.route("/<farm_id>", methods=["GET"])
@user_auth_required
def get_farm(farm_id):
    farm = db.farms.find_one({"_id": ObjectId(farm_id), "user_id": request.user_id})

    if not farm:
        return jsonify({"error": "Tarla bulunamadı"}), 404

    farm["_id"] = str(farm["_id"])
    return jsonify(farm), 200