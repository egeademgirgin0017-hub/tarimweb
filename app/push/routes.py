"""
TOPRAK - Push Notification Routes (Optimized)
Push notification abonelik ve gönderme endpoint'leri.
"""
from flask import Blueprint, request, jsonify, g, current_app
from bson import ObjectId
from datetime import datetime, UTC
from app.database import db
from app.core.auth import token_required
from app import limiter

push_bp = Blueprint("push", __name__, url_prefix="/api/push")


@push_bp.route("/subscribe", methods=["POST"])
@token_required
@limiter.limit("10 per minute")
def subscribe():
    """Push notification aboneliği oluştur.

    Hem duz payload ({endpoint, keys}) hem de ic ice
    ({subscription: {endpoint, keys}}) formatini kabul eder.
    """
    user = g.current_user
    data = request.get_json(silent=True) or {}
    if isinstance(data.get("subscription"), dict):
        data = data["subscription"]
    
    if not data or not data.get("endpoint"):
        return jsonify({"error": "endpoint gerekli"}), 400
    
    subscription = {
        "user_id": ObjectId(user["_id"]),
        "endpoint": data["endpoint"],
        "keys": data.get("keys", {}),
        "created_at": datetime.now(UTC).replace(tzinfo=None),
    }
    
    # Varsa güncelle, yoksa ekle
    db.push_subscriptions.update_one(
        {"endpoint": data["endpoint"]},
        {"$set": subscription},
        upsert=True
    )
    
    return jsonify({"message": "Abonelik oluşturuldu"}), 201


@push_bp.route("/unsubscribe", methods=["POST"])
@token_required
@limiter.limit("10 per minute")
def unsubscribe():
    """Push notification aboneliğini iptal et."""
    user = g.current_user
    data = request.get_json()
    
    if not data or not data.get("endpoint"):
        return jsonify({"error": "endpoint gerekli"}), 400
    
    db.push_subscriptions.delete_one({
        "user_id": ObjectId(user["_id"]),
        "endpoint": data["endpoint"]
    })
    
    return jsonify({"message": "Abonelik iptal edildi"})


@push_bp.route("/vapid-public-key", methods=["GET"])
@token_required
@limiter.limit("30 per minute")
def get_vapid_public_key():
    """VAPID public key döndür (kimlik doğrulamalı)."""
    public_key = current_app.config.get("VAPID_PUBLIC_KEY", "")
    return jsonify({"publicKey": public_key})


@push_bp.route("/test", methods=["POST"])
@token_required
@limiter.limit("5 per minute")
def send_test_push():
    """Kullaniciya test bildirimi gonder (WebSocket broadcast)."""
    user = g.current_user
    data = request.get_json(silent=True) or {}

    title = data.get("title") or "TOPRAK Test Bildirimi"
    message = data.get("message") or data.get("body") or "Bu bir test bildirimidir."

    notification = {
        "title": title,
        "message": message,
        "type": "test",
        "created_at": datetime.now(UTC).replace(tzinfo=None).isoformat(),
    }
    try:
        from app.services.websocket import broadcast_notification
        broadcast_notification(str(user["_id"]), notification)
    except Exception:
        current_app.logger.exception("Test bildirimi gonderilemedi")

    return jsonify({"message": "Test bildirimi gonderildi", "notification": notification})


@push_bp.route("/send", methods=["POST"])
@token_required
@limiter.limit("5 per minute")
def send_push():
    """Push notification gönder (admin/test için)."""
    user = g.current_user
    data = request.get_json()
    
    if not data or not data.get("title") or not data.get("body"):
        return jsonify({"error": "title ve body gerekli"}), 400
    
    # Kullanıcının aboneliklerini bul
    subscriptions = list(db.push_subscriptions.find({
        "user_id": ObjectId(user["_id"])
    }))
    
    if not subscriptions:
        return jsonify({"error": "Abonelik bulunamadı"}), 404
    
    # Push gönder
    sent_count = 0
    for sub in subscriptions:
        try:
            from pywebpush import webpush, WebPushException
            
            webpush(
                subscription_info={
                    "endpoint": sub["endpoint"],
                    "keys": sub.get("keys", {})
                },
                data=data.get("body"),
                vapid_private_key=current_app.config.get("VAPID_PRIVATE_KEY", ""),
                vapid_claims={
                    "sub": current_app.config.get("VAPID_SUBJECT", "mailto:info@toprak.example")
                }
            )
            sent_count += 1
        except Exception as e:
            current_app.logger.error("Push gönderme hatası: %s", str(e))
    
    return jsonify({"message": f"{sent_count} bildirim gönderildi"})
