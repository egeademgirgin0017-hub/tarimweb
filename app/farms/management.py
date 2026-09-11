"""
Çiftlik Yönetim Sistemi
========================
Çiftlik ekleme, listeleme, güncelleme, silme.
"""

from flask import Blueprint, jsonify, request
from app.core.security import user_auth_required
from app.database import db
from datetime import datetime
from bson import ObjectId
from bson.errors import InvalidId

farms_management_bp = Blueprint("farms_management", __name__, url_prefix="/api/farms-management")


@farms_management_bp.route("", methods=["GET"])
@user_auth_required
def list_farms():
    """Kullanıcı çiftliklerini listele."""
    try:
        user_id = request.user_id
        farms = list(db.farms.find({"user_id": user_id}).sort("created_at", -1))
        
        for farm in farms:
            farm["_id"] = str(farm["_id"])
            if "created_at" in farm:
                farm["created_at"] = farm["created_at"].isoformat()
        
        return jsonify({"farms": farms, "count": len(farms)}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@farms_management_bp.route("", methods=["POST"])
@user_auth_required
def add_farm():
    """Yeni çiftlik ekle."""
    try:
        data = request.get_json()
        
        farm = {
            "user_id": request.user_id,
            "name": data.get("name"),
            "location": data.get("location", {}),
            "total_area_hectares": data.get("total_area_hectares", 0),
            "notes": data.get("notes", ""),
            "created_at": datetime.utcnow(),
        }
        
        result = db.farms.insert_one(farm)
        farm["_id"] = str(result.inserted_id)
        
        return jsonify({"message": "Çiftlik eklendi", "farm": farm}), 201
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@farms_management_bp.route("/<farm_id>", methods=["PUT"])
@user_auth_required
def update_farm(farm_id):
    """Çiftlik güncelle."""
    try:
        data = request.get_json()
        oid = ObjectId(farm_id)
        
        update_data = {}
        for key in ["name", "location", "total_area_hectares", "notes"]:
            if key in data:
                update_data[key] = data[key]
        
        update_data["updated_at"] = datetime.utcnow()
        
        result = db.farms.update_one(
            {"_id": oid, "user_id": request.user_id},
            {"$set": update_data}
        )
        
        if result.matched_count == 0:
            return jsonify({"error": "Çiftlik bulunamadı"}), 404
        
        return jsonify({"message": "Çiftlik güncellendi"}), 200
    except (InvalidId, Exception) as e:
        return jsonify({"error": str(e)}), 500


@farms_management_bp.route("/<farm_id>", methods=["DELETE"])
@user_auth_required
def delete_farm(farm_id):
    """Çiftlik sil."""
    try:
        oid = ObjectId(farm_id)
        result = db.farms.delete_one({"_id": oid, "user_id": request.user_id})
        
        if result.deleted_count == 0:
            return jsonify({"error": "Çiftlik bulunamadı"}), 404
        
        return jsonify({"message": "Çiftlik silindi"}), 200
    except (InvalidId, Exception) as e:
        return jsonify({"error": str(e)}), 500


@farms_management_bp.route("/<farm_id>", methods=["GET"])
@user_auth_required
def get_farm(farm_id):
    """Çiftlik detaylarını getir."""
    try:
        oid = ObjectId(farm_id)
        farm = db.farms.find_one({"_id": oid, "user_id": request.user_id})
        
        if not farm:
            return jsonify({"error": "Çiftlik bulunamadı"}), 404
        
        farm["_id"] = str(farm["_id"])
        if "created_at" in farm:
            farm["created_at"] = farm["created_at"].isoformat()
        
        return jsonify(farm), 200
    except (InvalidId, Exception) as e:
        return jsonify({"error": str(e)}), 500
