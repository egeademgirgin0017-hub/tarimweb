"""
TOPRAK - Images Routes (Optimized)
Görsel yükleme ve yönetim endpoint'leri.
"""

import os
import uuid
from flask import Blueprint, request, jsonify, g, current_app
from bson import ObjectId
from datetime import datetime, UTC
from werkzeug.utils import secure_filename
from app.database import db
from app.core.auth import token_required
from app import limiter

images_bp = Blueprint("images", __name__, url_prefix="/api/images")

ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "gif", "webp"}
MAX_FILE_SIZE = 10 * 1024 * 1024  # 10 MB


def allowed_file(filename):
    """Dosya uzantısını kontrol et."""
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


@images_bp.route("/upload", methods=["POST"])
@token_required
@limiter.limit("10 per minute")
def upload_image():
    """Görsel yükle."""
    user = g.current_user

    if "file" not in request.files:
        return jsonify({"error": "Dosya gerekli"}), 400

    file = request.files["file"]

    if file.filename == "":
        return jsonify({"error": "Dosya seçilmedi"}), 400

    if not allowed_file(file.filename):
        return jsonify({"error": "Geçersiz dosya türü"}), 400

    # Dosya boyutunu kontrol et
    file.seek(0, os.SEEK_END)
    file_size = file.tell()
    file.seek(0)

    if file_size > MAX_FILE_SIZE:
        return jsonify({"error": "Dosya boyutu 10MB'dan büyük olamaz"}), 400

    # Güvenli dosya adı oluştur
    ext = file.filename.rsplit(".", 1)[1].lower()
    filename = f"{uuid.uuid4().hex}.{ext}"

    # Kaydet
    upload_dir = os.path.join(
        current_app.root_path, "..", "frontend", "static", "uploads"
    )
    os.makedirs(upload_dir, exist_ok=True)

    file_path = os.path.join(upload_dir, filename)
    file.save(file_path)

    # Veritabanına kayit
    image_record = {
        "filename": filename,
        "original_name": secure_filename(file.filename),
        "owner_id": ObjectId(user["_id"]),
        "size": file_size,
        "uploaded_at": datetime.now(UTC).replace(tzinfo=None),
    }

    result = db.images.insert_one(image_record)

    return (
        jsonify(
            {
                "message": "Görsel yüklendi",
                "image_id": str(result.inserted_id),
                "filename": filename,
            }
        ),
        201,
    )


@images_bp.route("", methods=["GET"])
@token_required
@limiter.limit("30 per minute")
def get_images():
    """Kullanıcının görsellerini listele."""
    user = g.current_user

    images = list(
        db.images.find({"owner_id": ObjectId(user["_id"])})
        .sort("uploaded_at", -1)
        .limit(50)
    )

    for img in images:
        img["_id"] = str(img["_id"])

    return jsonify(images)


@images_bp.route("/<image_id>", methods=["DELETE"])
@token_required
@limiter.limit("10 per minute")
def delete_image(image_id):
    """Görsel sil."""
    user = g.current_user

    image = db.images.find_one(
        {"_id": ObjectId(image_id), "owner_id": ObjectId(user["_id"])}
    )

    if not image:
        return jsonify({"error": "Görsel bulunamadı"}), 404

    # Dosyayı sil
    upload_dir = os.path.join(
        current_app.root_path, "..", "frontend", "static", "uploads"
    )
    file_path = os.path.join(upload_dir, image["filename"])

    if os.path.exists(file_path):
        os.remove(file_path)

    db.images.delete_one({"_id": ObjectId(image_id)})

    return jsonify({"message": "Görsel silindi"})
