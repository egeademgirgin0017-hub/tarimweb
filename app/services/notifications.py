"""Bildirim üretim servisi.

Sensör okumaları kullanıcı ayarlarındaki (DEFAULT_SETTINGS) eşiklerle
karşılaştırılarak bildirim oluşturur. Aynı eşik olayının kısa sürede
tekrarlanmasını önlemek için bir pencere (cooldown) uygulanır.
"""

import logging
import os
import smtplib
from datetime import UTC
from datetime import datetime
from datetime import timedelta
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from smtplib import SMTPException

from bson import ObjectId
from pymongo.errors import PyMongoError

from app.database import db
from app.utilities import parse_object_id

logger = logging.getLogger(__name__)

# Bildirim tipleri: kullanıcı ayarı anahtarı -> bildirim şablonu
ALERT_TYPES = {
    "soil_low": {
        "setting": "alert_soil_low",
        "title": "Toprak nemi düşük",
        "message": "Toprak nemi önerilen eşiğin altına düştü.",
        "severity": "warning",
        "threshold": 25,
    },
    "high_temp": {
        "setting": None,  # her zaman aktif
        "title": "Sıcaklık yüksek",
        "message": "Hava sıcaklığı kritik seviyenin üzerinde.",
        "severity": "warning",
        "threshold": 40,
    },
    "low_light": {
        "setting": None,
        "title": "Işık seviyesi düşük",
        "message": "Ölçülen ışık seviyesi beklenenden az.",
        "severity": "info",
        "threshold": 50,
    },
}

COOLDOWN_MINUTES = 60


def _user_settings(user_id):
    oid = user_id if isinstance(user_id, ObjectId) else parse_object_id(user_id)
    if oid is None:
        return {}
    user = db.users.find_one({"_id": oid}, {"settings": 1})
    if not user:
        return {}
    return user.get("settings") or {}


# Esik degerleri ve sinirlari (users modulunden bagimsiz tutulur)
DEFAULT_THRESHOLDS = {
    "soil_low": 25,  # toprak nemi bu degerin altina duserse uyari (%)
    "high_temp": 40,  # sicaklik bu degerin ustune cikarsa uyari (°C)
    "low_light": 50,  # isik bu degerin altina duserse uyari (lux x)
}
THRESHOLD_LIMITS = {
    "soil_low": (5, 80),
    "high_temp": (25, 60),
    "low_light": (0, 500),
}


def _user_thresholds(user_id):
    """Kullanicinin ozel esiklerini dondur; yoksa varsayilanlari kullan."""
    oid = user_id if isinstance(user_id, ObjectId) else parse_object_id(user_id)
    stored = {}
    if oid is not None:
        user = db.users.find_one({"_id": oid}, {"thresholds": 1})
        stored = (user or {}).get("thresholds") or {}

    out = {}
    for ntype, template in ALERT_TYPES.items():
        value = stored.get(ntype)
        lo, hi = THRESHOLD_LIMITS.get(ntype, (0, 10000))
        if (
            isinstance(value, (int, float))
            and not isinstance(value, bool)
            and lo <= value <= hi
        ):
            out[ntype] = value
        else:
            out[ntype] = template["threshold"]
    return out


def send_email_notification(to_email, subject, message):
    """E-posta bildirimi gönder."""
    smtp_server = os.environ.get("SMTP_SERVER", "smtp.gmail.com")
    smtp_port = int(os.environ.get("SMTP_PORT", "587"))
    smtp_username = os.environ.get("SMTP_USERNAME", "")
    smtp_password = os.environ.get("SMTP_PASSWORD", "")

    if not smtp_username or not smtp_password:
        return False

    try:
        msg = MIMEMultipart()
        msg["From"] = smtp_username
        msg["To"] = to_email
        msg["Subject"] = f"[Tarım Platformu] {subject}"

        html = f"""
        <html>
        <body style="font-family: Arial, sans-serif; padding: 20px;">
            <div style="max-width: 500px; margin: 0 auto; background: #f9f9f9; border-radius: 10px; padding: 20px;">
                <h2 style="color: #2e7d32;">🌾 Tarım Platformu</h2>
                <p>{message}</p>
                <hr style="border: 1px solid #ddd;">
                <p style="color: #666; font-size: 12px;">Bu otomatik bir bildirimdir.</p>
            </div>
        </body>
        </html>
        """
        msg.attach(MIMEText(html, "html"))

        server = smtplib.SMTP(smtp_server, smtp_port)
        server.starttls()
        server.login(smtp_username, smtp_password)
        server.send_message(msg)
        server.quit()
        return True
    except (SMTPException, OSError, RuntimeError, TypeError, ValueError) as e:
        logger.error(f"E-posta gönderme hatası: {e}")
        return False


