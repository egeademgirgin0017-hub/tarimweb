"""
TOPRAK - Notification Send API (Email / SMS).

Mevcut notification service'deki send_email / send_sms fonksiyonlarini
REST endpoint olarak acar. Frontend'den temiz bir arayuzle bildirim
gondermek icin kullanilir.
"""

from __future__ import annotations

from smtplib import SMTPException
from typing import Any

from flask import Blueprint
from flask import current_app
from flask import g
from flask import jsonify
from flask import request

from app import limiter
from app.core.security import user_auth_required
from app.notifications.service import send_email
from app.notifications.service import send_sms

notification_send_bp = Blueprint("notification_send", __name__, url_prefix="/api/notifications")


@notification_send_bp.route("/send-email", methods=["POST"])
@user_auth_required
@limiter.limit("5 per minute")
def api_send_email():
    """
    E-posta gonder.

    Body (JSON):
        {
            "to": "kullanici@example.com",           # zorunlu
            "template": "soil_moisture_low",         # zorunlu (EMAIL_TEMPLATES anahtari)
            "context": {                              # sablon degiskenleri
                "user_name": "Ahmet",
                "field_name": "Kuzey Tarla",
                "soil_moisture": 28,
                "threshold": 35
            },
            "locale": "tr"                            # "tr" | "en" (opsiyonel, default tr)
        }

    Returns:
        JSON sonuc
    """
    data = request.get_json(silent=True) or {}

    to_email = data.get("to")
    template_name = data.get("template")
    context = data.get("context") or {}
    locale = data.get("locale", "tr")

    if not to_email or not isinstance(to_email, str):
        return jsonify({"success": False, "error": "to alani zorunludur"}), 400

    if not template_name or not isinstance(template_name, str):
        return jsonify({"success": False, "error": "template alani zorunludur"}), 400

    current_user = g.current_user
    is_admin = bool(
        current_user.get("is_admin", False) or current_user.get("role") == "admin"
    )
    own_email = (current_user.get("email") or "").strip().lower()
    if not is_admin and to_email.strip().lower() != own_email:
        return (
            jsonify(
                {
                    "success": False,
                    "error": "Yalnizca kendi e-posta adresinize gonderebilirsiniz",
                }
            ),
            403,
        )

    try:
        result = send_email(to_email, template_name, context, locale)
        status = 200 if result.get("success") else 400
        return jsonify(result), status
    except (SMTPException, ConnectionError, TimeoutError):
        current_app.logger.exception("E-posta gonderilemedi")
        return jsonify({"success": False, "error": "E-posta gonderilemedi"}), 500


@notification_send_bp.route("/send-sms", methods=["POST"])
@user_auth_required
@limiter.limit("5 per minute")
def api_send_sms():
    """
    SMS gonder (Twilio uyumlu mock).

    Body (JSON):
        {
            "to": "+905551234567",   # zorunlu
            "template": "soil_moisture_low",
            "context": {...},
            "locale": "tr"
        }

    Returns:
        JSON sonuc
    """
    data = request.get_json(silent=True) or {}

    to_phone = data.get("to")
    template_name = data.get("template")
    context = data.get("context") or {}
    locale = data.get("locale", "tr")

    if not to_phone or not isinstance(to_phone, str):
        return jsonify({"success": False, "error": "to alani zorunludur"}), 400

    if not template_name or not isinstance(template_name, str):
        return jsonify({"success": False, "error": "template alani zorunludur"}), 400

    current_user = g.current_user
    is_admin = bool(
        current_user.get("is_admin", False) or current_user.get("role") == "admin"
    )
    if not is_admin:
        own_phone = current_user.get("phone")
        if not own_phone:
            return (
                jsonify(
                    {
                        "success": False,
                        "error": "SMS gondermek icin admin yetkisi gerekli",
                    }
                ),
                403,
            )
        if to_phone.strip() != str(own_phone).strip():
            return (
                jsonify(
                    {
                        "success": False,
                        "error": "Yalnizca kendi telefonunuza gonderebilirsiniz",
                    }
                ),
                403,
            )

    try:
        result = send_sms(to_phone, template_name, context, locale)
        status = 200 if result.get("success") else 400
        return jsonify(result), status
    except (SMTPException, ConnectionError, TimeoutError):
        current_app.logger.exception("SMS gonderilemedi")
        return jsonify({"success": False, "error": "SMS gonderilemedi"}), 500


@notification_send_bp.route("/templates", methods=["GET"])
@user_auth_required
def api_list_templates():
    """
    Kullanilabilir email/SMS sablonlarini listele.

    Returns:
        JSON: { templates: [ { name, subject_tr, subject_en }, ... ] }
    """
    from app.notifications.service import EMAIL_TEMPLATES

    templates = []
    for name, locales in EMAIL_TEMPLATES.items():
        entry = {"name": name}
        for loc in ("tr", "en"):
            tpl = locales.get(loc, {})
            entry[f"subject_{loc}"] = tpl.get("subject", "")
        templates.append(entry)

    return jsonify({"templates": templates, "count": len(templates)}), 200


def register_send_routes(app) -> None:
    """Blueprint'i Flask app'e kayit eder."""
    app.register_blueprint(notification_send_bp)
