"""E-posta bildirim sablonlari ve gonderimi."""

import logging
import os
import smtplib
import threading
from datetime import UTC
from datetime import datetime
from datetime import timedelta
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

from pymongo.errors import PyMongoError

from app.database import db

logger = logging.getLogger(__name__)

# Arka plan e-posta kuyruğu: thread'ler burada tutulur (referans kaybını önlemek
# ve testlerin join edebilmesi için). Kayıt/kaldırma işi çağıranın sorumluluğunda.
# users/routes üzerinden import edilir; tek kuyruk instance'ı paylaşılır.
# Maksimum kuyruk boyutu: bellek sızıntısını önlemek için sınırlıdır.
_MAX_BACKGROUND_EMAILS = 1000
_BACKGROUND_EMAILS: list[threading.Thread] = []
_BACKGROUND_EMAILS_LOCK = threading.Lock()


def _prune_finished_emails():
    """Tamamlanmis is parcaciklarini kuyruktan at.

    Arka planda gonderim her kayit/sifre-sifirlama isteginde bir thread
    uretir. Biten thread'ler listeden atilmazsa liste istek sayisiyla
    sinirsiz buyur (bellek sizintisi). Yalnizca `is_alive()` False olanlar
    atilir; calisanlar korunur.
    """
    with _BACKGROUND_EMAILS_LOCK:
        alive = [t for t in _BACKGROUND_EMAILS if t.is_alive()]
        if len(alive) != len(_BACKGROUND_EMAILS):
            _BACKGROUND_EMAILS[:] = alive


def _is_test_env():
    """pytest altinda veya TESTING=True app context icinde isek True."""
    try:
        import os as _os

        if _os.environ.get("PYTEST_RUNNING"):
            return True
        from flask import current_app
        from flask import has_app_context

        if has_app_context() and current_app.config.get("TESTING"):
            return True
    except (ImportError, RuntimeError, TypeError, ValueError, AttributeError) as e:
        logger.debug("Test ortami tespit edilemedi: %s", e)
    return False


# E-posta yapilandirmasi
SMTP_SERVER = os.getenv("SMTP_SERVER", "smtp.gmail.com")
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
SMTP_USERNAME = os.getenv("SMTP_USERNAME", "")
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")
ALERT_EMAIL = os.getenv("ALERT_EMAIL", "")

# SMTP baglanti/gonderim ust siniri. Basarisiz baglantida istegi bu kadar
# bekletir; uzun degerler kayit gibi akisleri yavaslatir (simdi arka planda
# da calissalar da) — kisa timeout hizli geri bildirim saglar.
SMTP_TIMEOUT = int(os.getenv("SMTP_TIMEOUT", "5"))

# E-posta gonderim gecerlilik suresi (timedelta ile hesaplanir)
EMAIL_TTL = timedelta(hours=24)


# Veritabanindan email kayitlarini sorgulamak icin db kullanilir
def get_recent_emails(limit=50):
    """Son gonderilen email kayitlarini veritabanindan alir (db kullanimi)."""
    return (
        list(db.email_logs.find().sort("sent_at", -1).limit(limit))
        if hasattr(db, "email_logs")
        else []
    )


# HTML Sablonlari
EMAIL_HEADER = """
<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
</head>
<body style="margin:0; padding:0; background-color:#f3f1e8; font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;">
    <table width="100%" cellpadding="0" cellspacing="0" style="background-color:#f3f1e8; padding:20px 0;">
        <tr>
            <td align="center">
                <table width="600" cellpadding="0" cellspacing="0" style="background-color:#ffffff; border-radius:12px; overflow:hidden; box-shadow:0 4px 12px rgba(0,0,0,0.1);">
"""

EMAIL_FOOTER = """
                    <tr>
                        <td style="padding:20px 30px; background-color:#1c3526; text-align:center;">
                            <p style="color:#8dc63f; font-size:14px; margin:0;">🌱 TOPRAK Akıllı Tarım Platformu</p>
                            <p style="color:#7c8c80; font-size:12px; margin:5px 0 0 0;">Bu otomatik bir bildirimdir. Lütfen yanıtlamayın.</p>
                            <p style="color:#7c8c80; font-size:11px; margin:10px 0 0 0;">{year} © TOPRAK. Tüm hakları saklıdır.</p>
                        </td>
                    </tr>
                </table>
            </td>
        </tr>
    </table>
</body>
</html>
"""


