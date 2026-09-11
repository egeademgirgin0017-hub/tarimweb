"""
Yardımcı Araçlar Servisi
=========================
Genel yardımcı fonksiyonlar.
"""

from datetime import datetime

from flask import Blueprint, jsonify, request

from app.core.security import user_auth_required
from app.database import db

utilities_bp = Blueprint("utilities", __name__, url_prefix="/api/utilities")


@utilities_bp.route("/health", methods=["GET"])
def health_check():
    """Sağlık kontrolü."""
    return jsonify({"status": "ok", "timestamp": datetime.utcnow().isoformat()}), 200


@utilities_bp.route("/time", methods=["GET"])
def get_server_time():
    """Sunucu zamanını getir."""
    return (
        jsonify(
            {
                "server_time": datetime.utcnow().isoformat(),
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


@utilities_bp.route("/feedback", methods=["POST"])
@user_auth_required
def submit_feedback():
    """Geri bildirim gönder."""
    try:
        data = request.get_json()

        feedback = {
            "user_id": request.user_id,
            "type": data.get("type", "general"),
            "message": data.get("message"),
            "rating": data.get("rating"),
            "timestamp": datetime.utcnow(),
        }

        db.feedback.insert_one(feedback)

        return jsonify({"message": "Geri bildirim gönderildi"}), 201
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@utilities_bp.route("/notifications/clear", methods=["POST"])
@user_auth_required
def clear_all_notifications():
    """Tüm bildirimleri temizle."""
    try:
        db.notifications.delete_many({"user_id": request.user_id})
        return jsonify({"message": "Tüm bildirimler temizlendi"}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500
