"""TOPRAK - Bildirim Servisi (Email + SMS + Push).

Bu modül şu kanalları destekler:
- E-posta (SMTP)
- SMS (Twilio uyumlu mock)
- Push (WebSocket üzerinden)

Tüm bildirimler şablon tabanlıdır ve dil desteği (tr/en) içerir.
"""

from __future__ import annotations

import logging
from datetime import UTC
from datetime import datetime
from typing import Any

from flask import current_app
from jinja2 import Template

from app.database import db
from app.services.websocket import broadcast_notification

logger = logging.getLogger(__name__)

# ── Dil sabitleri ──────────────────────────────────────────────

SUPPORTED_LOCALES = ("tr", "en")

# ── E-posta şablonları ─────────────────────────────────────────

EMAIL_TEMPLATES: dict[str, dict[str, dict[str, str]]] = {
    "soil_moisture_low": {
        "tr": {
            "subject": "🌱 {{field_name}} - Toprak Nem Düşük",
            "body": """
Merhaba {{user_name}},

{{field_name}} tarla 내에서 toprak nem seviyesi düşük seviyenin altına düştü:
- Mevcut nem: {{soil_moisture}}%
- Eşik değeri: {{threshold}}%
- Öneri: Sulama yapmanız önerilir.

Tarım Platformu Ekibi
""",
        },
        "en": {
            "subject": "🌱 {{field_name}} - Soil Moisture Low",
            "body": """
Hello {{user_name}},

Soil moisture in {{field_name}} has dropped below the threshold:
- Current moisture: {{soil_moisture}}%
- Threshold: {{threshold}}%
- Recommendation: Irrigation is recommended.

Farming Platform Team
""",
        },
    },
    "disease_risk_high": {
        "tr": {
            "subject": "⚠️ {{field_name}} - Hastalık Riski Yüksek",
            "body": """
Merhaba {{user_name}},

{{field_name}} tarla için hastalık riski yüksek seviyede:
- Risk türü: {{disease_type}}
- Risk skoru: {{risk_score}}/100
- Öneri: {{recommendation}}

Lütfen tarınızı kontrol edin.

Tarım Platformu Ekibi
""",
        },
        "en": {
            "subject": "⚠️ {{field_name}} - Disease Risk High",
            "body": """
Hello {{user_name}},

Disease risk for {{field_name}} is at high level:
- Disease type: {{disease_type}}
- Risk score: {{risk_score}}/100
- Recommendation: {{recommendation}}

Please check your field.

Farming Platform Team
""",
        },
    },
    "irrigation_suggestion": {
        "tr": {
            "subject": "💧 {{field_name}} - Sulama Önerisi",
            "body": """
Merhaba {{user_name}},

{{field_name}} tarla için sulama önerisi:
- Mevcut toprak nemi: {{soil_moisture}}%
- Önerilen süre: {{duration}} dakika
- Öncelik: {{priority}}

Tarım Platformu Ekibi
""",
        },
        "en": {
            "subject": "💧 {{field_name}} - Irrigation Suggestion",
            "body": """
Hello {{user_name}},

Irrigation suggestion for {{field_name}}:
- Current soil moisture: {{soil_moisture}}%
- Recommended duration: {{duration}} minutes
- Priority: {{priority}}

Farming Platform Team
""",
        },
    },
    "system_alert": {
        "tr": {
            "subject": "🔔 {{field_name}} - Sistem Uyarısı: {{severity}}",
            "body": """
Merhaba {{user_name}},

{{field_name}} tarla için sistem uyarısı:
- Cihaz: {{device_id}}
- Olay türü: {{event_type}}
- Şiddet: {{severity}}
- Mesaj: {{message}}
- Zaman: {{timestamp}}

Tarım Platformu Ekibi
""",
        },
        "en": {
            "subject": "🔔 {{field_name}} - System Alert: {{severity}}",
            "body": """
Hello {{user_name}},

System alert for {{field_name}}:
- Device: {{device_id}}
- Event type: {{event_type}}
- Severity: {{severity}}
- Message: {{message}}
- Time: {{timestamp}}

Farming Platform Team
""",
        },
    },
}

