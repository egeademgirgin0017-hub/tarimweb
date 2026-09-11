"""
Tarla Yönetim Sistemi
=====================
Tarla ekleme, listeleme, güncelleme, silme.
"""

from flask import Blueprint, jsonify, request
from app.core.security import user_auth_required
from app.database import db
from datetime import datetime
from bson import ObjectId
from bson.errors import InvalidId

fields_management_bp = Blueprint("fields_management", __name__, url_prefix="/api/fields-management")


@fields_management_bp.route("", methods=["GET"])
@user_auth_required
def list_fields():
    """Kullanıcı tarlalarını listele."""
    try:
        user_id = request.user_id
        farm_id = request.args.get("farm_id")
        
        query = {"user_id": user_id}
        if farm_id:
            query["farm_id"] = farm_id
        
        fields = list(db.fields.find(query).sort("created_at", -1))
        
        for field in fields:
            field["_id"] = str(field["_id"])
            if "created_at" in field:
                field["created_at"] = field["created_at"].isoformat()
        
        return jsonify({"fields": fields, "count": len(fields)}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@fields_management_bp.route("", methods=["POST"])
@user_auth_required
def add_field():
    """Yeni tarla ekle."""
    try:
        data = request.get_json()
        
        field = {
            "user_id": request.user_id,
            "farm_id": data.get("farm_id"),
            "name": data.get("name"),
            "area_hectares": data.get("area_hectares", 0),
            "soil_type": data.get("soil_type", "unknown"),
            "location": data.get("location", {}),
            "device_id": data.get("device_id"),
            "notes": data.get("notes", ""),
            "created_at": datetime.utcnow(),
        }
        
        result = db.fields.insert_one(field)
        field["_id"] = str(result.inserted_id)
        
        return jsonify({"message": "Tarla eklendi", "field": field}), 201
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@fields_management_bp.route("/<field_id>", methods=["PUT"])
@user_auth_required
def update_field(field_id):
    """Tarla güncelle."""
    try:
        data = request.get_json()
        oid = ObjectId(field_id)
        
        update_data = {}
        for key in ["name", "area_hectares", "soil_type", "location", "device_id", "notes"]:
            if key in data:
                update_data[key] = data[key]
        
        update_data["updated_at"] = datetime.utcnow()
        
        result = db.fields.update_one(
            {"_id": oid, "user_id": request.user_id},
            {"$set": update_data}
        )
        
        if result.matched_count == 0:
            return jsonify({"error": "Tarla bulunamadı"}), 404
        
        return jsonify({"message": "Tarla güncellendi"}), 200
    except (InvalidId, Exception) as e:
        return jsonify({"error": str(e)}), 500


@fields_management_bp.route("/<field_id>", methods=["DELETE"])
@user_auth_required
def delete_field(field_id):
    """Tarla sil."""
    try:
        oid = ObjectId(field_id)
        result = db.fields.delete_one({"_id": oid, "user_id": request.user_id})
        
        if result.deleted_count == 0:
            return jsonify({"error": "Tarla bulunamadı"}), 404
        
        return jsonify({"message": "Tarla silindi"}), 200
    except (InvalidId, Exception) as e:
        return jsonify({"error": str(e)}), 500


@fields_management_bp.route("/<field_id>", methods=["GET"])
@user_auth_required
def get_field(field_id):
    """Tarla detaylarını getir."""
    try:
        oid = ObjectId(field_id)
        field = db.fields.find_one({"_id": oid, "user_id": request.user_id})
        
        if not field:
            return jsonify({"error": "Tarla bulunamadı"}), 404
        
        field["_id"] = str(field["_id"])
        if "created_at" in field:
            field["created_at"] = field["created_at"].isoformat()
        
        return jsonify(field), 200
    except (InvalidId, Exception) as e:
        return jsonify({"error": str(e)}), 500
