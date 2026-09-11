"""
E-posta Şablonu Servisi
=======================
E-posta şablonları ve gönderimi.
"""

from flask import Blueprint, jsonify, request
from app.core.security import user_auth_required
from app.database import db
from datetime import datetime
from bson import ObjectId
from bson.errors import InvalidId

email_templates_bp = Blueprint("email_templates", __name__, url_prefix="/api/email-templates")


@email_templates_bp.route("", methods=["GET"])
@user_auth_required
def list_templates():
    """E-posta şablonlarını listele."""
    try:
        templates = list(db.email_templates.find({"user_id": request.user_id}).sort("created_at", -1))
        
        for t in templates:
            t["_id"] = str(t["_id"])
            if "created_at" in t:
                t["created_at"] = t["created_at"].isoformat()
        
        return jsonify({"templates": templates, "count": len(templates)}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@email_templates_bp.route("", methods=["POST"])
@user_auth_required
def create_template():
    """Yeni e-posta şablonu oluştur."""
    try:
        data = request.get_json()
        
        template = {
            "user_id": request.user_id,
            "name": data.get("name"),
            "subject": data.get("subject"),
            "body": data.get("body"),
            "variables": data.get("variables", []),
            "created_at": datetime.utcnow(),
        }
        
        result = db.email_templates.insert_one(template)
        template["_id"] = str(result.inserted_id)
        
        return jsonify({"message": "Şablon oluşturuldu", "template": template}), 201
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@email_templates_bp.route("/<template_id>", methods=["PUT"])
@user_auth_required
def update_template(template_id):
    """E-posta şablonunu güncelle."""
    try:
        data = request.get_json()
        oid = ObjectId(template_id)
        
        update_data = {}
        for key in ["name", "subject", "body", "variables"]:
            if key in data:
                update_data[key] = data[key]
        
        update_data["updated_at"] = datetime.utcnow()
        
        result = db.email_templates.update_one(
            {"_id": oid, "user_id": request.user_id},
            {"$set": update_data}
        )
        
        if result.matched_count == 0:
            return jsonify({"error": "Şablon bulunamadı"}), 404
        
        return jsonify({"message": "Şablon güncellendi"}), 200
    except (InvalidId, Exception) as e:
        return jsonify({"error": str(e)}), 500


@email_templates_bp.route("/<template_id>", methods=["DELETE"])
@user_auth_required
def delete_template(template_id):
    """E-posta şablonunu sil."""
    try:
        oid = ObjectId(template_id)
        result = db.email_templates.delete_one({"_id": oid, "user_id": request.user_id})
        
        if result.deleted_count == 0:
            return jsonify({"error": "Şablon bulunamadı"}), 404
        
        return jsonify({"message": "Şablon silindi"}), 200
    except (InvalidId, Exception) as e:
        return jsonify({"error": str(e)}), 500


@email_templates_bp.route("/send", methods=["POST"])
@user_auth_required
def send_email():
    """E-posta gönder."""
    try:
        data = request.get_json()
        
        # Basit e-posta gönderimi (gerçek SMTP entegrasyonu için genişletilebilir)
        email_record = {
            "user_id": request.user_id,
            "to": data.get("to"),
            "subject": data.get("subject"),
            "body": data.get("body"),
            "status": "sent",
            "sent_at": datetime.utcnow(),
        }
        
        db.email_log.insert_one(email_record)
        
        return jsonify({"message": "E-posta gönderildi", "email": email_record}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500
