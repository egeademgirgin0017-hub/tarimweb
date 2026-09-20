"""Admin modulu ortak yardimci fonksiyonlari."""

from datetime import datetime

from bson import ObjectId
from bson.errors import InvalidId

from app.database import db


def _require_admin(user_id):
    """Admin yetkisi kontrolü."""
    try:
        user = db.users.find_one({"_id": ObjectId(user_id)})
    except (InvalidId, TypeError):
        return None
    if not user or user.get("role") != "admin":
        return None
    return user


def _serialize_device(d):
    """Cihaz dokümanını JSON'a dönüştürür."""
    dt = d.get("created_at")
    last_seen = d.get("last_seen")
    auth_at = d.get("authorized_at")
    return {
        "device_id": str(d["_id"]),
        "device_name": d.get("device_name"),
        "device_token": d.get("device_token"),
        "device_unique_id": d.get("device_id"),
        "device_type": d.get("device_type"),
        "user_id": d.get("user_id"),
        "farm_id": d.get("farm_id"),
        "location": d.get("location"),
        "city": d.get("city"),
        "district": d.get("district"),
        "status": d.get("status", "offline"),
        "authorized": d.get("authorized", True),
        "registered_by": d.get("registered_by"),
        "authorized_at": (
            auth_at.isoformat() + "Z" if isinstance(auth_at, datetime) else None
        ),
        "last_seen": (
            last_seen.isoformat() + "Z" if isinstance(last_seen, datetime) else None
        ),
        "created_at": dt.isoformat() + "Z" if isinstance(dt, datetime) else None,
    }


def _serialize_user(u):
    """Kullanıcı dokümanını JSON'a dönüştürür."""
    return {
        "user_id": str(u["_id"]),
        "name": u.get("name"),
        "email": u.get("email"),
        "city": u.get("city"),
        "role": u.get("role", "user"),
        "created_at": (
            u.get("created_at").isoformat() + "Z"
            if isinstance(u.get("created_at"), datetime)
            else None
        ),
        "last_login": (
            u.get("last_login").isoformat() + "Z"
            if isinstance(u.get("last_login"), datetime)
            else None
        ),
    }
