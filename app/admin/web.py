"""
TOPRAK - Admin Web UI Blueprint (/admin/*)
Admin paneli HTML sayfaları.
"""
from datetime import UTC, datetime
from flask import Blueprint, render_template, session, redirect, url_for, request

from app.core.security import user_auth_required
from app.database import db
from app.admin import _require_admin

admin_web_bp = Blueprint("admin_web", __name__)


def _get_current_user():
    """Oturumdaki kullanıcıyı getir."""
    user_id = session.get("user_id")
    if not user_id:
        return None
    try:
        return db.users.find_one({"_id": user_id})
    except Exception:
        return None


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
@user_auth_required
def admin_dashboard():
    """Admin dashboard sayfası."""
    user = _require_admin(request.user_id)
    if not user:
        return redirect("/admin/login")

    # İstatistikler
    total_users = db.users.count_documents({})
    total_farms = db.farms.count_documents({})
    total_devices = db.devices.count_documents({})
    recent_users = list(
        db.users.find().sort("created_at", -1).limit(10)
    )
    recent_devices = list(
        db.devices.find().sort("registered_at", -1).limit(5)
    )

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


@admin_web_bp.route("/logout")
def admin_logout():
    """Admin çıkış yap."""
    session.clear()
    return redirect("/admin/login")
