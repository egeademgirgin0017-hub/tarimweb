import gzip
import os

from flask import Flask
from flask import jsonify
from flask import redirect
from flask import render_template
from flask import request
from flask import send_from_directory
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
    cors_origins = (
        [o.strip() for o in Config.CORS_ORIGINS.split(",") if o.strip()]
        if Config.CORS_ORIGINS
        else "*"
    )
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

    # ── Security headers (zorunlu — tüm response'lar için) ──
    @app.after_request
    def enforce_security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault(
            "Permissions-Policy", "camera=(), microphone=(), geolocation=()"
        )
        # Content-Security-Policy sadece HTML response'lara
        if (
            "text/html" in response.content_type
            or "application/xhtml" in response.content_type
        ):
            csp = (
                "default-src 'self'; "
                "script-src 'self' 'unsafe-inline' 'unsafe-eval' https://cdn.jsdelivr.net; "
                "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
                "img-src 'self' data: blob: https:; "
                "connect-src 'self' wss: https:; "
                "font-src 'self' data:; "
                "frame-ancestors 'none'; "
                "base-uri 'self'; "
                "form-action 'self'"
            )
            response.headers.setdefault("Content-Security-Policy", csp)
        # HSTS sadece HTTPS environment'da
        if app.config.get("FORCE_HTTPS") or app.config.get("FLASK_ENV") == "production":
            response.headers.setdefault(
                "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
            )
        return response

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

    @app.before_request
    def force_https():
        if (
            app.config.get("FORCE_HTTPS")
            and request.headers.get("X-Forwarded-Proto", request.scheme) == "http"
        ):
            url = request.url.replace("http://", "https://", 1)
            return redirect(url, code=301)
        return None

    @app.after_request
    def apply_security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        if app.config.get("FORCE_HTTPS"):
            response.headers.setdefault(
                "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
            )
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

    @app.after_request
    def compress_text_responses(response):
        """Metin tabanlı yanıtları gzip ile sıkıştırır (ek bağımlılık olmadan).

        /static altındaki CSS/JS dosyaları 750 KB+ olabiliyor; gzip ile
        yaklaşık %85 küçülür. Yalnızca 1 KB üzeri metin yanıtları sıkıştırılır;
        dosya parçası (Range) ve canlı akış (event-stream) yanıtlarına
        dokunulmaz. Vary: Accept-Encoding eklenerek önbelleklerin sıkıştırılmış
        ve sıkıştırılmamış yanıtları karıştırması engellenir.
        """
        if "gzip" not in request.headers.get("Accept-Encoding", ""):
            return response
        if not (200 <= response.status_code < 300):
            return response
        if response.headers.get("Content-Encoding"):
            return response
        if request.headers.get("Range"):
            return response
        content_type = (response.headers.get("Content-Type") or "").lower()
        if "text/event-stream" in content_type:
            return response
        if not any(
            marker in content_type
            for marker in (
                "text/",
                "application/json",
                "application/javascript",
                "application/xml",
                "application/manifest+json",
                "image/svg+xml",
            )
        ):
            return response
        # Statik dosya yanitlari (send_file) direct_passthrough modundadir;
        # get_data() bu modda RuntimeError firlatir. Once passthrough'i kapatip
        # govdeyi bellege aliyoruz (gzip icin ham tama ihtiyacimiz var).
        response.direct_passthrough = False
        raw = response.get_data()
        if len(raw) < 1024:
            return response
        compressed = gzip.compress(raw, compresslevel=6)
        if len(compressed) >= len(raw):
            return response
        response.set_data(compressed)
        response.headers["Content-Encoding"] = "gzip"
        response.headers["Content-Length"] = str(len(compressed))
        if "accept-encoding" not in (response.headers.get("Vary") or "").lower():
            response.headers.add("Vary", "Accept-Encoding")
        return response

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
        except PyMongoError as e:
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

    # /admin ve /admin/login app/admin/web.py içindeki admin_web_bp
    # blueprint'i (url_prefix="/admin") tarafından serve ediliyor

    @app.route("/admin")
    def admin_redirect():
        """Eski /admin linklerini yeni dashboard'a yönlendir."""
        return redirect("/admin/dashboard")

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
        # Ana web PWA manifest'i once frontend/static'te aranir (mobil klasor
        # fallback olarak kalir). Boylece tek endpoint, iki hedef.
        web_manifest = os.path.join(BASE_DIR, "frontend", "static", "manifest.json")
        if os.path.isfile(web_manifest):
            return send_from_directory(
                os.path.join(BASE_DIR, "frontend", "static"),
                "manifest.json",
                mimetype="application/manifest+json",
            )
        return send_from_directory(
            MOBILE_DIR, "manifest.json", mimetype="application/manifest+json"
        )

    @app.route("/sw.js")
    def service_worker():
        web_sw = os.path.join(BASE_DIR, "frontend", "static", "sw.js")
        directory = (
            os.path.join(BASE_DIR, "frontend", "static")
            if os.path.isfile(web_sw)
            else MOBILE_DIR
        )
        resp = send_from_directory(
            directory, "sw.js", mimetype="application/javascript"
        )
        # SW kok scope'ta calisabilsin
        resp.headers["Service-Worker-Allowed"] = "/"
        resp.headers["Cache-Control"] = "no-cache"
        return resp

    # ── Mobil PWA (mobile/) ayri alt yollarla servis edilir ──
    @app.route("/mobile/manifest.json")
    def mobile_manifest():
        return send_from_directory(
            MOBILE_DIR, "manifest.json", mimetype="application/manifest+json"
        )

    @app.route("/mobile/sw.js")
    def mobile_service_worker():
        resp = send_from_directory(
            MOBILE_DIR, "sw.js", mimetype="application/javascript"
        )
        resp.headers["Service-Worker-Allowed"] = "/mobile"
        resp.headers["Cache-Control"] = "no-cache"
        return resp

    return app
