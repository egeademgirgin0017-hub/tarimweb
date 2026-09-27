"""Admin: audit log sorgulama."""

from flask import jsonify
from flask import request

from app.admin import admin_bp
from app.admin.helpers import _require_admin
from app.core.security import user_auth_required
from app.database import db
from app.utilities import parse_object_id
from app.utilities import to_json_safe

# --- Audit log (admin) -------------------------------------------------------


def _int_arg(name, default, minimum, maximum):
    """Sorgu argümanını güvenli int'e çevirir; bozuk girdide None döner."""
    raw = request.args.get(name)
    if raw is None or raw == "":
        return default
    try:
        value = int(raw)
    except (TypeError, ValueError):
        return None
    return max(minimum, min(value, maximum))


@admin_bp.route("/audit", methods=["GET"])
@user_auth_required
def audit_logs():
    """Audit kayitlarini listele (filtre: action, user_id, resource_type, limit, skip)."""
    if not _require_admin(request.user_id):
        return jsonify({"error": "Yetkisiz erişim"}), 403

    query = {}
    action = request.args.get("action")
    user_id = request.args.get("user_id")
    resource_type = request.args.get("resource_type")
    if action:
        query["action"] = action
    if user_id:
        # `AuditLogger.log` `user_id`'yi ObjectId olarak yazıyor; filtre string
        # yazınca hep 0 sonuç dönüyordu ("sessiz boş") — 9.21 / P0-9.
        oid = parse_object_id(user_id)
        query["user_id"] = oid if oid is not None else user_id
    if resource_type:
        query["resource_type"] = resource_type

    limit = _int_arg("limit", 50, 1, 500)
    skip = _int_arg("skip", 0, 0, 1_000_000)
    if limit is None or skip is None:
        return jsonify({"error": "limit ve skip sayısal olmalı"}), 400

    # `user_id`/`resource_id` alanları da ObjectId olabiliyor; route yalnız
    # `_id`/`timestamp` çeviriyordu → gerçek login logunda TypeError → 500.
    items = [
        to_json_safe(log)
        for log in db.audit_logs.find(query)
        .sort("timestamp", -1)
        .skip(skip)
        .limit(limit)
    ]

    total = db.audit_logs.count_documents(query)
    return jsonify({"total": total, "limit": limit, "skip": skip, "logs": items}), 200
