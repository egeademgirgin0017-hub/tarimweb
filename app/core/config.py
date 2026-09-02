import os
from dotenv import load_dotenv

load_dotenv()


class Config:
    MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017/")
    MONGO_DB_NAME = os.getenv("MONGO_DB_NAME", "tarim_web")
    SECRET_KEY = os.getenv("SECRET_KEY", "dev-secret-change-me")
    # Rate-limit depolaması: üretimde "redis://localhost:6379" kullanın
    RATELIMIT_STORAGE_URI = os.getenv("RATELIMIT_STORAGE_URI", "memory://")
    # CORS: üretimde virgülle ayrılmış origin listesi verin
    # (örn. "https://toprak.com,https://m.toprak.com"); boşsa tüm originler
    CORS_ORIGINS = os.getenv("CORS_ORIGINS", "")
    # Nginx gibi reverse proxy arkasında gerçek client IP'sine güven
    TRUST_PROXY = os.getenv("TRUST_PROXY", "false").lower() == "true"
    # JWT httpOnly cookie ayarları (üretimde SESSION_COOKIE_SECURE=true)
    SESSION_COOKIE_SECURE = os.getenv("SESSION_COOKIE_SECURE", "false").lower() == "true"

    # Genel adres (e-posta dogrulama linkleri icin)
    PUBLIC_BASE_URL = os.getenv("PUBLIC_BASE_URL", "http://127.0.0.1:5000")
    FORCE_HTTPS = os.getenv("FORCE_HTTPS", "false").lower() == "true"
    JWT_COOKIE_NAME = os.getenv("JWT_COOKIE_NAME", "token")
    # JWT süreleri: access kısa ömürlü, refresh uzun (kullanıcı tekrar
    # şifre girmeden oturumu tazeler → /api/authentication/refresh)
    JWT_ACCESS_HOURS = int(os.getenv("JWT_ACCESS_HOURS", "2"))
    JWT_REFRESH_DAYS = int(os.getenv("JWT_REFRESH_DAYS", "30"))
    # İstek boyutu üst sınırı: aşırı büyük yüklemeleri GridFS'ten önce keser
    MAX_CONTENT_LENGTH = 16 * 1024 * 1024  # 16 MB

    # OpenWeatherMap API
    WEATHER_API_KEY = os.getenv("WEATHER_API_KEY", "")
    WEATHER_API_URL = "https://api.openweathermap.org/data/2.5"
    
    # Bildirim ayarları
    SMTP_SERVER = os.getenv("SMTP_SERVER", "smtp.gmail.com")
    SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
    SMTP_USERNAME = os.getenv("SMTP_USERNAME", "")
    SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")
    ALERT_EMAIL = os.getenv("ALERT_EMAIL", "")
    
    # WebSocket
    SOCKETIO_ASYNC_MODE = os.getenv("SOCKETIO_ASYNC_MODE", "threading")
    # Çoklu worker ölçekleme için Redis mesaj kuyruğu (üretimde
    # "redis://redis:6379/0"); boşsa tek süreç modu
    SOCKETIO_MESSAGE_QUEUE = os.getenv("SOCKETIO_MESSAGE_QUEUE", "")

    # Web Push (VAPID): push bildirimleri icin key pair gereklidir.
    # Uretim anahtari: python -c "from pywebpush import webpush; ..." yerine
    # `npx web-push generate-vapid-keys` veya app/core/vapid_keys.py scripti
    VAPID_PUBLIC_KEY = os.getenv("VAPID_PUBLIC_KEY", "")
    VAPID_PRIVATE_KEY = os.getenv("VAPID_PRIVATE_KEY", "")
    VAPID_SUBJECT = os.getenv("VAPID_SUBJECT", "mailto:info@toprak.example")

    # Zamanlanmis ozet e-postalar (pazartesi 09:00 UTC)
    SCHEDULER_ENABLED = os.getenv("SCHEDULER_ENABLED", "true").lower() == "true"


# Zorunlu uretim env degiskenleri dogrulamasi.
# DEBUG/uygulama baslangicinda eksik kritik degerleri net sekilde bildirir.
REQUIRED_IN_PRODUCTION = [
    "SECRET_KEY",
    "MONGO_URI",
    "JWT_SECRET_KEY" if os.getenv("JWT_SECRET_KEY") else "SECRET_KEY",
]


def validate_production_env():
    """Uretim icin kritik env degiskenlerini dogrula.

    Returns:
        list[str]: Eksik/uyari mesajlari (bos liste = sorun yok).
    """
    warnings = []

    if not Config.SESSION_COOKIE_SECURE:
        warnings.append(
            "SESSION_COOKIE_SECURE=false: Uretimde HTTPS zorunludur, "
            "true olarak ayarlayin."
        )
    if not Config.CORS_ORIGINS:
        warnings.append(
            "CORS_ORIGINS bos: Tum originlere izin veriliyor, "
            "uretimde belirli originler listesi verin."
        )
    if Config.RATELIMIT_STORAGE_URI.startswith("memory"):
        warnings.append(
            "RATELIMIT_STORAGE_URI=memory://: Coklu worker'da rate limit "
            "paylasilmaz, uretimde redis:// kullanin."
        )
    if Config.SECRET_KEY in (None, "", "dev-secret-change-me"):
        warnings.append(
            "SECRET_KEY varsayilan degerde: Guvenlik icin rastgele bir "
            "deger girin (python -c \"import secrets; print(secrets.token_hex(32))\")."
        )
    if not Config.VAPID_PUBLIC_KEY or not Config.VAPID_PRIVATE_KEY:
        warnings.append(
            "VAPID anahtarlari eksik: Push bildirimleri calismayacak. "
            "VAPID_PUBLIC_KEY ve VAPID_PRIVATE_KEY ayarlayin."
        )
    if not Config.SMTP_USERNAME or not Config.SMTP_PASSWORD:
        warnings.append(
            "SMTP bilgileri eksik: E-posta bildirimleri gonderilemeyecek."
        )
    if not Config.WEATHER_API_KEY:
        warnings.append(
            "WEATHER_API_KEY eksik: Hava durumu ozellikleri calismayacak."
        )

    return warnings



# Genel adres (e-posta dogrulama linkleri icin)
PUBLIC_BASE_URL = os.getenv('PUBLIC_BASE_URL', 'http://127.0.0.1:5000')

