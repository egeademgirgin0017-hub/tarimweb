from flask import Blueprint, request, jsonify, g
from app.services.push_service import PushService
from app.core.auth import token_required

notifications_bp = Blueprint("notifications", __name__, url_prefix="/api/notifications")


@notifications_bp.route("/subscribe", methods=["POST"])
@token_required
def subscribe():
    """Push bildirim aboneliği"""
    user = g.current_user
    data = request.get_json()

    result = PushService.register_subscription(
        user_id=str(user["_id"]),
        subscription=data.get("subscription", {})
    )

    return jsonify(result)


@notifications_bp.route("/unsubscribe", methods=["POST"])
@token_required
def unsubscribe():
    """Aboneliği iptal et"""
    data = request.get_json()
    result = PushService.deactivate_subscription(data.get("endpoint"))
    return jsonify(result)


@notifications_bp.route("/", methods=["GET"])
@token_required
def get_notifications():
    """Kullanıcı bildirimlerini getir"""
    user = g.current_user
    limit = request.args.get("limit", 50, type=int)

    notifications = PushService.get_user_notifications(
        user_id=str(user["_id"]),
        limit=limit
    )

    return jsonify(notifications)


@notifications_bp.route("/unread/count", methods=["GET"])
@token_required
def unread_count():
    """Okunmamış bildirim sayısı"""
    user = g.current_user
    count = PushService.get_unread_count(str(user["_id"]))
    return jsonify({"unread_count": count})


@notifications_bp.route("/<notification_id>/read", methods=["PUT"])
@token_required
def mark_read(notification_id):
    """Bildirimi okundu olarak işaretle"""
    result = PushService.mark_as_read(notification_id)
    return jsonify(result)


@notifications_bp.route("/send", methods=["POST"])
@token_required
def send_notification():
    """Bildirim gönder (admin/test)"""
    user = g.current_user
    data = request.get_json()

    result = PushService.send_notification(
        user_id=str(user["_id"]),
        template_name=data.get("template"),
        data=data.get("data", {})
    )

    return jsonify(result)