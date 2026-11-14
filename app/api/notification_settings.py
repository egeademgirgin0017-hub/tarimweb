"""TOPRAK - Bildirim Tercihleri API (app/api/notification_settings.py).

Endpoints:
- GET    /api/notification-settings — Tercihleri getir
- POST   /api/notification-settings — Tercihleri kaydet/güncelle
- POST   /api/notification-settings/test-email — Test e-postası gönder
- POST   /api/notification-settings/test-sms   — Test SMS'i gönder
"""

from __future__ import annotations

from flask import Blueprint
from flask import jsonify
from flask import request

from app.core.security import user_auth_required
from app.notifications.service import get_preferences
from app.notifications.service import save_preferences
from app.notifications.service import send_email
from app.notifications.service import send_sms

bp = Blueprint(
    "notification_settings", __name__, url_prefix="/api/notification-settings"
)


@bp.route("", methods=["GET"])
@user_auth_required
def get_settings():
    """Kullanıcının bildirim tercihlerini döndür."""
    prefs = get_preferences(request.user_id)
    return jsonify({"preferences": prefs or {}}), 200


@bp.route("", methods=["POST"])
@user_auth_required
def save_settings():
    """Kullanıcının bildirim tercihlerini kaydet."""
    data = request.get_json(silent=True) or {}

    email = data.get("email")
    phone = data.get("phone")
    locale = data.get("locale")
    enabled_channels = data.get("enabled_channels")

    if locale and locale not in ("tr", "en"):
        return jsonify({"error": "Geçersiz dil kodu (tr/en)"}), 400

    if enabled_channels and not isinstance(enabled_channels, list):
        return jsonify({"error": "enabled_channels bir liste olmalı"}), 400

    result = save_preferences(
        user_id=request.user_id,
        email=email,
        phone=phone,
        locale=locale,
        enabled_channels=enabled_channels,
    )
    return jsonify(result), 200


@bp.route("/test-email", methods=["POST"])
@user_auth_required
def test_email():
    """Test e-postası gönder (yapılandırmayı doğrulamak için)."""
    data = request.get_json(silent=True) or {}
    to_email = data.get("to_email")

    if not to_email:
        return jsonify({"error": "to_email gereklidir"}), 400

    result = send_email(
        to_email=to_email,
        template_name="system_alert",
        context={
            "field_name": "Test Tarla",
            "device_id": "test-device-001",
            "event_type": "test",
            "severity": "low",
            "message": "Bu bir test e-postasıdır. E-posta yapılandırması çalışıyor.",
            "timestamp": "şimdi",
        },
        locale=data.get("locale", "tr"),
    )
    return jsonify(result), 200 if result["success"] else 500


@bp.route("/test-sms", methods=["POST"])
@user_auth_required
def test_sms():
    """Test SMS'i gönder (mock modunda)."""
    data = request.get_json(silent=True) or {}
    to_phone = data.get("to_phone")

    if not to_phone:
        return jsonify({"error": "to_phone gereklidir"}), 400

    result = send_sms(
        to_phone=to_phone,
        template_name="system_alert",
        context={
            "severity": "low",
            "event_type": "test",
            "message": "Bu bir test SMS'i. SMS yapılandırması çalışıyor.",
        },
        locale=data.get("locale", "tr"),
    )
    return jsonify(result), 200 if result["success"] else 500