# ── Günlük Özet Rapor Şablonları ─────────────────────────────────

DAILY_SUMMARY_TEMPLATES: dict[str, dict[str, str]] = {
    "tr": {
        "subject": "📊 {{field_name}} - Günlük Özet Rapor",
        "body": """Merhaba {{user_name}},

{{field_name}} tarla için günlük özet rapor:

📈 Günün Ortalamaları:
- Sıcaklık: {{avg_temperature}}°C
- Toprak Nem: {{avg_soil_moisture}}%
- Nem: {{avg_humidity}}%
- pH: {{avg_ph}}

⚠️ Uyarılar:
{{warnings}}

✅ İyi Fertilizer:
{{positive_notes}}

Tarım Platformu Ekibi
""",
    },
    "en": {
        "subject": "📊 {{field_name}} - Daily Summary Report",
        "body": """Hello {{user_name}},

Daily summary report for {{field_name}} field:

📈 Average Values:
- Temperature: {{avg_temperature}}°C
- Soil Moisture: {{avg_soil_moisture}}%
- Humidity: {{avg_humidity}}%
- pH: {{avg_ph}}

⚠️ Warnings:
{{warnings}}

✅ Positive Notes:
{{positive_notes}}

Farming Platform Team
""",
    },
}

# EMAIL_TEMPLATES'e daily_summary ekle
EMAIL_TEMPLATES["daily_summary"] = DAILY_SUMMARY_TEMPLATES

SMS_TEMPLATES: dict[str, dict[str, str]] = {
    "soil_moisture_low": {
        "tr": "Toprak nem dusuk: {soil_moisture}% (esik: {threshold}%). Sulama onerilir. - Tarim Platformu",
        "en": "Soil moisture low: {soil_moisture}% (threshold: {threshold}%). Irrigation recommended. - Farming Platform",
    },
    "disease_risk_high": {
        "tr": "Hastalik riski Yuksek: {disease_type}, skoru {risk_score}/100. {recommendation} - Tarim Platformu",
        "en": "Disease risk High: {disease_type}, score {risk_score}/100. {recommendation} - Farming Platform",
    },
    "irrigation_suggestion": {
        "tr": "Sulama onerisi: {duration} dakika, oncelik {priority}. - Tarim Platformu",
        "en": "Irrigation suggestion: {duration} min, priority {priority}. - Farming Platform",
    },
    "system_alert": {
        "tr": "Uyarı [{severity}]: {event_type} - {message}. - Tarim Platformu",
        "en": "Alert [{severity}]: {event_type} - {message}. - Farming Platform",
    },
}


def _render(template_str: str, context: dict[str, Any]) -> str:
    """Jinja2 şablonunu verilen bağlamla render et."""
    return Template(template_str).render(**context)


def _get_locale(user_locale: str | None) -> str:
    """Geçerli bir dil kodu döndür, varsayılan 'tr'."""
    if user_locale in SUPPORTED_LOCALES:
        return user_locale
    return "tr"


# ── E-posta gönderme ───────────────────────────────────────────


def send_email(
    to_email: str,
    template_name: str,
    context: dict[str, Any],
    locale: str | None = None,
) -> dict[str, Any]:
    """E-posta gönder (SMTP).

    Args:
        to_email: Alıcı e-posta adresi
        template_name: Şablon adı (EMAIL_TEMPLATES anahtarı)
        context: Şablon değişkenleri
        locale: Dil kodu (tr/en)

    Returns:
        Gönderim sonucu dict'i
    """
    locale = _get_locale(locale)
    templates = EMAIL_TEMPLATES.get(template_name)
    if not templates:
        return {"success": False, "error": f"Template '{template_name}' bulunamadı"}

    subject = _render(templates[locale]["subject"], context)
    body = _render(templates[locale]["body"], context)

    # SMTP ayarları
    smtp_host = current_app.config.get("SMTP_HOST", "localhost")
    smtp_port = current_app.config.get("SMTP_PORT", 587)
    smtp_user = current_app.config.get("SMTP_USER", "")
    smtp_pass = current_app.config.get("SMTP_PASS", "")
    smtp_from = current_app.config.get("SMTP_FROM", "noreply@tarimplatform.com")

    try:
        import smtplib
        from email.message import EmailMessage

        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = smtp_from
        msg["To"] = to_email
        msg.set_content(body)

        with smtplib.SMTP(smtp_host, smtp_port, timeout=10) as server:
            server.starttls()
            if smtp_user and smtp_pass:
                server.login(smtp_user, smtp_pass)
            server.send_message(msg)

        logger.info("E-posta gönderildi: to=%s template=%s", to_email, template_name)
        return {
            "success": True,
            "channel": "email",
            "to": to_email,
            "template": template_name,
            "locale": locale,
            "sent_at": datetime.now(UTC).isoformat(),
        }
    except (ConnectionError, TimeoutError) as exc:
        logger.exception("E-posta gönderilemedi: %s", exc)
        return {"success": False, "channel": "email", "error": str(exc)}


