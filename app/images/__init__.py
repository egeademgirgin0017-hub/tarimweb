"""Görsel (image) modülü.

Tarla/parsel/cihaz fotoğraflarının GridFS üzerinde saklanmasını sağlar.
İstek yükleme, listeleme ve bilgi alma uçlarını içerir.
"""

import io
from datetime import UTC
from datetime import datetime

from flask import Blueprint
from flask import jsonify
from flask import request
from flask import send_file
from gridfs import GridFS
from gridfs import NoFile

from app.core.security import user_auth_required
from app.database import db
from app.database import db_instance
from app.utilities import parse_object_id

images_bp = Blueprint("images", __name__, url_prefix="/api/images")

# GridFS lazy olusturulur: modul import aninda DB baglantisi hazir olmayabilir
# ve `db` (Collections) bir pymongo Database'i degildir.
_fs = None


def _get_fs():
    """GridFS bagimliligini ilk kullanimda olusturur."""
    global _fs
    if _fs is None:
        _fs = GridFS(db_instance.db)
    return _fs


# Yükleme güvenliği: en fazla 10 MB, yalnızca görsel dosyalar
MAX_UPLOAD_BYTES = 10 * 1024 * 1024
ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "webp", "gif"}
ALLOWED_MIME_PREFIX = "image/"


def _as_json(doc, owner=None):
    meta = getattr(doc, "metadata", None) or {}
    out = {
        "image_id": str(doc._id),
        "filename": doc.filename,
        "content_type": doc.content_type,
        "length": doc.length,
        "upload_date": doc.upload_date.isoformat() + "Z",
        "label": meta.get("label"),
    }
    if owner:
        out["owner"] = owner
    return out


@images_bp.route("/upload", methods=["POST"])
@user_auth_required
def upload_image():
    """Bir görsel yükler. multipart/form-data: file (zorunlu), label."""
    file = request.files.get("file")
    if not file or not file.filename:
        return jsonify({"error": "file zorunludur"}), 400

    label = (request.form.get("label") or "").strip()
    filename = file.filename
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext not in ALLOWED_EXTENSIONS:
        return (
            jsonify(
                {
                    "error": "İzin verilen uzantılar: png, jpg, jpeg, webp, gif",
                }
            ),
            400,
        )

    content_type = file.content_type or ""
    if not content_type.startswith(ALLOWED_MIME_PREFIX):
        return jsonify({"error": "Dosya bir görsel değil"}), 400

    # Boyutu GridFS'e yazmadan önce doğrula
    payload = file.read(MAX_UPLOAD_BYTES + 1)
    if len(payload) > MAX_UPLOAD_BYTES:
        return jsonify({"error": "Dosya en fazla 10 MB olabilir"}), 413

    metadata = {
        "user_id": request.user_id,
        "label": label or filename,
        "uploaded_at": datetime.now(UTC).replace(tzinfo=None),
    }

    file_id = _get_fs().put(
        io.BytesIO(payload),
        filename=filename,
        content_type=content_type,
        metadata=metadata,
    )
    return jsonify({"message": "Görsel yüklendi", "image_id": str(file_id)}), 201


@images_bp.route("", methods=["GET"])
@user_auth_required
def list_images():
    """Kullanıcının yüklediği görsellerin bilgilerini listeler."""
    try:
        limit = min(max(int(request.args.get("limit", 50)), 1), 200)
    except (TypeError, ValueError):
        limit = 50

    items = []
    total = db_instance.db["fs.files"].count_documents(
        {"metadata.user_id": request.user_id}
    )

    # db kullanim ornegi: image koleksiyonunde sayac guncelleme
    db.image_stats.update_one(
        {"_id": "total_uploads"},
        {"$inc": {"count": 1}},
        upsert=True,
    )
    for doc in (
        _get_fs()
        .find({"metadata.user_id": request.user_id})
        .sort("upload_date", -1)
        .limit(limit)
    ):
        items.append(_as_json(doc, owner=request.user_id))
    return jsonify({"count": len(items), "total": total, "images": items}), 200


@images_bp.route("/<image_id>", methods=["GET"])
@user_auth_required
def get_image(image_id):
    """Kullanıcının görselini indirir."""
    oid = parse_object_id(image_id)
    if oid is None:
        return jsonify({"error": "Görsel bulunamadı"}), 404
    try:
        doc = _get_fs().get(oid)
    except NoFile:
        return jsonify({"error": "Görsel bulunamadı"}), 404

    meta = doc.metadata or {}
    if meta.get("user_id") != request.user_id:
        return jsonify({"error": "Bu görsele erişim yetkiniz yok"}), 403

    return send_file(
        io.BytesIO(doc.read()),
        mimetype=doc.content_type or "application/octet-stream",
        download_name=doc.filename or "image",
        as_attachment=False,
    )