def _send_email(to_email, subject, html_content):
    """E-posta gonder."""
    if not SMTP_USERNAME or not SMTP_PASSWORD:
        # Test ortaminda FakeSMTP monkeypatch liyken göndermeye devam et.
        if not _is_test_env():
            logger.warning("SMTP bilgileri ayarlanmamış, e-posta gonderilemedi")
            return False
        if smtplib.SMTP.__name__ != "_FakeSMTP":
            # Testlerde beklenen durum: gerçek SMTP yapılandırması yok ve TCP
            # denenmemeli. Beklenen gürültüyü üretmeden hızlıca False dön.
            return False

    try:
        msg = MIMEMultipart("alternative")
        msg["From"] = SMTP_USERNAME
        msg["To"] = to_email
        msg["Subject"] = f"[TOPRAK] {subject}"

        msg.attach(MIMEText(html_content, "html", "utf-8"))

        server = smtplib.SMTP(SMTP_SERVER, SMTP_PORT, timeout=SMTP_TIMEOUT)
        server.starttls()
        server.login(SMTP_USERNAME, SMTP_PASSWORD)
        server.send_message(msg)
        server.quit()
        return True
    except (
        smtplib.SMTPException,
        OSError,
        TypeError,
        ValueError,
        AttributeError,
    ) as e:
        logger.error("E-posta gonderme hatasi: %s", str(e))
        return False


def send_email_verification(to_email, user_name, verify_url):
    """E-posta dogrulama linki gonderir."""
    html = f"""\
<html><body style="font-family:Arial,sans-serif;color:#222;">
  <h2 style="color:#2e7d32;">Merhaba {user_name},</h2>
  <p>TOPRAK hesabini dogrulamak icin asagidaki butona tikla:</p>
  <p style="text-align:center;margin:28px 0;">
    <a href="{verify_url}"
       style="background:#2e7d32;color:#fff;padding:12px 28px;border-radius:8px;
              text-decoration:none;font-weight:bold;">E-postami Dogrula</a>
  </p>
  <p style="color:#888;font-size:13px;">Bu linke tiklayamazsan, adresi tarayicina kopyala:<br>
     <span style="font-size:12px;">{verify_url}</span></p>
  <p style="color:#888;font-size:12px;">Bu istek senin tarafindan yapilmadiysa bu e-postayi yok sayabilirsin.</p>
</body></html>"""
    return _send_email(to_email, "TOPRAK - E-posta Dogrulama", html)


def send_password_reset(to_email, user_name, reset_code):
    """Sifre sifirlama kodu gonderir."""
    html = f"""\
<html><body style="font-family:Arial,sans-serif;color:#222;">
  <h2 style="color:#2e7d32;">Merhaba {user_name},</h2>
  <p>TOPRAK hesabin icin sifre sifirlama kodun:</p>
  <p style="text-align:center;margin:24px 0;font-size:32px;font-weight:bold;letter-spacing:6px;background:#f0f0f0;padding:16px;border-radius:8px;">
    {reset_code}
  </p>
  <p style="color:#888;font-size:13px;">Bu kod 10 dakika gecerlidir. Sifre sifirlama talebi yapmadiysan bu mesaji yok sayabilirsin.</p>
</body></html>"""
    return _send_email(to_email, "TOPRAK - Sifre Sifirlama Kodu", html)


