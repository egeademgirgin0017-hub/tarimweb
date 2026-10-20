"""
Bildirim Merkezi API
====================

Şablon tabanlı bildirim gönderme ve kuyruk yönetimi uçları.
"""

import logging

from flask import Blueprint
from flask import jsonify
from flask import request

from ai.services.notification_center import notification_center
from app import limiter
from app.core.auth import token_required

logger = logging.getLogger(__name__)

notifications_bp = Blueprint(
    "ai_notifications", __name__, url_prefix="/api/ai/notifications"
)


@notifications_bp.route("/send", methods=["POST"])
@token_required
@limiter.limit("30 per minute")
def send_notification():
    """
    Şablon tabanlı bildirim gönderir.

    Gövde örneği:
        {
            "template_id": "irrigation_alert",
            "to": "iftah@ciftlik.com",
            "channel": "email",
            "priority": "normal",
            "context": {
                "owner": "İftah",
                "device_id": "D1",
                "minutes": 30,
                "reason": "Toprak nemi çok düşük",
                "confidence": 0.85
            }
        }
    """
    data = request.get_json(silent=True) or {}

    template_id = data.get("template_id")
    to = data.get("to")
    channel = data.get("channel", "email")
    priority = data.get("priority", "normal")
    context = data.get("context") or {}

    if not template_id or not to:
        return jsonify({"error": "'template_id' ve 'to' zorunludur"}), 400

    if channel not in ("email", "sms"):
        return jsonify({"error": "channel 'email' veya 'sms' olmalıdır"}), 400

    if priority not in ("low", "normal", "high"):
        return jsonify({"error": "priority 'low', 'normal' veya 'high' olmalıdır"}), 400

    try:
        result = notification_center.send(
            template_id=template_id,
            to=to,
            context=context,
            channel=channel,
            priority=priority,
        )
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    except Exception as exc:  # noqa: BLE001 - güvenli yanıt dönmek için
        logger.exception("Bildirim gönderim hatasi: %s", exc)
        return jsonify({"error": "Bildirim gönderilemedi"}), 500

    return jsonify({"status": "ok", "notification": result}), 201


@notifications_bp.route("/queue", methods=["GET"])
@token_required
@limiter.limit("30 per minute")
def get_queue():
    """Kuyruk durumunu döner."""
    return (
        jsonify({"status": "ok", "queue": notification_center.get_queue_status()}),
        200,
    )


@notifications_bp.route("/queue/process", methods=["POST"])
@token_required
@limiter.limit("10 per minute")
def process_queue():
    """Bekleyen kuyruktaki tüm bildirimleri göndermeye çalışır."""
    result = notification_center.process_queue()
    return jsonify({"status": "ok", "result": result}), 200


@notifications_bp.route("/history", methods=["GET"])
@token_required
@limiter.limit("30 per minute")
def get_history():
    """Gönderim geçmişini döner."""
    limit = request.args.get("limit", default=50, type=int)
    return (
        jsonify(
            {
                "status": "ok",
                "history": notification_center.get_sent_history(limit=limit),
            }
        ),
        200,
    )


@notifications_bp.route("/templates", methods=["GET"])
@token_required
@limiter.limit("30 per minute")
def list_templates():
    """Kayıtlı bildirim şablonlarını döner."""
    templates = {}
    for tid, tpl in notification_center.templates.items():
        templates[tid] = {
            "subject": tpl["subject"],
            "created_at": tpl.get("created_at"),
        }
    return jsonify({"status": "ok", "templates": templates}), 200


@notifications_bp.route("/templates", methods=["POST"])
@token_required
@limiter.limit("10 per minute")
def register_template():
    """
    Yeni bir bildirim şablonu kaydeder.

    Gövde örneği:
        {
            "template_id": "custom_alert",
            "subject": "Ozel Uyarı - {title}",
            "body": "Merhaba {owner}, {message}"
        }
    """
    data = request.get_json(silent=True) or {}

    template_id = data.get("template_id")
    subject = data.get("subject")
    body = data.get("body")

    if not template_id or not subject or not body:
        return jsonify({"error": "'template_id', 'subject' ve 'body' zorunludur"}), 400

    notification_center.register_template(template_id, subject, body)

    return jsonify({"status": "ok", "template_id": template_id}), 201
