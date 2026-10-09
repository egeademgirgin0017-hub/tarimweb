"""
TOPRAK - Admin Web UI Blueprint (/admin/*)
Admin paneli HTML sayfaları.
"""

from datetime import timedelta
from functools import wraps

from flask import Blueprint
from flask import current_app
from flask import jsonify
from flask import redirect
from flask import render_template
from flask import request
from flask import session
from pymongo.errors import PyMongoError
from redis.exceptions import RedisError

from app.admin import _require_admin
from app.admin import _require_yonetici
from app.admin.helpers import YONETICI_ROLE
from app.core.security import decode_token
from app.database import db
from app.database import db_instance

admin_web_bp = Blueprint("admin_web", __name__, url_prefix="/admin")


def _current_user_id_from_request():
    """JWT cookie (veya Bearer header) ile ham kullanıcı kimliğini getir."""
    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        token = auth_header.split(" ", 1)[1]
    else:
        token = request.cookies.get(current_app.config.get("JWT_COOKIE_NAME", "token"))
    if not token:
        return None
    payload = decode_token(token)
    if not payload or payload.get("type") == "refresh":
        return None
    return payload.get("user_id")


def _current_admin_from_request():
    """JWT ile admin (veya miras alan yönetici) kullanıcısını getir."""
    user_id = _current_user_id_from_request()
    if not user_id:
        return None
    return _require_admin(user_id)


def _current_yonetici_from_request():
    """JWT ile yönetici (en üst rol) kullanıcısını getir — SADECE yönetici."""
    user_id = _current_user_id_from_request()
    if not user_id:
        return None
    return _require_yonetici(user_id)


def web_admin_required(f):
    """Admin web sayfaları için guard: yetkisiz ise login sayfasına redirect eder."""

    @wraps(f)
    def decorated(*args, **kwargs):
        user = _current_admin_from_request()
        if not user:
            return redirect("/admin/login")
        request.user_id = str(user["_id"])
        return f(user)

    return decorated


def web_yonetici_required(f):
    """Sistem Kontrol Merkezi guard'ı — SADECE "yönetici" geçer.

    Sıradan admin bile erişemez; yetkisizse login'e atılır (sayfa/davranış
    var olduğunu bile sızdırmaz).
    """

    @wraps(f)
    def decorated(*args, **kwargs):
        user = _current_yonetici_from_request()
        if not user:
            return redirect("/admin/login")
        request.user_id = str(user["_id"])
        return f(user)

    return decorated


def _get_current_user():
    """Admin kullanıcısını getir.

    Yalnız JWT cookie / Bearer header okunur. Flask ``session`` bir zamanlar
    burada bir kaynak daha gibi ele alınıyordu, ancak ``session["user_id"]``
    yazan hiçbir üretim yolu yoktu: dal her istekte JWT'ye düşüyor, ``user_id``
    ham string taşıdığı için MongoDB'de geçersiz ``_id`` filtresi üretiyordu
    ve yetki kararını iki farklı kimlik kaynağına bölüyordu. Tek kaynak: JWT.
    """
    return _current_admin_from_request()


@admin_web_bp.route("/")
@admin_web_bp.route("/login", methods=["GET"])
def admin_login_page():
    """Admin giriş sayfası."""
    user = _get_current_user()
    if user and user.get("role") == YONETICI_ROLE:
        return redirect("/admin/control")
    if user and user.get("role") == "admin":
        return redirect("/admin/dashboard")
    return render_template("admin_login.html")


@admin_web_bp.route("/dashboard")
@admin_web_bp.route("/dashboard/")
@web_admin_required
def admin_dashboard(user):
    """Admin dashboard sayfası."""

    # İstatistikler
    total_users = db.users.count_documents({})
    total_farms = db.farms.count_documents({})
    total_devices = db.devices.count_documents({})
    recent_users = list(db.users.find().sort("created_at", -1).limit(10))
    recent_devices = list(db.devices.find().sort("registered_at", -1).limit(5))

    return render_template(
        "admin_dashboard.html",
        user=user,
        stats={
            "users": total_users,
            "farms": total_farms,
            "devices": total_devices,
        },
        recent_users=recent_users,
        recent_devices=recent_devices,
    )


def _admin_page(template):
    """Admin sayfası render etmek için ortak guard + renderer."""

    @web_admin_required
    def _view(user):
        return render_template(template, user=user)

    return _view


@admin_web_bp.route("/users")
@admin_web_bp.route("/users/")
def admin_users_page():
    """Admin kullanıcı yönetimi sayfası."""
    return _admin_page("admin_users.html")()


@admin_web_bp.route("/farms")
@admin_web_bp.route("/farms/")
def admin_farms_page():
    """Admin çiftlik yönetimi sayfası."""
    return _admin_page("admin_farms.html")()


@admin_web_bp.route("/devices")
@admin_web_bp.route("/devices/")
def admin_devices_page():
    """Admin cihaz yönetimi sayfası."""
    return _admin_page("admin_devices.html")()


