"""
Utilities Routes
================
Genel yardımcı endpoint'ler.
(Birleşik: eski helpers.py + routes.py — tek kaynak, blueprint adı/prefix çakışması giderildi.)
"""

from datetime import UTC
from datetime import datetime

from flask import Blueprint
from flask import jsonify
from flask import request
from pymongo.errors import PyMongoError

from app.core.security import user_auth_required
from app.database import db

utilities_bp = Blueprint("utilities", __name__, url_prefix="/api/utilities")


@utilities_bp.route("/health", methods=["GET"])
def health_check():
    """Sağlık kontrolü."""
    return (
        jsonify(
            {
                "status": "ok",
                "timestamp": datetime.now(UTC).replace(tzinfo=None).isoformat(),
            }
        ),
        200,
    )


@utilities_bp.route("/health/detailed", methods=["GET"])
def detailed_health():
    """Detaylı sistem durumu."""
    import psutil

    return jsonify(
        {
            "cpu_percent": psutil.cpu_percent(),
            "memory_percent": psutil.virtual_memory().percent,
            "disk_percent": psutil.disk_usage("/").percent,
            "boot_time": datetime.fromtimestamp(psutil.boot_time()).isoformat(),
        }
    )


@utilities_bp.route("/time", methods=["GET"])
def get_server_time():
    """Sunucu zamanını getir."""
    return (
        jsonify(
            {
                "server_time": datetime.now(UTC).replace(tzinfo=None).isoformat(),
                "timezone": "UTC",
            }
        ),
        200,
    )


@utilities_bp.route("/version", methods=["GET"])
def get_version():
    """API versiyonunu getir."""
    return (
        jsonify(
            {
                "version": "3.0.0",
                "name": "TOPRAK Platform",
                "environment": "production",
            }
        ),
        200,
    )


@utilities_bp.route("/echo", methods=["POST"])
def echo():
    """Test endpoint'i - gelen veriyi geri döndür."""
    data = request.get_json()
    return jsonify(
        {"echo": data, "timestamp": datetime.now(UTC).replace(tzinfo=None).isoformat()}
    )


@utilities_bp.route("/feedback", methods=["POST"])
@user_auth_required
def submit_feedback():
    """Geri bildirim gönder."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not str(data.get("message") or "").strip():
        return jsonify({"error": "message gerekli"}), 400

    try:
        feedback = {
            "user_id": request.user_id,
            "type": data.get("type", "general"),
            "message": data.get("message"),
            "rating": data.get("rating"),
            "timestamp": datetime.now(UTC).replace(tzinfo=None),
        }

        db.feedback.insert_one(feedback)

        return jsonify({"message": "Geri bildirim gönderildi"}), 201
    except (PyMongoError, TypeError, ValueError, AttributeError) as exc:
        return jsonify({"error": str(exc)}), 500


@utilities_bp.route("/notifications/clear", methods=["POST"])
@user_auth_required
def clear_all_notifications():
    """Tüm bildirimleri temizle."""
    try:
        db.notifications.delete_many({"user_id": request.user_id})
        return jsonify({"message": "Tüm bildirimler temizlendi"}), 200
    except PyMongoError as exc:
        return jsonify({"error": str(exc)}), 500