# ── SMS gönderme ───────────────────────────────────────────────


def send_sms(
    to_phone: str,
    template_name: str,
    context: dict[str, Any],
    locale: str | None = None,
) -> dict[str, Any]:
    """SMS gönder (Twilio uyumlu mock + gerçek entegrasyon).

    Args:
        to_phone: Alıcı telefon numarası
        template_name: Şablon adı (SMS_TEMPLATES anahtarı)
        context: Şablon değişkenleri
        locale: Dil kodu (tr/en)

    Returns:
        Gönderim sonucu dict'i
    """
    locale = _get_locale(locale)
    templates = SMS_TEMPLATES.get(template_name)
    if not templates:
        return {"success": False, "error": f"Template '{template_name}' bulunamadı"}

    body = _render(templates[locale], context)

    # Twilio yapılandırması
    twilio_sid = current_app.config.get("TWILIO_ACCOUNT_SID", "")
    twilio_token = current_app.config.get("TWILIO_AUTH_TOKEN", "")
    twilio_from = current_app.config.get("TWILIO_FROM", "")

    try:
        if twilio_sid and twilio_token and twilio_from:
            # Gerçek Twilio entegrasyonu
            from twilio.rest import Client

            client = Client(twilio_sid, twilio_token)
            message = client.messages.create(
                body=body,
                from_=twilio_from,
                to=to_phone,
            )
            logger.info("SMS gönderildi (Twilio): to=%s sid=%s", to_phone, message.sid)
            return {
                "success": True,
                "channel": "sms",
                "to": to_phone,
                "template": template_name,
                "locale": locale,
                "message_sid": message.sid,
                "sent_at": datetime.now(UTC).isoformat(),
            }
        else:
            # Mock mod - geliştirme için
            logger.info("SMS (mock) gönderildi: to=%s body=%s", to_phone, body[:80])
            return {
                "success": True,
                "channel": "sms",
                "to": to_phone,
                "template": template_name,
                "locale": locale,
                "mock": True,
                "body_preview": body[:80],
                "sent_at": datetime.now(UTC).isoformat(),
            }
    except (ConnectionError, TimeoutError) as exc:
        logger.exception("SMS gönderilemedi: %s", exc)
        return {"success": False, "channel": "sms", "error": str(exc)}


# ── Push bildirimi (WebSocket) ─────────────────────────────────


