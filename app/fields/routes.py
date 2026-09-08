"""
TOPRAK - Fields Routes (Optimized)
Alan/tarla yönetimi endpoint'leri.
"""
from flask import Blueprint, request, jsonify, g
from bson import ObjectId
from datetime import datetime, UTC
from app.database import db
from app.core.auth import token_required
from app import limiter
from app.services.cache import cache

fields_bp = Blueprint("fields", __name__, url_prefix="/api/fields")


@fields_bp.route("", methods=["GET"])
@token_required
@limiter.limit("60 per minute")
def get_fields():
    """Alanları listele."""
    user = g.current_user
    
    page = request.args.get("page", 1, type=int)
    per_page = min(request.args.get("per_page", 20, type=int), 100)
    farm_id = request.args.get("farm_id")
    
    query = {"owner_id": ObjectId(user["_id"])}
    if farm_id:
        query["farm_id"] = ObjectId(farm_id)
    
    total = db.fields.count_documents(query)
    fields = list(
        db.fields.find(query)
        .sort("created_at", -1)
        .skip((page - 1) * per_page)
        .limit(per_page)
    )
    
    for field in fields:
        field["_id"] = str(field["_id"])
        field["crop_count"] = db.crops.count_documents({"field_id": ObjectId(field["_id"])})
    
    return jsonify({
        "fields": fields,
        "pagination": {
            "page": page,
            "per_page": per_page,
            "total": total,
            "pages": (total + per_page - 1) // per_page
        }
    })


@fields_bp.route("/<field_id>", methods=["GET"])
@token_required
@limiter.limit("120 per minute")
def get_field(field_id):
    """Tek alan detayı."""
    user = g.current_user
    
    try:
        field = db.fields.find_one({
            "_id": ObjectId(field_id),
            "owner_id": ObjectId(user["_id"])
        })
    except Exception:
        return jsonify({"error": "Geçersiz alan ID"}), 400
    
    if not field:
        return jsonify({"error": "Alan bulunamadı"}), 404
    
    field["_id"] = str(field["_id"])
    field["crops"] = list(db.crops.find({"field_id": ObjectId(field_id)}))
    for crop in field["crops"]:
        crop["_id"] = str(crop["_id"])
    
    return jsonify(field)


@fields_bp.route("", methods=["POST"])
@token_required
@limiter.limit("10 per minute")
def create_field():
    """Yeni alan oluştur."""
    user = g.current_user
    data = request.get_json()
    
    if not data or not data.get("name") or not data.get("farm_id"):
        return jsonify({"error": "name ve farm_id gerekli"}), 400
    
    field = {
        "name": data["name"].strip(),
        "farm_id": ObjectId(data["farm_id"]),
        "owner_id": ObjectId(user["_id"]),
        "area_hectare": data.get("area_hectare"),
        "location": data.get("location", {}),
        "soil_type": data.get("soil_type"),
        "description": data.get("description", ""),
        "created_at": datetime.now(UTC).replace(tzinfo=None),
        "updated_at": datetime.now(UTC).replace(tzinfo=None),
    }
    
    result = db.fields.insert_one(field)
    field["_id"] = str(result.inserted_id)
    
    cache.delete_pattern("fields:*")
    return jsonify(field), 201


@fields_bp.route("/<field_id>", methods=["PUT"])
@token_required
@limiter.limit("20 per minute")
def update_field(field_id):
    """Alan güncelle."""
    user = g.current_user
    data = request.get_json()
    
    if not data:
        return jsonify({"error": "Güncellenecek veri gerekli"}), 400
    
    update_fields = {}
    allowed_fields = ["name", "area_hectare", "location", "soil_type", "description"]
    
    for field in allowed_fields:
        if field in data:
            update_fields[field] = data[field]
    
    if not update_fields:
        return jsonify({"error": "Geçersiz alanlar"}), 400
    
    update_fields["updated_at"] = datetime.now(UTC).replace(tzinfo=None)
    
    result = db.fields.update_one(
        {"_id": ObjectId(field_id), "owner_id": ObjectId(user["_id"])},
        {"$set": update_fields}
    )
    
    if result.matched_count == 0:
        return jsonify({"error": "Alan bulunamadı"}), 404
    
    cache.delete_pattern("fields:*")
    return jsonify({"message": "Alan güncellendi"})


@fields_bp.route("/<field_id>", methods=["DELETE"])
@token_required
@limiter.limit("5 per minute")
def delete_field(field_id):
    """Alan sil."""
    user = g.current_user
    
    result = db.fields.delete_one({
        "_id": ObjectId(field_id),
        "owner_id": ObjectId(user["_id"])
    })
    
    if result.deleted_count == 0:
        return jsonify({"error": "Alan bulunamadı"}), 404
    
    db.crops.delete_many({"field_id": ObjectId(field_id)})
    
    cache.delete_pattern("fields:*")
    cache.delete_pattern("crops:*")
    return jsonify({"message": "Alan ve ilişkili ekinler silindi"})
