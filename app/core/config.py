import os

from dotenv import load_dotenv

load_dotenv()


class Config:
    # MongoDB
    MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017/")
    MONGO_DB_NAME = os.getenv("MONGO_DB_NAME", "tarim_web")

    # Security — geliştirmede varsayılan; production'da validate_config fail-fast.
    SECRET_KEY = os.getenv("SECRET_KEY") or "dev-secret-change-me"

    # Ortam: development | production
    # Not: Flask 3.x FLASK_ENV ortam degiskenini app.config'e kopyalamaz; bu
    # yüzden degeri burada okuyup app.config["FLASK_ENV"] olarak kullanilabilir
    # hale getiriyoruz (security header + uretim fail-fast kontrolleri buna baglidir).
    FLASK_ENV = os.getenv("FLASK_ENV", "development")

    # Test modu: create_app cagrilmadan once TESTING env ile aktif edilir
    # (rate limiter kisilmalari ve e-posta akislari icin).
    TESTING = os.getenv("TESTING", "false").lower() == "true"

    # CSRF: API JWT (Authorization header) tabanli oldugu icin varsayilan global
    # CSRF kontrolu KAPALI. Cookie/session tabanli form endpoint'lerinde
    # gorunum uzerinde @csrf.protect() ile opt-in olarak acilir.
    WTF_CSRF_CHECK_DEFAULT = False
    WTF_CSRF_ENABLED = True

    # Redis cache servisi
    REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
    # Cache anahtar on eki. Varsayilan uretim degeri degismez; izole test/E2E
    # kosulari benzersiz bir deger vererek yalnizca kendi anahtarlarini
    # temizleyebilir (paylasilan Redis DB'de veri silmeden).
    CACHE_KEY_NAMESPACE = os.getenv("CACHE_KEY_NAMESPACE", "tarimplatform")

    # Rate-limit depolaması: ÜRETİMDE MUTLAKA REDİS KULLANIN!
    # Çoklu worker'da rate limit sayılarının paylaşılması için gereklidir.
    # Varsayılan memory:// yalnızca geliştirme/test içindir; production'da
    # validate_config() memory:// değerini fail-fast reddeder. Böylece env
    # değişkeni unutulursa limiter sessizce süreç-içi sayaca düşmez.
    # Örnek: redis://redis:6379/1 (Docker) veya redis://localhost:6379/1
    RATELIMIT_STORAGE_URI = os.getenv("RATELIMIT_STORAGE_URI", "memory://")

    # Flask-Limiter varsayılan limitleri (tüm endpoint'ler için)
    RATELIMIT_DEFAULT = os.getenv("RATELIMIT_DEFAULT", "100 per minute, 20 per second")

    # Flask-Limiter depolama anahtarı öneki. Boş varsayılan mevcut üretim
    # davranışını korur (flask-limiter varsayılanı da boştur); izole test
    # koşuları benzersiz bir önek vererek anahtarlarını ayırabilir.
    RATELIMIT_KEY_PREFIX = os.getenv("RATELIMIT_KEY_PREFIX", "")

    # Rate limit yanıt başlıkları (X-RateLimit-*) istemcilere gönderilsin
    RATELIMIT_HEADERS_ENABLED = (
        os.getenv("RATELIMIT_HEADERS_ENABLED", "true").lower() == "true"
    )

    # CORS: üretimde virgülle ayrılmış origin listesi verin
    CORS_ORIGINS = os.getenv("CORS_ORIGINS", "")

    # Nginx gibi reverse proxy arkasında gerçek client IP'sine güven
    # ÜRETİMDE MUTLAKA true YAPIN! Aksi halde tüm kullanıcılar aynı IP'den görünür.
    TRUST_PROXY = os.getenv("TRUST_PROXY", "false").lower() == "true"

    # JWT httpOnly cookie ayarları
    SESSION_COOKIE_SECURE = (
        os.getenv("SESSION_COOKIE_SECURE", "false").lower() == "true"
    )
    SESSION_COOKIE_HTTPONLY = (
        os.getenv("SESSION_COOKIE_HTTPONLY", "true").lower() == "true"
    )
    SESSION_COOKIE_SAMESITE = os.getenv("SESSION_COOKIE_SAMESITE", "Lax")

    # Genel adres (e-posta dogrulama linkleri icin)
    PUBLIC_BASE_URL = os.getenv("PUBLIC_BASE_URL", "http://127.0.0.1:5000")
    FORCE_HTTPS = os.getenv("FORCE_HTTPS", "false").lower() == "true"
    JWT_COOKIE_NAME = os.getenv("JWT_COOKIE_NAME", "token")

    # JWT süreleri
    JWT_ACCESS_HOURS = int(os.getenv("JWT_ACCESS_HOURS", "2"))
    JWT_REFRESH_DAYS = int(os.getenv("JWT_REFRESH_DAYS", "30"))

    # İstek boyutu üst sınırı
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
    SOCKETIO_MESSAGE_QUEUE = os.getenv("SOCKETIO_MESSAGE_QUEUE", "")

    # Web Push (VAPID)
    VAPID_PUBLIC_KEY = os.getenv("VAPID_PUBLIC_KEY", "")
    VAPID_PRIVATE_KEY = os.getenv("VAPID_PRIVATE_KEY", "")
    VAPID_SUBJECT = os.getenv("VAPID_SUBJECT", "mailto:info@toprak.example")

    # Zamanlanmis ozet e-postalar
    SCHEDULER_ENABLED = os.getenv("SCHEDULER_ENABLED", "true").lower() == "true"

    # Logging & log rotation
    LOG_DIR = os.getenv("LOG_DIR", "logs")
    LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")


