"""
Görsel Yönetim Sistemi
=======================
Görsel yükleme, listeleme, silme.
"""

from flask import Blueprint, jsonify, request, send_from_directory
from app.core.security import user_auth_required
from app.database import db
from datetime import datetime
from bson import ObjectId
import os
import uuid

images_bp = Blueprint("images", __name__, url_prefix="/api/images")

UPLOAD_DIR = "uploads"
ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "gif", "webp"}


def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


@images_bp.route("/upload", methods=["POST"])
@user_auth_required
def upload_image():
    """Görsel yükle."""
    try:
        if "file" not in request.files:
            return jsonify({"error": "Dosya bulunamadı"}), 400
        
        file = request.files["file"]
        if file.filename == "":
            return jsonify({"error": "Dosya seçilmedi"}), 400
        
        if not allowed_file(file.filename):
            return jsonify({"error": "Geçersiz dosya türü"}), 400
        
        # Benzersiz dosya adı oluştur
        ext = file.filename.rsplit(".", 1)[1].lower()
        filename = f"{uuid.uuid4().hex}.{ext}"
        
        # Kaydet
        os.makedirs(UPLOAD_DIR, exist_ok=True)
        file.save(os.path.join(UPLOAD_DIR, filename))
        
        # Veritabanına kaydet
        image_record = {
            "user_id": request.user_id,
            "filename": filename,
            "original_name": file.filename,
            "type": request.form.get("type", "general"),
            "created_at": datetime.utcnow(),
        }
        
        result = db.images.insert_one(image_record)
        image_record["_id"] = str(result.inserted_id)
        
        return jsonify({"message": "Görsel yüklendi", "image": image_record}), 201
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@images_bp.route("", methods=["GET"])
@user_auth_required
def list_images():
    """Kullanıcı görsellerini listele."""
    try:
        images = list(db.images.find({"user_id": request.user_id}).sort("created_at", -1))
        
        for img in images:
            img["_id"] = str(img["_id"])
            if "created_at" in img:
                img["created_at"] = img["created_at"].isoformat()
        
        return jsonify({"images": images, "count": len(images)}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@images_bp.route("/<image_id>", methods=["DELETE"])
@user_auth_required
def delete_image(image_id):
    """Görsel sil."""
    try:
        oid = ObjectId(image_id)
        image = db.images.find_one({"_id": oid, "user_id": request.user_id})
        
        if not image:
            return jsonify({"error": "Görsel bulunamadı"}), 404
        
        # Dosyayı sil
        try:
            os.remove(os.path.join(UPLOAD_DIR, image["filename"]))
        except OSError:
            pass
        
        # Veritabanından sil
        db.images.delete_one({"_id": oid})
        
        return jsonify({"message": "Görsel silindi"}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500