def send_push_notification(user_id, title, body, data=None):
    """Push bildirim gönder (Web Push)."""
    try:
        from app.services.push_service import PushService

        result = PushService.send_notification(
            user_id=str(user_id), title=title, body=body, data=data or {}
        )
        return result.get("success", False)
    except (ImportError, AttributeError, TypeError, ValueError, RuntimeError) as e:
        logger.error("Push notification error: %s", str(e))
        return False


def _setting_enabled(settings, key):
    return bool(settings.get(key, False))


def _lookup_user_email(user_id):
    """Kullanıcının e-posta adresini döndürür; bulamazsa None."""
    oid = user_id if isinstance(user_id, ObjectId) else parse_object_id(user_id)
    if oid is None:
        return None
    user = db.users.find_one({"_id": oid}, {"email": 1})
    if not user:
        return None
    return user.get("email")


def _lookup_device_name(device_id):
    """Cihazın (opsiyonel) adını döndürür; bulamazsa None."""
    if not device_id:
        return None
    oid = device_id if isinstance(device_id, ObjectId) else parse_object_id(device_id)
    if oid is None:
        dev = db.devices.find_one(
            {"$or": [{"device_token_hash": device_id}, {"device_token": device_id}]},
            {"device_name": 1},
        )
    else:
        dev = db.devices.find_one({"_id": oid}, {"device_name": 1})
    if not dev:
        return None
    return dev.get("device_name") or dev.get("name")


def _is_legacy_title_call(ntype, device_id, farm_id, title, message):
    """Eski API cagrisi tespiti: create_notification(user_id, title, message, severity).

    Eski kullanimda 2. pozisyonel arguman baslik, 3. mesaj, 4. severity idi.
    Yeni kullanimda ntype ALERT_TYPES icinde olmali ve device_id/farm_id
    keyword ile gecirilmelidir. Ikisini ayirt etmek icin: ntype bilinen bir
    alert tipi degilse ve title/message verilmemisse eski cagri kabul edilir.
    """
    return (
        ntype not in ALERT_TYPES
        and title is None
        and message is None
        and isinstance(device_id, str)
        and isinstance(farm_id, str)
    )


def create_notification(
    user_id,
    ntype,
    device_id=None,
    farm_id=None,
    title=None,
    message=None,
    severity=None,
    device_name=None,
    value=None,
    threshold=None,
):
    """Kullanıcıya ait yeni bir bildirim kaydı oluşturur.

    Alert tipleri (soil_low, high_temp, low_light) için kullanıcıya
    özel e-posta gönderilir; cihaz adı / değer / eşik bilgisi varsa
    send_alert_email ile zenginleştirilir.

    Eski API uyumluluğu: create_notification(user_id, title, message,
    severity) seklindeki cagrilar da desteklenir; bu durumda type=severity
    olarak kaydedilir.
    """
    if _is_legacy_title_call(ntype, device_id, farm_id, title, message):
        title, message, ntype = ntype, device_id, (farm_id or "info")
        device_id = farm_id = None
    template = ALERT_TYPES.get(ntype, {})
    doc = {
        "user_id": user_id,
        "type": ntype,
        "title": title or template.get("title", ntype),
        "message": message or template.get("message", ""),
        "severity": severity or template.get("severity", "info"),
        "read": False,
        "device_id": device_id,
        "farm_id": farm_id,
        "created_at": datetime.now(UTC).replace(tzinfo=None),
    }
    result = db.notifications.insert_one(doc)

    # WebSocket ile bildirim gönder
    try:
        from app.services.websocket import broadcast_notification

        broadcast_notification(
            user_id,
            {
                "id": str(result.inserted_id),
                "type": ntype,
                "title": doc["title"],
                "message": doc["message"],
                "severity": doc["severity"],
                "created_at": doc["created_at"].isoformat(),
            },
        )
    except (ImportError, AttributeError, RuntimeError, TypeError, ValueError) as exc:
        # Bildirim kaydedildi; WS yayını başarısız olsa da hatayı logla
        logger.warning("Bildirim WebSocket yayın hatası: %s", exc)

    # E-posta bildirimi: kullanıcıya özel uyarı e-postası gönder
    if doc["severity"] == "warning" and ntype in ALERT_TYPES:
        user_email = _lookup_user_email(user_id)
        if user_email:
            from app.email_templates import send_alert_email

            dev_name = device_name or _lookup_device_name(device_id)
            try:
                send_alert_email(
                    user_email,
                    ntype,
                    dev_name or "Cihaz",
                    (
                        value
                        if value is not None
                        else threshold or template.get("threshold", 0)
                    ),
                    threshold or template.get("threshold", 0),
                )
            except (ImportError, OSError, RuntimeError, TypeError, ValueError) as exc:
                logger.warning("Uyarı e-postası gönderme hatası: %s", exc)
        elif os.environ.get("ALERT_EMAIL"):
            send_email_notification(
                os.environ.get("ALERT_EMAIL"), doc["title"], doc["message"]
            )
    elif doc["severity"] == "warning" and os.environ.get("ALERT_EMAIL"):
        send_email_notification(
            os.environ.get("ALERT_EMAIL"), doc["title"], doc["message"]
        )

    return result


