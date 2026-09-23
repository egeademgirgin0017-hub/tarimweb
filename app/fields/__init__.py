"""Tarla parseli (field) modülü.

Bir tarlanın altındaki parselleri yönetir: parsellerin adı, büyüklüğü,
ilişkili ürün ve konum bilgisi tutulur.
"""

from datetime import UTC
from datetime import datetime

from flask import Blueprint
from flask import jsonify
from flask import request

from app.core.security import user_auth_required
from app.database import db
from app.schemas import coerce_float
from app.utilities import clean_str
from app.utilities import parse_object_id

fields_bp = Blueprint("fields", __name__, url_prefix="/api/fields")


def _as_json(doc):
    doc = dict(doc)
    doc["_id"] = str(doc["_id"])
    if isinstance(doc.get("created_at"), datetime):
        doc["created_at"] = doc["created_at"].isoformat() + "Z"
    return doc


def _owned_farm(farm_id, user_id):
    oid = parse_object_id(farm_id)
    if oid is None:
        return None
    return db.farms.find_one({"_id": oid, "user_id": user_id})


@fields_bp.route("", methods=["POST"])
@user_auth_required
def create_field():
    """Yeni parsel oluşturur.

    Girdi: farm_id (zorunlu), name (zorunlu), area_hectare, crop_name,
           latitude, longitude, notes
    """
    data = request.get_json(silent=True) or {}
    farm_id = clean_str(data.get("farm_id"))
    name = clean_str(data.get("name"))

    if not farm_id or not name:
        return jsonify({"error": "farm_id ve name zorunludur"}), 400

    farm = _owned_farm(farm_id, request.user_id)
    if not farm:
        return jsonify({"error": "Tarla bulunamadı"}), 404

    doc = {
        "user_id": request.user_id,
        "farm_id": farm_id,
        "farm_name": farm.get("name"),
        "name": name,
        "area_hectare": coerce_float(data, "area_hectare"),
        "crop_name": clean_str(data.get("crop_name")),
        "latitude": coerce_float(data, "latitude"),
        "longitude": coerce_float(data, "longitude"),
        "notes": clean_str(data.get("notes")),
        "created_at": datetime.now(UTC).replace(tzinfo=None),
    }
    result = db.fields.insert_one(doc)
    return (
        jsonify({"message": "Parsel oluşturuldu", "field_id": str(result.inserted_id)}),
        201,
    )


@fields_bp.route("", methods=["GET"])
@user_auth_required
def list_fields():
    """Kullanıcının parsellerini listeler. farm_id ile tarlaya göre filtreler."""
    query = {"user_id": request.user_id}
    farm_id = request.args.get("farm_id")
    if farm_id:
        query["farm_id"] = farm_id

    fields = list(db.fields.find(query).sort("created_at", -1))
    return jsonify({"count": len(fields), "fields": [_as_json(f) for f in fields]}), 200


@fields_bp.route("/<field_id>", methods=["GET"])
@user_auth_required
def get_field(field_id):
    oid = parse_object_id(field_id)
    field = (
        db.fields.find_one({"_id": oid, "user_id": request.user_id}) if oid else None
    )
    if not field:
        return jsonify({"error": "Parsel bulunamadı"}), 404
    return jsonify(_as_json(field)), 200


@fields_bp.route("/<field_id>", methods=["PATCH"])
@user_auth_required
def update_field(field_id):
    oid = parse_object_id(field_id)
    field = (
        db.fields.find_one({"_id": oid, "user_id": request.user_id}) if oid else None
    )
    if not field:
        return jsonify({"error": "Parsel bulunamadı"}), 404

    data = request.get_json(silent=True) or {}
    updates = {}
    for key, coercer, default in (
        ("name", "str", ""),
        ("crop_name", "str", ""),
        ("notes", "str", ""),
        ("area_hectare", "float", None),
        ("latitude", "float", None),
        ("longitude", "float", None),
    ):
        if key not in data:
            continue
        value = data.get(key)
        if coercer == "str":
            updates[key] = clean_str(value, default)
        else:
            updates[key] = coerce_float(data, key, default)

    if updates:
        db.fields.update_one({"_id": oid}, {"$set": updates})
        field.update(updates)

    return jsonify(_as_json(field)), 200


@fields_bp.route("/<field_id>", methods=["DELETE"])
@user_auth_required
def delete_field(field_id):
    oid = parse_object_id(field_id)
    result = (
        db.fields.delete_one({"_id": oid, "user_id": request.user_id}) if oid else None
    )
    if not result or result.deleted_count == 0:
        return jsonify({"error": "Parsel bulunamadı"}), 404
    return jsonify({"message": "Parsel silindi"}), 200
