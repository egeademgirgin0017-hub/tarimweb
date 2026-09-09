"""
TOPRAK - Admin Web UI Blueprint (/admin/*)
Admin paneli HTML sayfaları.
"""

from datetime import UTC, datetime

from functools import wraps

from flask import Blueprint, current_app, redirect, render_template, request, session, url_for

from app.admin import _require_admin
from app.core.security import decode_token
from app.database import db

admin_web_bp = Blueprint("admin_web", __name__, url_prefix="/admin")


def _current_admin_from_request():
    """JWT cookie (veya Bearer header) ile admin kullanıcısını getir."""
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
    return _require_admin(payload.get("user_id"))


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


def _get_current_user():
    """Oturumdaki kullanıcıyı getir (session veya JWT cookie)."""
    user_id = session.get("user_id")
    if user_id:
        try:
            return db.users.find_one({"_id": user_id})
        except Exception:
            pass
    # Session yoksa JWT cookie fallback
    return _current_admin_from_request()


@admin_web_bp.route("/")
@admin_web_bp.route("/login", methods=["GET"])
def admin_login_page():
    """Admin giriş sayfası."""
    user = _get_current_user()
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


@admin_web_bp.route("/logout")
def admin_logout():
    """Admin çıkış yap - JWT cookie'yi sil ve login'e yönlendir."""
    session.clear()
    response = redirect("/admin/login")
    response.delete_cookie(current_app.config.get("JWT_COOKIE_NAME", "token"))
    return response