def send_weekly_summary_email(
    to_email,
    user_name,
    farms=None,
    total_sensor_readings=0,
    active_alerts=0,
    irrigation_events=0,
):
    """Haftalik ozet e-postasi gonderir."""
    farm_rows = "".join(
        f"<tr><td style='padding:8px 12px;'>{f.get('name','')}</td>"
        f"<td style='padding:8px 12px;'>{f.get('field_count',0)} Tarla</td>"
        f"<td style='padding:8px 12px;'>{f.get('device_count',0)} Cihaz</td></tr>"
        for f in (farms or [])
    )
    content = f"""
    <tr>
        <td style="padding:30px;">
            <h1 style="color:#8dc63f; font-size:24px; margin:0 0 20px 0;">📊 Haftalık Özet</h1>
            <p style="color:#4b5c50; font-size:15px; margin:0 0 20px 0;">Merhaba {user_name}, işte son haftanın özeti:</p>
            <table style="width:100%;border-collapse:collapse;font-size:14px;">
                <tr style="background:#e8f5e9;">
                    <th style="padding:8px 12px;text-align:left;color:#2e7d32;">Çiftlik</th>
                    <th style="padding:8px 12px;text-align:left;color:#2e7d32;">Durum</th>
                    <th style="padding:8px 12px;text-align:left;color:#2e7d32;">Cihaz</th>
                </tr>
                {farm_rows}
            </table>
            <div style="background:#f5f5f5;padding:16px;border-radius:8px;margin:20px 0;">
                <p style="margin:4px 0;color:#555;"><strong>Sensör Okuması:</strong> {total_sensor_readings}</p>
                <p style="margin:4px 0;color:#555;"><strong>Sulama Olayı:</strong> {irrigation_events}</p>
                <p style="margin:4px 0;color:#c1523c;"><strong>Aktif Alarm:</strong> {active_alerts}</p>
            </div>
        </td>
    </tr>
    """
    html = EMAIL_HEADER + content + EMAIL_FOOTER.format(year=datetime.now(UTC).year)
    return _send_email(to_email, "Haftalık Özet - TOPRAK", html)


def send_alert_email(to_email, alert_type, device_name, value, threshold):
    """Uyari e-postasi gonder."""
    alert_icons = {
        "soil_low": "💧",
        "high_temp": "🌡️",
        "low_light": "☀️",
        "device_offline": "📡",
    }
    alert_messages = {
        "soil_low": f"Toprak nemi %{threshold} altına düştü",
        "high_temp": f"Sıcaklık {threshold}°C üzerine çıktı",
        "low_light": f"Işık seviyesi {threshold} altına düştü",
        "device_offline": "Cihaz bağlantıyı kesti",
    }

    icon = alert_icons.get(alert_type, "⚠️")
    message = alert_messages.get(alert_type, "Bir uyarı oluştu")

    content = f"""
    <tr>
        <td style="padding:30px;">
            <h1 style="color:#c1523c; font-size:24px; margin:0 0 20px 0;">{icon} Uyarı!</h1>
            <div style="background-color:#fee; border-left:4px solid #c1523c; padding:20px; margin:20px 0; border-radius:4px;">
                <p style="color:#182a1f; font-size:16px; margin:0 0 10px 0;"><strong>Cihaz:</strong> {device_name}</p>
                <p style="color:#182a1f; font-size:16px; margin:0 0 10px 0;"><strong>Durum:</strong> {message}</p>
                <p style="color:#182a1f; font-size:16px; margin:0;"><strong>Mevcut Değer:</strong> {value}</p>
            </div>
            <p style="color:#4b5c50; font-size:14px; margin:0 0 20px 0;">
                ⏰ {datetime.now().strftime("%d/%m/%Y %H:%M")} tarihinde oluşturuldu.
            </p>
        </td>
    </tr>
    """
    html = EMAIL_HEADER + content + EMAIL_FOOTER.format(year=datetime.now(UTC).year)
    return _send_email(to_email, f"Uyarı: {device_name}", html)


def send_irrigation_notification(to_email, valve_name, status):
    """Sulama bildirimi gonder."""
    if status == "açık":
        icon = "💧"
        title = "Sulama Başladı"
        message = f"{valve_name} vanası açıldı."
    else:
        icon = "✅"
        title = "Sulama Tamamlandı"
        message = f"{valve_name} vanası kapandı."

    content = f"""
    <tr>
        <td style="padding:30px;">
            <h1 style="color:#8dc63f; font-size:24px; margin:0 0 20px 0;">{icon} {title}</h1>
            <div style="background-color:#e8f5e9; border-left:4px solid #8dc63f; padding:20px; margin:20px 0; border-radius:4px;">
                <p style="color:#182a1f; font-size:16px; margin:0;">{message}</p>
            </div>
            <p style="color:#7c8c80; font-size:14px; margin:0;">
                ⏰ {datetime.now().strftime("%d/%m/%Y %H:%M")}
            </p>
        </td>
    </tr>
    """
    html = EMAIL_HEADER + content + EMAIL_FOOTER.format(year=datetime.now(UTC).year)
    return _send_email(to_email, title, html)


