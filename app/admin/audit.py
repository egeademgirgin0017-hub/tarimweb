"""Admin: audit log sorgulama."""

from datetime import datetime

from flask import jsonify
from flask import request

from app.admin import admin_bp
from app.admin.helpers import _require_admin
from app.core.security import user_auth_required
from app.database import db

# --- Audit log (admin) -------------------------------------------------------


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
        query["user_id"] = user_id
    if resource_type:
        query["resource_type"] = resource_type

    limit = min(int(request.args.get("limit", 50)), 500)
    skip = max(int(request.args.get("skip", 0)), 0)

    items = []
    for log in db.audit_logs.find(query).sort("timestamp", -1).skip(skip).limit(limit):
        log["_id"] = str(log["_id"])
        if isinstance(log.get("timestamp"), datetime):
            log["timestamp"] = log["timestamp"].isoformat() + "Z"
        items.append(log)

    total = db.audit_logs.count_documents(query)
    return jsonify({"total": total, "limit": limit, "skip": skip, "logs": items}), 200