@admin_web_bp.route("/analytics")
@admin_web_bp.route("/analytics/")
def admin_analytics_page():
    """Admin analitik sayfası."""
    return _admin_page("admin_analytics.html")()


@admin_web_bp.route("/backup")
@admin_web_bp.route("/backup/")
def admin_backup_page():
    """Admin sistem/yedekleme sayfası."""
    return _admin_page("admin_backup.html")()


@admin_web_bp.route("/control")
@admin_web_bp.route("/control/")
@web_yonetici_required
def admin_control_page(user):
    """Sistem Kontrol Merkezi sayfası (kill-switch arayüzü).

    SADECE "yönetici" (en üst rol) erişebilir; sıradan admin bile
    giremez (guard login'e atar). Yönetici login olduğunda
    `/admin` buraya yönlendirilir.
    """
    return render_template("yonetici_kontrol.html", user=user)


def _rate_limit_stats():
    """Rate limiter (flask-limiter) durumu: Redis'teki LIMITER anahtarları."""
    try:
        import redis as redis_lib

        url = current_app.config.get("RATELIMIT_STORAGE_URI") or current_app.config.get(
            "REDIS_URL"
        )
        if not url:
            return {"available": False, "entries": []}
        client = redis_lib.Redis.from_url(url, decode_responses=True)
        entries = []
        for key in client.scan_iter("LIMITER*", count=200):
            try:
                raw = client.get(key)
                value = int(raw) if raw is not None else 0
                if not value:
                    value = int(client.zcount(key, "-inf", "+inf") or 0)
            except (RedisError, TypeError, ValueError):
                value = 0
            if value:
                entries.append({"key": key, "hits": value})
            if len(entries) >= 50:
                break
        return {"available": True, "entries": entries}
    except (ImportError, RedisError, TypeError, ValueError):
        return {"available": False, "entries": []}


@admin_web_bp.route("/audit")
@admin_web_bp.route("/audit/")
@web_admin_required
def admin_audit_page(user):
    """Admin denetim kayıtları + rate limit panosu."""
    try:
        page = max(int(request.args.get("page", 1)), 1)
    except (TypeError, ValueError):
        page = 1
    action = request.args.get("action", "")
    per_page = 50

    query = {}
    if action:
        query["action"] = action
    total = db.audit_logs.count_documents(query)
    logs = list(
        db.audit_logs.find(query)
        .sort("timestamp", -1)
        .skip((page - 1) * per_page)
        .limit(per_page)
    )
    # ObjectId -> str (şablonda güvenli gösterim için)
    for lg in logs:
        if lg.get("user_id"):
            lg["user_id"] = str(lg["user_id"])
    actions = sorted({a for a in db.audit_logs.distinct("action") if a})

    return render_template(
        "admin_audit.html",
        user=user,
        logs=logs,
        page=page,
        total=total,
        per_page=per_page,
        actions=actions,
        action_filter=action,
        rl_stats=_rate_limit_stats(),
    )


@admin_web_bp.route("/logout")
def admin_logout():
    """Admin çıkış yap - JWT cookie'yi sil ve login'e yönlendir."""
    session.clear()
    response = redirect("/admin/login")
    response.delete_cookie(current_app.config.get("JWT_COOKIE_NAME", "token"))
    return response


def _health_payload():
    """Saglik panosu icin sistem durumu verisini toplar."""
    from datetime import datetime as _dt

    from app.database import db

    status = {
        "checked_at": _dt.utcnow().isoformat(),
        "mongo": "down",
        "redis": "down",
        "devices": [],
    }
    # Not: `db` bir Collections whitelist proxy'sidir; `.client` erişimi
    # AttributeError fırlatır (AttributeError → 500, yakalanmıyordu).
    client = db_instance.client
    if client is None:
        status["mongo"] = "down"
    else:
        try:
            client.admin.command("ping")
            status["mongo"] = "ok"
        except PyMongoError:
            status["mongo"] = "down"
    try:
        from app.services.cache import cache

        cache._redis.ping()
        status["redis"] = "ok"
    except (ImportError, AttributeError, RedisError):
        status["redis"] = "down"
    try:
        cutoff = _dt.utcnow() - timedelta(minutes=15)
        recent = db.devices.count_documents({"last_seen": {"$gte": cutoff}})
        total = db.devices.count_documents({})
        status["devices"] = {
            "total": total,
            "online_15m": recent,
            "offline": max(total - recent, 0),
        }
    except PyMongoError:
        status["devices"] = {"total": 0, "online_15m": 0, "offline": 0}
    return status


@admin_web_bp.route("/health")
@web_admin_required
def admin_health_page(user):
    """Canli sistem saglik panosu."""
    return render_template("admin_health.html", user=user, health=_health_payload())


@admin_web_bp.route("/api/health")
def admin_health_api():
    """Saglik verisi JSON ( polling icin)."""
    return jsonify(_health_payload())