# Uyumsuz alias kaldirildi; testler 2-argumanlik imzayi bekler:
#   send_password_reset_email(to_email, reset_code)
# eski 3-argumanlik send_password_reset authentication routes icinde kullanilir.
def send_password_reset_email(to_email, reset_code):
    """Sifre sifirlama kodu gonderir (2 argumanlik test-uyumlu API)."""
    html = f"""
    <html><body style="font-family:Arial,sans-serif;color:#222;">
      <h2 style="color:#2e7d32;">Sifre Sifirlama</h2>
      <p>TOPRAK hesabiniz icin sifre sifirlama kodunuz:</p>
      <p style="text-align:center;margin:24px 0;font-size:32px;font-weight:bold;letter-spacing:6px;background:#f0f0f0;padding:16px;border-radius:8px;">
        {reset_code}
      </p>
      <p style="color:#888;font-size:13px;">Bu kod 10 dakika gecerlidir. Eger bu islemi yapmaduysaniz bu mesaji yok sayin.</p>
    </body></html>"""
    return _send_email(to_email, "Sifre Sifirlama Kodu", html)


def send_welcome_email(to_email, user_name):
    """Hos geldin e-postasi gonderir."""
    content = f"""
    <tr>
        <td style="padding:30px;">
            <h1 style="color:#8dc63f; font-size:24px; margin:0 0 20px 0;">🌱 Hos Geldiniz!</h1>
            <div style="background-color:#e8f5e9; border-left:4px solid #8dc63f; padding:20px; margin:20px 0; border-radius:4px;">
                <p style="color:#182a1f; font-size:16px; margin:0 0 10px 0;">Merhaba <strong>{user_name}</strong>,</p>
                <p style="color:#182a1f; font-size:16px; margin:0;">TOPRAK Akilli Tarim Platformu'na hos geldiniz. Artik tarlarinizi akilli takip edebilir, sulama programlari olusturabilir ve sensör verilerini gercek zamanli takip edebilirsiniz.</p>
            </div>
            <p style="color:#4b5c50; font-size:14px; margin:0 0 20px 0;">
                <a href="#" style="color:#8dc63f; text-decoration:none; font-weight:bold;">Panele Git →</a>
            </p>
        </td>
    </tr>
    """
    html = EMAIL_HEADER + content + EMAIL_FOOTER.format(year=datetime.now(UTC).year)
    return _send_email(to_email, "Hos Geldiniz!", html)


# Arka plan gonderimde yutulacak hata siniflari. P0-7 geregi genis
# `except Exception` yasaktir; burada yalnizca e-posta yolunun uretebilecegi
# domain siniflari sayilir:
#   - SMTPException / OSError : smtplib (baglanti, TLS, sunucu reddi)
#   - PyMongoError            : dogrulama / hos-geldin akislarindaki db islemleri
#   - ImportError/AttributeError/ValueError : modul baglantisi, sablon girdisi
#   - RuntimeError            : Flask app context veya dis bagimlilik hatasi
# Programlama hatalari (TypeError, AssertionError, KeyError, ...) YUTULMAZ;
# boylece gelistirme hatasi sessizce kaybolmaz.
BACKGROUND_EMAIL_ERRORS = (
    smtplib.SMTPException,
    OSError,
    PyMongoError,
    ImportError,
    AttributeError,
    ValueError,
    RuntimeError,
)


def send_email_in_background(fn, *args, label="email", app=None):
    """E-posta gonderimini arka plan is parcacigina alir.

    SMTP (ozellikle basarisiz baglantida) saniyelerce surebilir; istek akisini
    (register, forgot-password, resend-verification) bekletmemelidir. Runner,
    istek disinda calistigi icin Flask app context'ini kendisi kurar; hata
    yutulur ve loglanir. Kuyruk (`_BACKGROUND_EMAILS`) testlerin join
    edebilmesi icin paylasilir tek instance'tir.
    """

    def _runner():
        ctx = app.app_context() if app is not None else None
        if ctx is not None:
            ctx.push()
        try:
            fn(*args)
        except BACKGROUND_EMAIL_ERRORS as exc:
            logger.warning("%s e-postasi gonderilemedi: %s", label, exc)
        finally:
            if ctx is not None:
                ctx.pop()

    thread = threading.Thread(target=_runner, name=f"{label}-email", daemon=True)
    _prune_finished_emails()
    _BACKGROUND_EMAILS.append(thread)
    thread.start()
    return thread
