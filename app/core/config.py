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