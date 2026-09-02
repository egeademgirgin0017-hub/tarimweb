import os
from flask import Flask, render_template, send_from_directory, redirect, request
from flask_cors import CORS
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask_wtf.csrf import CSRFProtect
from werkzeug.middleware.proxy_fix import ProxyFix
from app.core.config import Config

limiter = Limiter(
    key_func=get_remote_address,
    storage_uri=os.getenv("RATELIMIT_STORAGE_URI", "memory://"),
)

csrf = CSRFProtect()

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEMPLATE_DIR = os.path.join(BASE_DIR, "frontend", "templates")
STATIC_DIR = os.path.join(BASE_DIR, "frontend", "static")
MOBILE_DIR = os.path.join(BASE_DIR, "mobile")


def create_app():
    app = Flask(
        __name__,
        template_folder=TEMPLATE_DIR,
        static_folder=STATIC_DIR,
    )
    app.config.from_object(Config)

    # Reverse proxy (Nginx) arkasında gerçek client IP'yi kullan
    if Config.TRUST_PROXY:
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1)

    # CORS: CORS_ORIGINS verilmişse kısıtlı, yoksa geliştirme için açık
    cors_origins = (
        [o.strip() for o in Config.CORS_ORIGINS.split(",") if o.strip()]
        if Config.CORS_ORIGINS
        else "*"
    )
    CORS(app, supports_credentials=True, origins=cors_origins)
    limiter.init_app(app)
    csrf.init_app(app)

    app.config["JSON_AS_ASCII"] = False

    @app.before_request
    def force_https():
        """Üretimde http isteklerini https'e yönlendir (FORCE_HTTPS=true)."""
        if (app.config.get("FORCE_HTTPS")
                and request.headers.get("X-Forwarded-Proto", request.scheme) == "http"):
            url = request.url.replace("http://", "https://", 1)
            return redirect(url, code=301)
        return None

    # Güvenlik başlıkları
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

    # Blueprint importları
    from app.users.routes import users_bp
    from app.authentication.routes import auth_bp
    from app.devices.routes import devices_bp
    from app.sensors.routes import sensors_bp
    from app.farms.routes import farms_bp
    from app.crops.routes import crops_bp
    from app.irrigation.routes import irrigation_bp
    from app.fields import fields_bp
    from app.analytics import analytics_bp
    from app.notifications import notifications_bp
    from app.images import images_bp
    from app.weather import weather_bp
    from app.export import export_bp
    from app.admin import admin_bp
    from app.reports.routes import reports_bp
    from app.push import push_bp
    from app.excel_export.routes import excel_bp
    from app.email_templates.routes import email_bp
    from app.search import search_bp
    from app.compare import compare_bp
    from app.map import map_bp
    from app.api import register_error_handlers, register_docs_routes
    from app.models import init_db_indexes

    # API blueprints - CSRF korumasından muaf (JWT kullanılar)
    api_blueprints = [
        sensors_bp, devices_bp, users_bp, auth_bp, farms_bp,
        crops_bp, irrigation_bp, fields_bp, analytics_bp,
        notifications_bp, images_bp, weather_bp, export_bp, admin_bp, reports_bp, push_bp, excel_bp, email_bp, search_bp, compare_bp, map_bp
    ]
    for bp in api_blueprints:
        csrf.exempt(bp)
        app.register_blueprint(bp)

    register_error_handlers(app)
    register_docs_routes(app)

    # WebSocket başlat
    from app.services.websocket import init_socketio
    socketio = init_socketio(app)

    try:
        init_db_indexes()
    except Exception as exc:
        app.logger.warning("İndeks oluşturulamadı: %s", exc)

    # Kritik yapılandırma uyarıları
    if not Config.WEATHER_API_KEY:
        app.logger.warning(
            "WEATHER_API_KEY ayarlanmamis: hava durumu ve sulama onerisi "
            "calismaz (openweathermap.org ucretsiz key alinabilir)"
        )
    if not Config.SMTP_USERNAME or not Config.SMTP_PASSWORD:
        app.logger.warning(
            "SMTP ayarlanmamis: e-posta bildirimleri ve sifre sifirlama "
            "e-postasi gonderilemeyecek"
        )
    if not Config.VAPID_PUBLIC_KEY or not Config.VAPID_PRIVATE_KEY:
        app.logger.warning(
            "VAPID anahtarlari ayarlanmamis: push bildirimleri calismayacak "
            "(scripts/generate_vapid_keys.py ile uretebilirsiniz)"
        )

    # Genel uretim dogrulamasi (ek uyarilar)
    from app.core.config import validate_production_env

    for warning in validate_production_env():
        app.logger.warning("Yapilandirma uyarisi: %s", warning)

    # Zamanlanmis gorevler (haftalik/aylik e-posta, eski veri temizligi)
    if Config.SCHEDULER_ENABLED and not app.config.get("TESTING"):
        try:
            from app.services.scheduler import start_scheduler

            start_scheduler(app)
        except Exception as exc:
            app.logger.warning("Zamanlayici baslatilamadi: %s", exc)


    @app.route("/health")
    def health():
        from app.database import db
        try:
            db.command("ping")
        except Exception as e:
            return {"status": "degraded", "mongo": f"error: {str(e)}", "websocket": True}, 503
        return {"status": "ok", "mongo": "connected", "websocket": True}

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

    @app.route("/admin-takip")
    def admin_takip_page():
        """Admin takip sayfasi (kullanici/tarla/cihaz)."""
        return render_template("admin-takip.html")

    @app.route("/sifremi-unuttum")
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
        """Mobil ana sayfa (PWA)."""
        return send_from_directory(MOBILE_DIR, "index.html")

    @app.route("/manifest.json")
    def pwa_manifest():
        """PWA manifest."""
        return send_from_directory(MOBILE_DIR, "manifest.json", mimetype="application/manifest+json")

    @app.route("/sw.js")
    def service_worker():
        """Service worker."""
        return send_from_directory(MOBILE_DIR, "sw.js", mimetype="application/javascript")

    return app