def send_push(
    user_id: str,
    template_name: str,
    context: dict[str, Any],
    locale: str | None = None,
) -> dict[str, Any]:
    """Push bildirimi gönder (WebSocket üzerinden).

    Args:
        user_id: Hedef kullanıcı ID'si
        template_name: Şablon adı
        context: Şablon değişkenleri
        locale: Dil kodu (tr/en)

    Returns:
        Gönderim sonucu dict'i
    """
    locale = _get_locale(locale)

    # E-posta şablonundan subject/body al, push için kısalt
    templates = EMAIL_TEMPLATES.get(template_name, {})
    subject = templates.get(locale, {}).get("subject", template_name)
    body = templates.get(locale, {}).get("body", "")

    # Push için kısaltılmış versiyon
    push_title = _render(subject, context)
    push_body = (
        _render(body, context)[:200] + "..."
        if len(_render(body, context)) > 200
        else _render(body, context)
    )

    try:
        broadcast_notification(
            "system",
            {
                "type": "push",
                "user_id": user_id,
                "title": push_title,
                "body": push_body,
                "template": template_name,
                "locale": locale,
                "timestamp": datetime.now(UTC).isoformat(),
            },
        )
        logger.info("Push gönderildi: user=%s template=%s", user_id, template_name)
        return {
            "success": True,
            "channel": "push",
            "user_id": user_id,
            "template": template_name,
            "locale": locale,
            "sent_at": datetime.now(UTC).isoformat(),
        }
    except (ConnectionError, TimeoutError) as exc:
        logger.exception("Push gönderilemedi: %s", exc)
        return {"success": False, "channel": "push", "error": str(exc)}


# ── Çoklu kanal bildirim ───────────────────────────────────────


def notify_user(
    user_id: str,
    template_name: str,
    context: dict[str, Any],
    channels: list[str] | None = None,
    locale: str | None = None,
) -> dict[str, Any]:
    """Kullanıcıya belirli kanallarda bildirim gönder.

    Args:
        user_id: Hedef kullanıcı ID'si
        template_name: Şablon adı
        context: Şablon değişkenleri
        channels: ["email", "sms", "push"] (varsayılan hepsi)
        locale: Dil kodu

    Returns:
        Kanal bazlı sonuçlar
    """
    if channels is None:
        channels = ["email", "sms", "push"]

    # Kullanıcı tercihlerini al
    prefs: dict[str, Any] | None = db.notification_preferences.find_one(
        {"user_id": user_id}
    )
    user_locale = locale or (prefs.get("locale", "tr") if prefs else "tr")

    # Kullanıcıya özel kanal tercihleri
    if prefs:
        enabled_channels = prefs.get("enabled_channels", ["email", "sms", "push"])
        channels = [c for c in channels if c in enabled_channels]

    results: list[dict[str, Any]] = []

    for channel in channels:
        if channel == "email":
            email = context.get("email") or (prefs.get("email") if prefs else None)
            if email:
                results.append(send_email(email, template_name, context, user_locale))
            else:
                results.append(
                    {
                        "success": False,
                        "channel": "email",
                        "error": "E-posta adresi bulunamadı",
                    }
                )
        elif channel == "sms":
            phone = context.get("phone") or (prefs.get("phone") if prefs else None)
            if phone:
                results.append(send_sms(phone, template_name, context, user_locale))
            else:
                results.append(
                    {
                        "success": False,
                        "channel": "sms",
                        "error": "Telefon numarası bulunamadı",
                    }
                )
        elif channel == "push":
            results.append(send_push(user_id, template_name, context, user_locale))

    return {"user_id": user_id, "template": template_name, "results": results}


# ── Bildirim tercihleri ────────────────────────────────────────


def save_preferences(
    user_id: str,
    email: str | None = None,
    phone: str | None = None,
    locale: str | None = None,
    enabled_channels: list[str] | None = None,
) -> dict[str, Any]:
    """Kullanıcının bildirim tercihlerini kaydet."""
    update: dict[str, Any] = {"updated_at": datetime.now(UTC)}
    if email is not None:
        update["email"] = email
    if phone is not None:
        update["phone"] = phone
    if locale is not None:
        update["locale"] = locale
    if enabled_channels is not None:
        update["enabled_channels"] = enabled_channels

    db.notification_preferences.update_one(
        {"user_id": user_id},
        {
            "$set": update,
            "$setOnInsert": {"user_id": user_id, "created_at": datetime.now(UTC)},
        },
        upsert=True,
    )

    return {"success": True, "user_id": user_id, "updated": update}


def get_preferences(user_id: str) -> dict[str, Any] | None:
    """Kullanıcının bildirim tercihlerini döndür."""
    prefs: dict[str, Any] | None = db.notification_preferences.find_one(
        {"user_id": user_id}
    )
    if prefs:
        prefs["_id"] = str(prefs["_id"])
    return prefs
