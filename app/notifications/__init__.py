"""Bildirim modülü. Kullanıcıya ait bildirimlerin listelenmesi ve okunması."""

from datetime import datetime

from flask import Blueprint
from flask import jsonify
from flask import request

from app.core.security import user_auth_required
from app.database import db
from app.utilities import parse_object_id

notifications_bp = Blueprint("notifications", __name__, url_prefix="/api/notifications")


def _as_json(doc):
    doc = dict(doc)
    doc["_id"] = str(doc["_id"])
    if isinstance(doc.get("created_at"), datetime):
        doc["created_at"] = doc["created_at"].isoformat() + "Z"
    return doc


@notifications_bp.route("", methods=["GET"])
@user_auth_required
def list_notifications():
    """Kullanıcının bildirimlerini en yeni önce sıralar.

    Query: limit (varsayılan 50), unread_only=true|1 filtreleme.
    """
    try:
        limit = min(max(int(request.args.get("limit", 50)), 1), 100)
    except (TypeError, ValueError):
        limit = 50

    query = {"user_id": request.user_id}
    if request.args.get("unread_only") in ("1", "true", "True"):
        query["read"] = False

    notifications = list(
        db.notifications.find(query).sort("created_at", -1).limit(limit)
    )
    unread = db.notifications.count_documents(
        {"user_id": request.user_id, "read": False}
    )

    return (
        jsonify(
            {
                "count": len(notifications),
                "unread": unread,
                "notifications": [_as_json(n) for n in notifications],
            }
        ),
        200,
    )


@notifications_bp.route("/<notification_id>", methods=["PATCH"])
@user_auth_required
def update_notification(notification_id):
    """Bildirimi okundu/okunmadı olarak işaretler (read: true|false)."""
    oid = parse_object_id(notification_id)
    if oid is None:
        return jsonify({"error": "Bildirim bulunamadı"}), 404

    notification = db.notifications.find_one({"_id": oid, "user_id": request.user_id})
    if not notification:
        return jsonify({"error": "Bildirim bulunamadı"}), 404

    data = request.get_json(silent=True) or {}
    if "read" in data:
        db.notifications.update_one(
            {"_id": oid}, {"$set": {"read": bool(data["read"])}}
        )
        notification["read"] = bool(data["read"])

    return jsonify(_as_json(notification)), 200


@notifications_bp.route("/read-all", methods=["POST"])
@user_auth_required
def mark_all_read():
    """Kullanıcının tüm bildirimlerini okundu olarak işaretler."""
    result = db.notifications.update_many(
        {"user_id": request.user_id, "read": False},
        {"$set": {"read": True}},
    )
    return jsonify({"modified": result.modified_count}), 200
