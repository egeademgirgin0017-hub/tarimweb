"""
Otomasyon Kuralları Servisi
============================
Otomasyon kuralı oluşturma ve yönetimi.
"""

from datetime import UTC
from datetime import datetime

from bson import ObjectId
from bson.errors import InvalidId
from flask import Blueprint
from flask import jsonify
from flask import request
from pymongo.errors import PyMongoError

from app.core.security import user_auth_required
from app.database import db

automation_rules_bp = Blueprint(
    "automation_rules", __name__, url_prefix="/api/automation-rules"
)


@automation_rules_bp.route("", methods=["GET"])
@user_auth_required
def list_rules():
    """Otomasyon kurallarını listele."""
    try:
        rules = list(
            db.automation_rules.find({"user_id": request.user_id}).sort(
                "created_at", -1
            )
        )

        for rule in rules:
            rule["_id"] = str(rule["_id"])
            if "created_at" in rule:
                rule["created_at"] = rule["created_at"].isoformat()

        return jsonify({"rules": rules, "count": len(rules)}), 200
    except (PyMongoError, TypeError, ValueError, AttributeError) as exc:
        return jsonify({"error": str(exc)}), 500


@automation_rules_bp.route("", methods=["POST"])
@user_auth_required
def create_rule():
    """Yeni otomasyon kuralı oluştur."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Geçersiz JSON gövdesi"}), 400
    if not str(data.get("name") or "").strip():
        return jsonify({"error": "name gerekli"}), 400
    condition = data.get("condition", {})
    action = data.get("action", {})
    if not isinstance(condition, dict) or not isinstance(action, dict):
        return jsonify({"error": "condition ve action nesne olmalı"}), 400

    rule = {
        "user_id": request.user_id,
        "name": str(data["name"]).strip(),
        "condition": condition,
        "action": action,
        "enabled": data.get("enabled", True),
        "last_triggered": None,
        "created_at": datetime.now(UTC).replace(tzinfo=None),
    }

    try:
        result = db.automation_rules.insert_one(rule)
        rule["_id"] = str(result.inserted_id)
        return jsonify({"message": "Kural oluşturuldu", "rule": rule}), 201
    except (PyMongoError, TypeError, ValueError, AttributeError) as exc:
        return jsonify({"error": str(exc)}), 500


@automation_rules_bp.route("/<rule_id>", methods=["PUT"])
@user_auth_required
def update_rule(rule_id):
    """Otomasyon kuralını güncelle."""
    try:
        oid = ObjectId(rule_id)
    except (InvalidId, TypeError):
        return jsonify({"error": "Geçersiz kural kimliği"}), 400
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Geçersiz JSON gövdesi"}), 400

    update_data = {}
    for key in ("name", "condition", "action", "enabled"):
        if key in data:
            update_data[key] = data[key]
    if "condition" in update_data and not isinstance(update_data["condition"], dict):
        return jsonify({"error": "condition nesne olmalı"}), 400
    if "action" in update_data and not isinstance(update_data["action"], dict):
        return jsonify({"error": "action nesne olmalı"}), 400
    update_data["updated_at"] = datetime.now(UTC).replace(tzinfo=None)

    try:
        result = db.automation_rules.update_one(
            {"_id": oid, "user_id": request.user_id}, {"$set": update_data}
        )
        if result.matched_count == 0:
            return jsonify({"error": "Kural bulunamadı"}), 404
        return jsonify({"message": "Kural güncellendi"}), 200
    except (PyMongoError, TypeError, ValueError, AttributeError) as exc:
        return jsonify({"error": str(exc)}), 500


@automation_rules_bp.route("/<rule_id>", methods=["DELETE"])
@user_auth_required
def delete_rule(rule_id):
    """Otomasyon kuralını sil."""
    try:
        oid = ObjectId(rule_id)
    except (InvalidId, TypeError):
        return jsonify({"error": "Geçersiz kural kimliği"}), 400
    try:
        result = db.automation_rules.delete_one(
            {"_id": oid, "user_id": request.user_id}
        )
        if result.deleted_count == 0:
            return jsonify({"error": "Kural bulunamadı"}), 404
        return jsonify({"message": "Kural silindi"}), 200
    except (PyMongoError, TypeError, ValueError, AttributeError) as exc:
        return jsonify({"error": str(exc)}), 500


@automation_rules_bp.route("/<rule_id>/toggle", methods=["POST"])
@user_auth_required
def toggle_rule(rule_id):
    """Otomasyon kuralını aç/kapat."""
    try:
        oid = ObjectId(rule_id)
    except (InvalidId, TypeError):
        return jsonify({"error": "Geçersiz kural kimliği"}), 400
    try:
        rule = db.automation_rules.find_one({"_id": oid, "user_id": request.user_id})
        if not rule:
            return jsonify({"error": "Kural bulunamadı"}), 404
        new_enabled = not rule.get("enabled", True)
        db.automation_rules.update_one(
            {"_id": oid},
            {
                "$set": {
                    "enabled": new_enabled,
                    "updated_at": datetime.now(UTC).replace(tzinfo=None),
                }
            },
        )
        return (
            jsonify(
                {
                    "message": f"Kural {'açıldı' if new_enabled else 'kapatıldı'}",
                    "enabled": new_enabled,
                }
            ),
            200,
        )
    except (PyMongoError, TypeError, ValueError, AttributeError) as exc:
        return jsonify({"error": str(exc)}), 500
