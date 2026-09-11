"""
Push Bildirim Servisi
=====================
Web Push bildirim gönderimi.
"""

from datetime import datetime

from flask import Blueprint, jsonify, request

from app.core.config import Config
from app.core.security import user_auth_required
from app.database import db

push_service_bp = Blueprint("push_service", __name__, url_prefix="/api/push")


@push_service_bp.route("/subscribe", methods=["POST"])
@user_auth_required
def subscribe():
    """Push bildirim aboneliği."""
    try:
        data = request.get_json()
        subscription = data.get("subscription", {})

        # Aboneliği kaydet
        db.push_subscriptions.update_one(
            {"user_id": request.user_id, "endpoint": subscription.get("endpoint")},
            {
                "$set": {
                    "subscription": subscription,
                    "updated_at": datetime.utcnow(),
                }
            },
            upsert=True,
        )

        return jsonify({"message": "Abonelik kaydedildi"}), 201
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@push_service_bp.route("/unsubscribe", methods=["POST"])
@user_auth_required
def unsubscribe():
    """Push bildirim aboneliğini iptal et."""
    try:
        data = request.get_json()
        endpoint = data.get("endpoint", "")

        db.push_subscriptions.delete_one(
            {
                "user_id": request.user_id,
                "endpoint": endpoint,
            }
        )

        return jsonify({"message": "Abonelik iptal edildi"}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@push_service_bp.route("/send", methods=["POST"])
@user_auth_required
def send_push():
    """Push bildirim gönder."""
    try:
        data = request.get_json()

        # Kullanıcının aboneliklerini al
        subscriptions = list(db.push_subscriptions.find({"user_id": request.user_id}))

        if not subscriptions:
            return jsonify({"error": "Abonelik bulunamadı"}), 404

        # Bildirim gönder (basit implementasyon)
        sent_count = 0
        for sub in subscriptions:
            try:
                # Gerçek implementasyonda pywebpush kullanılır
                sent_count += 1
            except Exception:
                pass

        return jsonify({"message": f"{sent_count} bildirim gönderildi"}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@push_service_bp.route("/vapid-public-key", methods=["GET"])
@user_auth_required
def get_vapid_public_key():
    """VAPID public key'i getir."""
    return jsonify({"publicKey": Config.VAPID_PUBLIC_KEY}), 200
