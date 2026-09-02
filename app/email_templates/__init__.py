"""E-posta bildirim sablonlari ve gonderimi."""
import os
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from datetime import UTC, datetime, timedelta

from app.database import db


# E-posta yapilandirmasi
SMTP_SERVER = os.getenv("SMTP_SERVER", "smtp.gmail.com")
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
SMTP_USERNAME = os.getenv("SMTP_USERNAME", "")
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")
ALERT_EMAIL = os.getenv("ALERT_EMAIL", "")


# HTML Sablonlari
EMAIL_HEADER = """
<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
</head>
<body style="margin:0; padding:0; background-color:#f3f1e8; font-family: \'Segoe UI\', Tahoma, Geneva, Verdana, sans-serif;">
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
        return False
    
    try:
        msg = MIMEMultipart("alternative")
        msg["From"] = SMTP_USERNAME
        msg["To"] = to_email
        msg["Subject"] = f"[TOPRAK] {subject}"
        
        msg.attach(MIMEText(html_content, "html", "utf-8"))
        
        server = smtplib.SMTP(SMTP_SERVER, SMTP_PORT)
        server.starttls()
        server.login(SMTP_USERNAME, SMTP_PASSWORD)
        server.send_message(msg)
        server.quit()
        return True
    except Exception as e:
        print(f"E-posta gonderme hatasi: {e}")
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


def send_welcome_email(to_email, user_name):
    """Hosgeldin e-postasi gonder."""
    content = f"""
    <tr>
        <td style="padding:30px;">
            <h1 style="color:#8dc63f; font-size:24px; margin:0 0 20px 0;">🌱 Hoş Geldiniz, {user_name}!</h1>
            <p style="color:#182a1f; font-size:16px; line-height:1.6; margin:0 0 20px 0;">
                TOPRAK Akıllı Tarım Platformu\'na kayıt olduğunuz için teşekkür ederiz. 
                Artık tarlalarınızı, cihazlarınızı ve ekim planlarınızı tek bir yerden yönetebilirsiniz.
            </p>
            <div style="background-color:#f3f1e8; border-radius:8px; padding:20px; margin:20px 0;">
                <h3 style="color:#234030; font-size:16px; margin:0 0 15px 0;">🚀 Başlamak için:</h3>
                <ul style="color:#4b5c50; font-size:14px; margin:0; padding-left:20px;">
                    <li style="margin-bottom:8px;">Yeni bir çiftlik oluşturun</li>
                    <li style="margin-bottom:8px;">ESP32 cihazlarınızı kaydedin</li>
                    <li style="margin-bottom:8px;">Ekim planlarınızı ekleyin</li>
                    <li>Sulama vanalarınızı yapılandırın</li>
                </ul>
            </div>
            <a href="#" style="display:inline-block; background-color:#8dc63f; color:#ffffff; text-decoration:none; padding:12px 30px; border-radius:8px; font-weight:600;">Panele Git</a>
        </td>
    </tr>
    <tr>
        <td style="padding:0 30px 30px 30px; border-top:1px solid #ece8da;">
            <p style="color:#7c8c80; font-size:12px; margin:0;">
                Sorularınız için bize ulaşabilirsiniz.
            </p>
        </td>
    </tr>
    """
    
    html = EMAIL_HEADER + content + EMAIL_FOOTER.format(year=datetime.now().year)
    return _send_email(to_email, "Hoş Geldiniz - TOPRAK", html)


def send_password_reset_email(to_email, reset_code):
    """Sifre sifirlama e-postasi gonder."""
    content = f"""
    <tr>
        <td style="padding:30px;">
            <h1 style="color:#8dc63f; font-size:24px; margin:0 0 20px 0;">🔐 Şifre Sıfırlama</h1>
            <p style="color:#182a1f; font-size:16px; line-height:1.6; margin:0 0 20px 0;">
                Hesabınız için şifre sıfırlama talebi aldık. Aşağıdaki kodu kullanarak şifrenizi sıfırlayabilirsiniz:
            </p>
            <div style="background-color:#f3f1e8; border-radius:8px; padding:25px; margin:20px 0; text-align:center;">
                <span style="font-size:36px; font-weight:700; color:#8dc63f; letter-spacing:8px;">{reset_code}</span>
            </div>
            <p style="color:#4b5c50; font-size:14px; margin:0 0 20px 0;">
                ⏰ Bu kod <strong>15 dakika</strong> boyunca geçerlidir.
            </p>
            <div style="background-color:#fff3cd; border-left:4px solid #e8a400; padding:15px; margin:20px 0; border-radius:4px;">
                <p style="color:#856404; font-size:13px; margin:0;">
                    ⚠️ Bu isteği siz yapmadıysanız, bu e-postayı görmezden gelin ve şifrenizi değiştirin.
                </p>
            </div>
        </td>
    </tr>
    <tr>
        <td style="padding:0 30px 30px 30px; border-top:1px solid #ece8da;">
            <p style="color:#7c8c80; font-size:12px; margin:0;">
                Bu otomatik bir e-postadır. Lütfen yanıtlamayın.
            </p>
        </td>
    </tr>
    """
    
    html = EMAIL_HEADER + content + EMAIL_FOOTER.format(year=datetime.now().year)
    return _send_email(to_email, "Şifre Sıfırlama Kodu", html)


def send_weekly_summary_email(to_email, user_id):
    """Haftalik ozet e-postasi gonder."""
    from bson import ObjectId
    user = db.users.find_one({"_id": ObjectId(user_id)})
    if not user:
        return False
    
    user_name = user.get("name", "Kullanıcı")
    week_ago = datetime.now(UTC).replace(tzinfo=None) - timedelta(days=7)
    
    # Istatistikleri topla
    farm_count = db.farms.count_documents({"user_id": user_id})
    device_count = db.devices.count_documents({"user_id": user_id})
    online_devices = db.devices.count_documents({"user_id": user_id, "status": "online"})
    week_readings = db.sensor_readings.count_documents({
        "metadata.user_id": user_id,
        "timestamp": {"$gte": week_ago}
    })
    unread_notifications = db.notifications.count_documents({"user_id": user_id, "read": False})
    
    # Son okumalar
    recent_readings = list(db.sensor_readings.find({
        "metadata.user_id": user_id,
        "timestamp": {"$gte": week_ago}
    }).sort("timestamp", -1).limit(5))
    
    readings_html = ""
    if recent_readings:
        readings_html = '<h3 style="color:#234030;font-size:16px;margin:20px 0 15px 0;">📊 Son Okumalar</h3><table width="100%" cellpadding="8" cellspacing="0" style="background-color:#f3f1e8;border-radius:8px;">'
        readings_html += '<tr style="background-color:#8dc63f;"><th style="color:#fff;font-size:12px;">Tarih</th><th style="color:#fff;font-size:12px;">Sıcaklık</th><th style="color:#fff;font-size:12px;">Nem</th><th style="color:#fff;font-size:12px;">Toprak</th></tr>'
        for r in recent_readings:
            ts = r.get("timestamp")
            ts_str = ts.strftime("%d/%m %H:%M") if isinstance(ts, datetime) else "-"
            temp = r.get("temperature", "-")
            hum = r.get("humidity", "-")
            soil = r.get("soil_moisture", "-")
            readings_html += f'<tr><td style="font-size:12px;">{ts_str}</td><td style="font-size:12px;">{temp}°C</td><td style="font-size:12px;">{hum}%</td><td style="font-size:12px;">{soil}%</td></tr>'
        readings_html += "</table>"
    else:
        readings_html = '<p style="color:#7c8c80;font-size:14px;">Bu hafta kayıtlı okuma bulunamadı.</p>'
    
    notif_banner = ""
    if unread_notifications > 0:
        notif_banner = f'<div style="background-color:#fff3cd;border-left:4px solid #e8a400;padding:15px;margin:20px 0;border-radius:4px;"><p style="color:#856404;font-size:13px;margin:0;">🔔 {unread_notifications} okunmamış bildiriminiz var.</div>'
    
    content = f"""
    <tr>
        <td style="padding:30px;">
            <h1 style="color:#8dc63f; font-size:24px; margin:0 0 10px 0;">📊 Haftalık Özet</h1>
            <p style="color:#7c8c80; font-size:14px; margin:0 0 20px 0;">Merhaba {user_name}, işte bu haftanızın özeti:</p>
            
            <table width="100%" cellpadding="15" cellspacing="0" style="background-color:#f3f1e8; border-radius:8px; margin-bottom:20px;">
                <tr>
                    <td width="25%" style="text-align:center;">
                        <p style="font-size:28px; font-weight:700; color:#8dc63f; margin:0;">{farm_count}</p>
                        <p style="font-size:12px; color:#7c8c80; margin:5px 0 0 0;">Çiftlik</p>
                    </td>
                    <td width="25%" style="text-align:center;">
                        <p style="font-size:28px; font-weight:700; color:#8dc63f; margin:0;">{device_count}</p>
                        <p style="font-size:12px; color:#7c8c80; margin:5px 0 0 0;">Cihaz</p>
                    </td>
                    <td width="25%" style="text-align:center;">
                        <p style="font-size:28px; font-weight:700; color:#4caf50; margin:0;">{online_devices}</p>
                        <p style="font-size:12px; color:#7c8c80; margin:5px 0 0 0;">Online</p>
                    </td>
                    <td width="25%" style="text-align:center;">
                        <p style="font-size:28px; font-weight:700; color:#5b9bd5; margin:0;">{week_readings}</p>
                        <p style="font-size:12px; color:#7c8c80; margin:5px 0 0 0;">Okuma</p>
                    </td>
                </tr>
            </table>
            
            {readings_html}
            
            {notif_banner}
        </td>
    </tr>
    <tr>
        <td style="padding:0 30px 30px 30px; border-top:1px solid #ece8da; text-align:center;">
            <a href="#" style="display:inline-block; background-color:#8dc63f; color:#ffffff; text-decoration:none; padding:12px 30px; border-radius:8px; font-weight:600; margin-top:15px;">Panele Git</a>
        </td>
    </tr>
    """
    
    html = EMAIL_HEADER + content + EMAIL_FOOTER.format(year=datetime.now().year)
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
    <tr>
        <td style="padding:0 30px 30px 30px; border-top:1px solid #ece8da; text-align:center;">
            <a href="#" style="display:inline-block; background-color:#8dc63f; color:#ffffff; text-decoration:none; padding:12px 30px; border-radius:8px; font-weight:600;">Detayları Gör</a>
        </td>
    </tr>
    """
    
    html = EMAIL_HEADER + content + EMAIL_FOOTER.format(year=datetime.now().year)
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
    <tr>
        <td style="padding:0 30px 30px 30px; border-top:1px solid #ece8da; text-align:center;">
            <a href="#" style="display:inline-block; background-color:#8dc63f; color:#ffffff; text-decoration:none; padding:12px 30px; border-radius:8px; font-weight:600;">Panele Git</a>
        </td>
    </tr>
    """
    
    html = EMAIL_HEADER + content + EMAIL_FOOTER.format(year=datetime.now().year)
    return _send_email(to_email, title, html)
