import os

from flask import (
    Flask,
    jsonify,
    redirect,
    render_template,
    request,
    send_from_directory,
)
from flask_cors import CORS
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask_wtf.csrf import CSRFProtect
from werkzeug.middleware.proxy_fix import ProxyFix

from app.core.config import Config


def _rate_limit_key():
    """Rate limit için user_id veya IP adresi döndür."""
    from flask import request, g

    # Authenticate kullanıcı varsa user_id kullan
    if hasattr(g, "current_user") and g.current_user:
        return str(g.current_user.get("_id", request.remote_addr))
    # Request user_id varsa (decorator set ediyorsa) onu kullan
    if hasattr(request, "user_id") and request.user_id:
        return str(request.user_id)
    # Yoksa IP adresi
    return get_remote_address()


limiter = Limiter(
    key_func=_rate_limit_key,
    storage_uri=os.getenv("RATELIMIT_STORAGE_URI", "memory://"),
    default_limits=["100 per minute", "20 per second"],
    headers_enabled=True,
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

    # CORS: CORS_ORIGINS verilmişse kısıtlı, yoksa geliştirme için açık
    cors_origins = [o.strip() for o in Config.CORS_ORIGINS.split(",") if o.strip()] if Config.CORS_ORIGINS else "*"
    CORS(app, supports_credentials=True, origins=cors_origins)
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

    # Swagger / API Docs UI (flasgger). init_app sırasında hatırlatma:
    # testlerde flasgger import zorunluluğu olmamalı; hata loglanır.
    try:
        from app.api.spec import init_swagger

        init_swagger(app)
    except Exception as _exc:  # pragma: no cover - non-critical
        app.logger.warning("Swagger init atlandı: %s", _exc)

    # Initialize MongoDB connection
    from app.database import db_instance

    db_instance.init_app(app)

    # Initialize WebSocket (SocketIO) - gerçek zamanlı veri akışı
    from app.services.websocket import init_socketio

    init_socketio(app)

    # App start time for uptime tracking
    import time as _time

    app_start_time = _time.time()

    @app.before_request
    def force_https():
        if app.config.get("FORCE_HTTPS") and request.headers.get("X-Forwarded-Proto", request.scheme) == "http":
            url = request.url.replace("http://", "https://", 1)
            return redirect(url, code=301)
        return None

    @app.after_request
    def apply_security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        if app.config.get("FORCE_HTTPS"):
            response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
        response.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'self' data: blob:; "
            "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com https://fonts.gstatic.com https://unpkg.com https://cdn.jsdelivr.net; "
            "font-src 'self' data: https://fonts.googleapis.com https://fonts.gstatic.com; "
            "script-src 'self' 'unsafe-inline' https://cdn.socket.io https://cdn.jsdelivr.net https://unpkg.com; "
            "img-src 'self' data: blob: https://tile.openstreetmap.org https://*.tile.openstreetmap.org; "
            "connect-src 'self' ws: wss: data: blob: https://fonts.googleapis.com https://fonts.gstatic.com https://cdn.jsdelivr.net https://cdn.socket.io https://unpkg.com https://tile.openstreetmap.org https://*.tile.openstreetmap.org; "
            "base-uri 'self'; form-action 'self'",
        )
        return response

    # Web UI Blueprint importları
    from app.admin import admin_bp
    from app.admin.web import admin_web_bp
    from app.analytics import analytics_bp
    from app.api.backup import backup_bp
    from app.api.docs import docs_bp
    from app.api.gdpr import gdpr_bp
    from app.api.system import system_bp
    from app.api.websocket_stats import ws_stats_bp
    from app.api.routes import api_bp
    from app.authentication.routes import auth_bp
    from app.automation.routes import automation_bp
    from app.compare import compare_bp
    from app.crops.routes import crops_bp
    from app.devices.routes import devices_bp
    from app.email_templates.routes import email_bp
    from app.excel_export.routes import excel_export_bp
    from app.export import export_bp
    from app.farms.routes import farms_bp
    from app.fields import fields_bp
    from app.images import images_bp
    from app.iot.routes import iot_bp
    from app.irrigation.routes import irrigation_bp
    from app.map import map_bp
    from app.monitoring.routes import monitoring_bp
    from app.notifications import notifications_bp
    from app.push import push_bp
    from app.reports.routes import reports_bp
    from app.search import search_bp
    from app.sensors.routes import sensors_bp
    from app.users.routes import users_bp
    from app.weather import weather_bp

    app.register_blueprint(monitoring_bp)
    app.register_blueprint(users_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(farms_bp)
    app.register_blueprint(fields_bp)
    app.register_blueprint(crops_bp)
    app.register_blueprint(devices_bp)
    app.register_blueprint(sensors_bp)
    app.register_blueprint(irrigation_bp)
    app.register_blueprint(notifications_bp)
    app.register_blueprint(weather_bp)
    app.register_blueprint(images_bp)
    app.register_blueprint(iot_bp)
    app.register_blueprint(api_bp)
    app.register_blueprint(search_bp)
    app.register_blueprint(compare_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(admin_web_bp)
    app.register_blueprint(analytics_bp)
    app.register_blueprint(reports_bp)
    app.register_blueprint(export_bp)
    app.register_blueprint(excel_export_bp)
    app.register_blueprint(map_bp)
    app.register_blueprint(push_bp)
    app.register_blueprint(automation_bp)
    app.register_blueprint(backup_bp)
    app.register_blueprint(docs_bp)
    app.register_blueprint(gdpr_bp)
    app.register_blueprint(system_bp)
    app.register_blueprint(ws_stats_bp)

    # Email şablonu endpoint'leri (/api/email/welcome, /test, /weekly-summary)
    try:
        from app.email_templates.routes import email_bp as _email_bp

        app.register_blueprint(_email_bp)
    except Exception as _exc:  # pragma: no cover - non-critical
        app.logger.warning("email_bp kayitli olamadi: %s", _exc)

    # Zorunlu üretim env değişkenleri doğrulamasi.
    from app.core.config import validate_config

    warnings = validate_config()
    for warning in warnings:
        app.logger.warning("Yapilandirma uyarisi: %s", warning)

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
    except Exception as exc:
        app.logger.warning("MongoDB indeksleri olusturulamadi: %s", exc)

    from app.core.errors import register_error_handlers

    register_error_handlers(app)

    # Zamanlanmis gorevler
    if Config.SCHEDULER_ENABLED and not app.config.get("TESTING"):
        try:
            from app.services.scheduler import start_scheduler

            start_scheduler(app)
        except Exception as exc:
            app.logger.warning("Zamanlayici baslatilamadi: %s", exc)

    @app.route("/health/detailed")
    @limiter.exempt
    def health_detailed():
        """Detaylı sağlık durumu."""
        import time

        from app.services.cache import cache
        from app.services.monitoring import HealthChecker

        detailed = HealthChecker.full_check()

        # Cache durumu
        cache_status = "healthy" if cache._enabled else "disabled"
        detailed["cache"] = {"status": cache_status}

        # Uptime
        detailed["uptime_seconds"] = round(time.time() - app_start_time, 2)

        return jsonify(detailed)

    @app.route("/health")
    @limiter.exempt
    def health():
        """Basit sağlık durumu."""
        from app.database import db_instance
        from app.services.monitoring import HealthChecker
        from app.services.websocket import socketio as _socketio

        try:
            db_instance.command("ping")
            mongo_status = {"status": "healthy"}
        except Exception as e:
            mongo_status = {"status": "unhealthy", "error": str(e)}

        redis_status = HealthChecker.check_redis()

        overall = "healthy"
        if mongo_status["status"] != "healthy":
            overall = "critical"
        elif redis_status["status"] != "healthy":
            overall = "degraded"

        ws_ready = _socketio.server is not None

        return jsonify(
            {
                "status": overall,
                "mongo": mongo_status,
                "redis": redis_status,
                "websocket": ws_ready,
            }
        )

    @app.errorhandler(404)
    def page_not_found(e):
        """404 - Sayfa bulunamadı."""
        if request.path.startswith("/api/"):
            return jsonify({"error": "Endpoint bulunamadı", "status_code": 404}), 404
        return render_template("404.html"), 404

    @app.errorhandler(500)
    def internal_server_error(e):
        """500 - Sunucu hatası."""
        if request.path.startswith("/api/"):
            return jsonify({"error": "Sunucu hatası", "status_code": 500}), 500
        return render_template("500.html"), 500

    @app.route("/")
    def index():
        return render_template("login.html")

    @app.route("/login")
    def login_page():
        return render_template("login.html")

    @app.route("/register")
    def register_page():
        return render_template("register.html")

    @app.route("/dashboard")
    def dashboard_page():
        return render_template("dashboard.html")

    @app.route("/cihazlar")
    def cihazlar_page():
        return render_template("cihazlar.html")

    @app.route("/ekim-plani")
    def ekim_plani_page():
        return render_template("ekim-plani.html")

    @app.route("/sulama")
    def sulama_page():
        return render_template("sulama.html")

    @app.route("/ayarlar")
    def ayarlar_page():
        return render_template("ayarlar.html")

    @app.route("/admin")
    def admin_page():
        return render_template("admin.html")

    @app.route("/admin/login")
    def admin_login_page():
        return render_template("admin_login.html")

    @app.route("/admin-takip")
    def admin_takip_page():
        return render_template("admin-takip.html")

    @app.route("/sifremi-unuttum")
    def forgot_page():
        return render_template("sifremi-unuttum.html")

    @app.route("/harita")
    def harita_page():
        return render_template("harita.html")

    @app.route("/karsilastirma")
    def karsilastirma_page():
        return render_template("karsilastirma.html")

    @app.route("/mobile")
    def mobile_page():
        return send_from_directory(MOBILE_DIR, "index.html")

    @app.route("/manifest.json")
    def pwa_manifest():
        return send_from_directory(MOBILE_DIR, "manifest.json", mimetype="application/manifest+json")

    @app.route("/sw.js")
    def service_worker():
        return send_from_directory(MOBILE_DIR, "sw.js", mimetype="application/javascript")

    return app