def validate_config():
    """Üretim için kritik env degiskenlerini dogrula.

    Returns:
        list[str]: Eksik/uyari mesajlari (bos liste = sorun yok).
    """
    warnings = []

    # Üretimde zayıf/varsayılan SECRET_KEY sert hatadır (fail-fast).
    if Config.FLASK_ENV == "production" and Config.SECRET_KEY in (
        None,
        "",
        "dev-secret-change-me",
        "tarim-platform-secret-key-256-bit-prod-CHANGE-ME-IN-PRODUCTION-32bytes",
    ):
        raise RuntimeError(
            "SECRET_KEY uretim modunda (FLASK_ENV=production) varsayilan olamaz. "
            'Rastgele deger uretin: python -c "import secrets; print(secrets.token_hex(32))"'
        )

    # Üretimde CORS_ORIGINS bos birakilamaz: bos deger CORS'u "*" yapar, yani
    # kimlik bilgisi tasıyan istekler her origin'den kabul edilir (fail-fast).
    if Config.FLASK_ENV == "production" and not Config.CORS_ORIGINS:
        raise RuntimeError(
            "CORS_ORIGINS uretim modunda bos birakilamaz — aksi halde CORS '*' olur ve "
            "supports_credentials ile her origin'den kimlik tasıyan istek kabul edilir. "
            "Arayuz ayni origin'den servis ediliyorsa tek bir origin yeterli, "
            "ornek: CORS_ORIGINS=https://sizin-domaininiz.com"
        )

    # Üretimde CORS_ORIGINS içinde "*" olamaz: wildcard tüm originleri açar.
    if Config.FLASK_ENV == "production" and "*" in Config.CORS_ORIGINS:
        raise RuntimeError(
            "CORS_ORIGINS uretim modunda '*' içeremez — wildcard origin, "
            "kimlik bilgisi tasiyici istekleri her kaynaktan acabilir."
        )

    # Üretimde cookie güvenliği zorunludur.
    if Config.FLASK_ENV == "production":
        if not Config.SESSION_COOKIE_SECURE:
            raise RuntimeError(
                "SESSION_COOKIE_SECURE uretim modunda true olmalı — HTTPS zorunludur."
            )
        if not Config.SESSION_COOKIE_HTTPONLY:
            raise RuntimeError(
                "SESSION_COOKIE_HTTPONLY uretim modunda true olmalı — JS erişimi engellenmeli."
            )
        if Config.SESSION_COOKIE_SAMESITE not in ("Lax", "Strict", "None"):
            raise RuntimeError(
                "SESSION_COOKIE_SAMESITE uretim modunda Lax/Strict/None olmalı."
            )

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
    if Config.FLASK_ENV == "production" and Config.RATELIMIT_STORAGE_URI.startswith(
        "memory"
    ):
        raise RuntimeError(
            "RATELIMIT_STORAGE_URI=memory:// production'da kabul edilemez! "
            "Coklu worker'da rate limit paylasilmaz, lutfen redis:// ayarlayin."
        )
    elif Config.RATELIMIT_STORAGE_URI.startswith("memory"):
        warnings.append(
            "RATELIMIT_STORAGE_URI=memory://: Coklu worker'da rate limit "
            "paylasilmaz, uretimde redis:// kullanin."
        )
    if not Config.TRUST_PROXY:
        warnings.append(
            "TRUST_PROXY=false: Reverse proxy arkasindayken true yapin, "
            "aksi halde tum kullanici ayni IP'den gorunur."
        )
    if Config.SECRET_KEY in (None, "", "dev-secret-change-me"):
        warnings.append(
            "SECRET_KEY varsayilan degerde: Guvenlik icin rastgele bir "
            'deger girin (python -c "import secrets; print(secrets.token_hex(32))").'
        )
    if not Config.VAPID_PUBLIC_KEY or not Config.VAPID_PRIVATE_KEY:
        warnings.append(
            "VAPID anahtarlari eksik: Push bildirimleri calismayacak. "
            "VAPID_PUBLIC_KEY ve VAPID_PRIVATE_KEY ayarlayin."
        )
    if not Config.SMTP_USERNAME or not Config.SMTP_PASSWORD:
        warnings.append("SMTP bilgileri eksik: E-posta bildirimleri gonderilemeyecek.")
    if not Config.WEATHER_API_KEY:
        warnings.append("WEATHER_API_KEY eksik: Hava durumu ozellikleri calismayacak.")

    return warnings
