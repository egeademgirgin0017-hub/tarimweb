"""
Mahsul Yönetim Sistemi
=======================
Mahsul ekleme, listeleme, güncelleme, silme.
"""

from flask import Blueprint, jsonify, request
from app.core.security import user_auth_required
from app.database import db
from datetime import datetime
from bson import ObjectId
from bson.errors import InvalidId

crops_management_bp = Blueprint("crops_management", __name__, url_prefix="/api/crops-management")


@crops_management_bp.route("", methods=["GET"])
@user_auth_required
def list_crops():
    """Kullanıcının mahsullerini listele."""
    try:
        user_id = request.user_id
        farm_id = request.args.get("farm_id")
        
        query = {"user_id": user_id}
        if farm_id:
            query["farm_id"] = farm_id
        
        crops = list(db.crops.find(query).sort("planting_date", -1))
        
        for crop in crops:
            crop["_id"] = str(crop["_id"])
            if "planting_date" in crop:
                crop["planting_date"] = crop["planting_date"].isoformat()
            if "harvest_date" in crop:
                crop["harvest_date"] = crop["harvest_date"].isoformat()
        
        return jsonify({"crops": crops, "count": len(crops)}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@crops_management_bp.route("", methods=["POST"])
@user_auth_required
def add_crop():
    """Yeni mahsul ekle."""
    try:
        data = request.get_json()
        
        crop = {
            "user_id": request.user_id,
            "farm_id": data.get("farm_id"),
            "field_id": data.get("field_id"),
            "name": data.get("name"),
            "variety": data.get("variety"),
            "planting_date": datetime.fromisoformat(data["planting_date"]) if data.get("planting_date") else datetime.utcnow(),
            "harvest_date": datetime.fromisoformat(data["harvest_date"]) if data.get("harvest_date") else None,
            "area_hectares": data.get("area_hectares", 0),
            "status": data.get("status", "planted"),
            "notes": data.get("notes", ""),
            "created_at": datetime.utcnow(),
        }
        
        result = db.crops.insert_one(crop)
        crop["_id"] = str(result.inserted_id)
        
        return jsonify({"message": "Mahsul eklendi", "crop": crop}), 201
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@crops_management_bp.route("/<crop_id>", methods=["PUT"])
@user_auth_required
def update_crop(crop_id):
    """Mahsul güncelle."""
    try:
        data = request.get_json()
        oid = ObjectId(crop_id)
        
        update_data = {}
        for key in ["name", "variety", "area_hectares", "status", "notes"]:
            if key in data:
                update_data[key] = data[key]
        
        if "harvest_date" in data:
            update_data["harvest_date"] = datetime.fromisoformat(data["harvest_date"])
        
        update_data["updated_at"] = datetime.utcnow()
        
        result = db.crops.update_one(
            {"_id": oid, "user_id": request.user_id},
            {"$set": update_data}
        )
        
        if result.matched_count == 0:
            return jsonify({"error": "Mahsul bulunamadı"}), 404
        
        return jsonify({"message": "Mahsul güncellendi"}), 200
    except (InvalidId, Exception) as e:
        return jsonify({"error": str(e)}), 500


@crops_management_bp.route("/<crop_id>", methods=["DELETE"])
@user_auth_required
def delete_crop(crop_id):
    """Mahsul sil."""
    try:
        oid = ObjectId(crop_id)
        result = db.crops.delete_one({"_id": oid, "user_id": request.user_id})
        
        if result.deleted_count == 0:
            return jsonify({"error": "Mahsul bulunamadı"}), 404
        
        return jsonify({"message": "Mahsul silindi"}), 200
    except (InvalidId, Exception) as e:
        return jsonify({"error": str(e)}), 500


@crops_management_bp.route("/<crop_id>", methods=["GET"])
@user_auth_required
def get_crop(crop_id):
    """Mahsul detaylarını getir."""
    try:
        oid = ObjectId(crop_id)
        crop = db.crops.find_one({"_id": oid, "user_id": request.user_id})
        
        if not crop:
            return jsonify({"error": "Mahsul bulunamadı"}), 404
        
        crop["_id"] = str(crop["_id"])
        if "planting_date" in crop:
            crop["planting_date"] = crop["planting_date"].isoformat()
        if "harvest_date" in crop:
            crop["harvest_date"] = crop["harvest_date"].isoformat()
        
        return jsonify(crop), 200
    except (InvalidId, Exception) as e:
        return jsonify({"error": str(e)}), 500