def check_threshold_alerts(readings):
    """Eski API: okuma listesini varsayılan eşiklerle karşılaştırır.

    Her okuma ``sensor_type`` (soil_moisture, temperature, light),
    ``value`` ve ``owner_id`` (veya ``user_id``) alanlarını içermelidir.
    Eşik aşılırsa ``type: "warning"`` bildirimi oluşturulur ve mesaj
    içinde ölçülen değer geçer. Bilinmeyen sensör tipleri yok sayılır.

    Dönüş: oluşturulan bildirim ID'lerinin listesi.
    """
    sensor_map = {
        "soil_moisture": ("soil_low", DEFAULT_THRESHOLDS["soil_low"], "low"),
        "temperature": ("high_temp", DEFAULT_THRESHOLDS["high_temp"], "high"),
        "light": ("low_light", DEFAULT_THRESHOLDS["low_light"], "low"),
    }

    created = []
    for reading in readings or []:
        sensor_type = reading.get("sensor_type")
        if sensor_type not in sensor_map:
            continue
        ntype, threshold, direction = sensor_map[sensor_type]
        value = reading.get("value")
        if not isinstance(value, (int, float)) or isinstance(value, bool):
            continue
        triggered = value < threshold if direction == "low" else value > threshold
        if not triggered:
            continue
        user_id = reading.get("owner_id") or reading.get("user_id")
        if user_id is None:
            continue

        template = ALERT_TYPES[ntype]
        doc = {
            "user_id": user_id,
            "type": "warning",
            "title": template["title"],
            "message": f"{template['message']} Ölçülen değer: {value}",
            "severity": "warning",
            "read": False,
            "created_at": datetime.now(UTC).replace(tzinfo=None),
        }
        db.notifications.insert_one(doc)
        created.append(doc)
    return created


def _cooldown_passed(user_id, ntype, device_id):
    cutoff = datetime.now(UTC).replace(tzinfo=None) - timedelta(
        minutes=COOLDOWN_MINUTES
    )
    query = {
        "user_id": user_id,
        "type": ntype,
        "created_at": {"$gte": cutoff},
    }
    if device_id:
        query["device_id"] = device_id
    return db.notifications.find_one(query) is None


def evaluate_reading(user_id, device_id, farm_id, reading):
    """Bir sensör okumasını eşiklerle karşılaştırıp bildirim üretir."""
    settings = _user_settings(user_id)
    thresholds = _user_thresholds(user_id)
    updated_ids = []

    checks = {
        "soil_low": reading.get("soil_moisture"),
        "high_temp": reading.get("temperature"),
        "low_light": reading.get("light"),
    }

    for ntype, value in checks.items():
        template = ALERT_TYPES[ntype]
        if value is None:
            continue
        if template.get("setting") and not _setting_enabled(
            settings, template["setting"]
        ):
            continue
        threshold = thresholds[ntype]
        triggered = (
            value < threshold
            if ntype in ("soil_low", "low_light")
            else value > threshold
        )
        if not triggered:
            continue
        if not _cooldown_passed(user_id, ntype, device_id):
            continue
        result = create_notification(
            user_id,
            ntype,
            device_id=device_id,
            farm_id=farm_id,
            device_name=_lookup_device_name(device_id),
            value=value,
            threshold=threshold,
        )
        updated_ids.append(str(result.inserted_id))

    return updated_ids


def record_irrigation_event(user_id, valve, status):
    """Vana durum değişimine göre bilgilendirme bildirimi oluşturur."""
    settings = _user_settings(user_id)
    if not _setting_enabled(settings, "alert_irrigation_done"):
        return None

    if status == "açık":
        title, message = "Sulama başladı", f"'{valve.get('name')}' vanası açıldı."
        ntype = "irrigation_started"
    elif status == "kapalı":
        title, message = "Sulama tamamlandı", f"'{valve.get('name')}' vanası kapandı."
        ntype = "irrigation_done"
    else:
        return None

    result = db.notifications.insert_one(
        {
            "user_id": user_id,
            "type": ntype,
            "title": title,
            "message": message,
            "severity": "info",
            "read": False,
            "valve_id": str(valve["_id"]),
            "farm_id": valve.get("farm_id"),
            "created_at": datetime.now(UTC).replace(tzinfo=None),
        }
    )
    return str(result.inserted_id)
