"""Push Notification modunu.

Tarayici bildirimleri icin gerekli API endpoint'leri ve
service worker entegrasyonunu saglar.
"""
from flask import Blueprint, request, jsonify, current_app
from app.core.security import user_auth_required
from app.database import db
from datetime import UTC, datetime

push_bp = Blueprint("push", __name__, url_prefix="/api/push")


@push_bp.route("/subscribe", methods=["POST"])
@user_auth_required
def subscribe():
    """Push bildirim aboneligini kaydet."""
    data = request.get_json(silent=True) or {}
    subscription = data.get("subscription")
    
    if not subscription:
        return jsonify({"error": "subscription gerekli"}), 400
    
    # Aboneligi kaydet
    db.push_subscriptions.update_one(
        {"user_id": request.user_id, "endpoint": subscription.get("endpoint")},
        {"$set": {
            "user_id": request.user_id,
            "endpoint": subscription.get("endpoint"),
            "keys": subscription.get("keys", {}),
            "created_at": datetime.now(UTC).replace(tzinfo=None),
        }},
        upsert=True,
    )
    
    return jsonify({"message": "Abonelik kaydedildi"}), 201


@push_bp.route("/unsubscribe", methods=["POST"])
@user_auth_required
def unsubscribe():
    """Push bildirim aboneligini kaldir."""
    data = request.get_json(silent=True) or {}
    endpoint = data.get("endpoint")
    
    if not endpoint:
        return jsonify({"error": "endpoint gerekli"}), 400
    
    db.push_subscriptions.delete_one({
        "user_id": request.user_id,
        "endpoint": endpoint,
    })
    
    return jsonify({"message": "Abonelik kaldirildi"}), 200


@push_bp.route("/vapid-public-key", methods=["GET"])
@user_auth_required
def vapid_public_key():
    """VAPID public key'i dondur."""
    public_key = current_app.config.get("VAPID_PUBLIC_KEY", "")
    return jsonify({"publicKey": public_key}), 200


@push_bp.route("/test", methods=["POST"])
@user_auth_required
def test_notification():
    """Test bildirimi gonder."""
    data = request.get_json(silent=True) or {}
    title = data.get("title", "TOPRAK Test") or "TOPRAK Test"
    message = data.get("message", "Bu bir test bildirimidir.") or "Bu bir test bildirimidir."
    
    # WebSocket ile bildirim gonder
    try:
        from app.services.websocket import broadcast_notification
        broadcast_notification(request.user_id, {
            "type": "test",
            "title": title,
            "message": message,
            "severity": "info",
            "created_at": datetime.now().isoformat(),
        })
    except Exception as exc:
        return jsonify({"error": f"Bildirim gonderilemedi: {str(exc)}"}), 500
    
    return jsonify({"message": "Test bildirimi gonderildi"}), 200
