import os

from flask import Flask
from flask_cors import CORS
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask_wtf.csrf import CSRFProtect
from pymongo.errors import PyMongoError
from werkzeug.middleware.proxy_fix import ProxyFix

from app.core.config import Config


def _rate_limit_key():
    """Rate limit için user_id veya IP adresi döndür."""
    from flask import g
    from flask import request

    # Authenticate kullanıcı varsa user_id kullan
    if hasattr(g, "current_user") and g.current_user:
        return str(g.current_user.get("_id", request.remote_addr))
    # Request user_id varsa (decorator set ediyorsa) onu kullan
    if hasattr(request, "user_id") and request.user_id:
        return str(request.user_id)
    # Yoksa IP adresi
    return get_remote_address()


# Rate limit storage URI: development/test varsayılan memory://,
# production zorunluluğu validate_config() içinde kontrol edilir.
_rli_uri = os.getenv("RATELIMIT_STORAGE_URI", "memory://")

limiter = Limiter(
    key_func=_rate_limit_key,
    storage_uri=_rli_uri,
    default_limits=["100 per minute", "20 per second"],
    headers_enabled=True,
    # Bos varsayilan, kutuphane varsayilanini (bos) korur; izole test/E2E
    # kosulari benzersiz bir onek vererek paylasilan Redis'te anahtar
    # carpismasini onler.
    key_prefix=os.getenv("RATELIMIT_KEY_PREFIX", ""),
)

csrf = CSRFProtect()

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEMPLATE_DIR = os.path.join(BASE_DIR, "frontend", "templates")
STATIC_DIR = os.path.join(BASE_DIR, "frontend", "static")
MOBILE_DIR = os.path.join(BASE_DIR, "mobile")

# Hangı veritabanlarının index'leri bu süreçte oluşturuldu (perf koruması)
_initialized_index_dbs: set = set()


def create_app():
    app = Flask(
        __name__,
        template_folder=TEMPLATE_DIR,
        static_folder=STATIC_DIR,
    )
    app.config.from_object(Config)

    # Merkezi logging + günlük rotasyon
    from app.core.logging import init_logging

    init_logging(
        log_dir=app.config.get("LOG_DIR", "logs"),
        level=app.config.get("LOG_LEVEL", "INFO"),
    )

    # Reverse proxy (Nginx) arkasında gerçek client IP'yi kullan
    # TRUST_PROXY=true olmalı - aksi halde tüm kullanıcılar aynı IP'den görünür
    if Config.TRUST_PROXY:
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1)

    # CORS: CORS_ORIGINS verilmişse kısıtlı, yoksa geliştirme için açık.
    # origins="*" ile supports_credentials=True bir arada kullanilamaz
    # (tarayicilar CORS hatasi verir). origin yoksa credentials kapali.
    cors_origins_list = (
        [o.strip() for o in Config.CORS_ORIGINS.split(",") if o.strip()]
        if Config.CORS_ORIGINS
        else []
    )
    allow_credentials = bool(cors_origins_list) and "*" not in cors_origins_list
    CORS(
        app,
        supports_credentials=allow_credentials,
        origins=cors_origins_list if cors_origins_list else "*",
    )
    # init_app'ten ONCE etkinlestir: flask-limiter 3.x, init aninda devre disiysa
    # after_request header hook'larini hic kaydetmiyor (test suite'te sirali
    # create_app cagrilarinda header'larin kaybolmasinin nedeni buydu)
    limiter.enabled = True
    limiter.init_app(app)
    # Test ortaminda rate limiting devre disi (hook'lar kayitli kalir,
    # testler istediginde limiter.enabled = True ile tekrar acabilir)
    if app.config.get("TESTING"):
        limiter.enabled = False
    csrf.init_app(app)

    # Initialize cache service
    from app.services.cache import cache

    cache.init_app(app)

    # Initialize monitoring service

    from app.services.monitoring import metrics

    metrics.init_app(app)

    # Initialize request logging middleware
    from app.core.middleware import init_middleware

    init_middleware(app)

    # ── Security headers (tek katman — tüm response'lar için) ──
    from app.core.hooks import register_security_headers

    register_security_headers(app)

    # ── Veritabanı index'lerini otomatik oluştur (eksik olursa) ──
    from app.database import db_instance

    db_instance.init_app(app)
    db_instance.ensure_indexes(app)

    # ── Konfigürasyon validasyonu (production'da kritik eksikleri yakalar) ──
    from app.core.config import validate_config

    # Not: Üretimde zayıf SECRET_KEY / boş CORS_ORIGINS konfigurasyonu
    # validate_config() içinde RuntimeError ile fail-fast yapar (tek kaynak);
    # burada yalnızca kritik olmayan uyarılar loglanır.
    config_warnings = validate_config()
    if app.config.get("FLASK_ENV") == "production":
        for warning in config_warnings:
            app.logger.warning("Kritik konfig uyarisi: %s", warning)
    else:
        for warning in config_warnings:
            app.logger.info("Konfig uyari: %s", warning)

    # Swagger / API Docs UI (flasgger). init_app sırasında hatırlatma:
    # testlerde flasgger import zorunluluğu olmamalı; hata loglanır.
    try:
        from app.api.spec import init_swagger

        init_swagger(app)
    except (
        ImportError,
        AttributeError,
        RuntimeError,
        TypeError,
        ValueError,
    ) as _exc:
        app.logger.warning("Swagger init atlandı: %s", _exc)

    # Initialize WebSocket (SocketIO) - gerçek zamanlı veri akışı
    from app.services.websocket import init_socketio

    init_socketio(app)

    # App start time for uptime tracking
    import time as _time

    app_start_time = _time.time()

    from app.core.hooks import register_force_https

    register_force_https(app)

    from app.core.hooks import register_compression

    register_compression(app)

    # Register all blueprints
    from app.routes import register_blueprints

    register_blueprints(app)

    # Initialize MongoDB indexes
    # Not: Index'ler veritabani başina yalnızca BIR KEZ oluşturulur.
    # create_app() testlerde her test icin çağrıldığından, 50+ create_index
    # cagrisini her seferinde yeniden yapmak test suite'ini cok yavaslatir.
    try:
        from app.database import db_instance as _db_inst
        from app.models import init_db_indexes

        _db_name = getattr(_db_inst, "db", None)
        _db_name = getattr(_db_name, "name", None) or Config.MONGO_DB_NAME
        if _db_name not in _initialized_index_dbs:
            init_db_indexes()
            _initialized_index_dbs.add(_db_name)
        app.logger.info("MongoDB indeksleri kontrol edildi")
    except (ImportError, AttributeError, PyMongoError, TypeError, ValueError) as exc:
        app.logger.warning("MongoDB indeksleri olusturulamadi: %s", exc)

    from app.core.errors import register_error_handlers

    register_error_handlers(app)

    # Zamanlanmis gorevler
    if Config.SCHEDULER_ENABLED and not app.config.get("TESTING"):
        try:
            from app.services.scheduler import start_scheduler

            start_scheduler(app)
        except (ImportError, OSError, RuntimeError, TypeError, ValueError) as exc:
            app.logger.warning("Zamanlayici baslatilamadi: %s", exc)

    from app.core.health_routes import register_health_routes

    register_health_routes(app, app_start_time)

    from app.core.page_routes import register_page_routes

    register_page_routes(app)

    return app


app = create_app()
