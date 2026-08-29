from flask import Blueprint, request, jsonify
from datetime import UTC, datetime
from bson import ObjectId
from bson.errors import InvalidId
from app.database import db
from app.core.security import user_auth_required

crops_bp = Blueprint("crops", __name__, url_prefix="/api/crops")


def _as_json(doc):
    out = dict(doc)
    out["_id"] = str(out["_id"])
    for key, value in list(out.items()):
        if isinstance(value, datetime):
            out[key] = value.isoformat() + "Z"
    return out


def _farm_owned(farm_id, user_id):
    try:
        oid = ObjectId(farm_id)
    except (InvalidId, TypeError):
        return None
    return db.farms.find_one({"_id": oid, "user_id": user_id})


@crops_bp.route("", methods=["POST"])
@user_auth_required
def create_crop():
    data = request.get_json(silent=True) or {}
    crop_name = (data.get("crop_name") or "").strip()
    farm_id = data.get("farm_id")
    plant_date = (data.get("plant_date") or "").strip() or None
    harvest_date = (data.get("harvest_date") or "").strip() or None
    status = (data.get("status") or "Planlandı").strip()

    if not crop_name:
        return jsonify({"error": "crop_name zorunludur"}), 400

    farm_name = None
    if farm_id:
        farm = _farm_owned(farm_id, request.user_id)
        if not farm:
            return jsonify({"error": "Tarla bulunamadı"}), 404
        farm_name = farm.get("name")

    doc = {
        "user_id": request.user_id,
        "farm_id": farm_id,
        "farm_name": farm_name,
        "crop_name": crop_name,
        "plant_date": plant_date,
        "harvest_date": harvest_date,
        "status": status,
        "created_at": datetime.now(UTC).replace(tzinfo=None),
    }
    result = db.crops.insert_one(doc)
    return jsonify({"message": "Ekim planı kaydedildi", "crop_id": str(result.inserted_id)}), 201


@crops_bp.route("", methods=["GET"])
@user_auth_required
def list_crops():
    crops = list(db.crops.find({"user_id": request.user_id}).sort("created_at", -1))
    return jsonify({"count": len(crops), "crops": [_as_json(c) for c in crops]}), 200
