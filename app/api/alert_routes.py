"""TOPRAK - Kritik alarm endpoint'i (app/api/alert_routes.py).

POST /api/alerts — Kritik alarmları ayrı bir endpoint'den kabul eder.
Kritik alarmlar normallerde 1-2 saniyede gönderilir (P0).
İstenmeyen alanlar yoktur; sadece gerekli alanları kabul edin.
"""

from __future__ import annotations

import logging
from datetime import UTC
from datetime import datetime
from typing import Any
from typing import Dict

from bson import ObjectId
from bson.errors import InvalidId
from flask import Blueprint
from flask import jsonify
from flask import request
from pymongo.errors import PyMongoError

from app.core.security import device_auth_required  # (§13.1)
from app.database import db
from app.services.websocket import broadcast_notification

logger = logging.getLogger(__name__)

bp = Blueprint("alert_routes", __name__, url_prefix="/api/alerts")


def _validate_alert(data: Dict[str, Any]) -> tuple[bool, str]:
    """Alert formatını doğrula."""
    required = ["device_id", "event_type", "severity", "message"]
    for field in required:
        if field not in data:
            return False, f"missing {field}"
    if data.get("severity") not in ("low", "medium", "high", "critical"):
        return False, f"invalid severity {data.get('severity')}"
    return True, ""


@bp.route("", methods=["POST"])
@device_auth_required
def create_alert():
    """
    KRITK ALARMI KAYDET
    """
    data = request.get_json(silent=True) or {}
    is_valid, reason = _validate_alert(data)
    if not is_valid:
        return jsonify({"error": f"invalid alert: {reason}"}), 400

    device_id = data["device_id"]
    event_type = data["event_type"]
    severity = data["severity"]
    message = data["message"]

    # Critical event collection (§12)
    event_doc = {
        "device_id": device_id,
        "event_id": f"evt-{datetime.now(UTC).timestamp()}",
        "event_type": event_type,
        "severity": severity,
        "message": message,
        "timestamp": datetime.now(UTC),
        "location": data.get("location", None),
        "value": data.get("value", None),
        "threshold": data.get("threshold", None),
        "created_at": datetime.now(UTC),
    }

    try:
        result = db.critical_events.insert_one(event_doc)
        # Push alarm notification (optional)
        logger.warning(
            "Critical event created: device=%s event=%s severity=%s",
            device_id,
            event_type,
            severity,
        )
        return (
            jsonify(
                {
                    "message": "alert created",
                    "alert_id": str(result.inserted_id),
                    "event": event_doc,
                }
            ),
            201,
        )
    except (
        PyMongoError,
        TypeError,
        ValueError,
        KeyError,
        AttributeError,
    ) as exc:
        logger.exception("alert insert failed: %s", exc)
        return jsonify({"error": "server error"}), 500


@bp.route("/summary", methods=["GET"])
def alert_summary():
    """Son 24 saatin alarm özeti (dashboard)."""
    from datetime import timedelta

    since = datetime.now(UTC) - timedelta(hours=24)
    try:
        cursor = db.critical_events.find({"created_at": {"$gte": since}})
        alerts = list(cursor)
    except PyMongoError as exc:
        logger.exception("alert summary failed: %s", exc)
        return jsonify({"error": "server error"}), 500

    alert_types: Dict[str, int] = {}
    critical_count = 0
    warning_count = 0
    for alert in alerts:
        at = alert.get("event_type") or alert.get("alert_type") or "unknown"
        alert_types[at] = alert_types.get(at, 0) + 1
        severity = alert.get("severity")
        if severity == "critical":
            critical_count += 1
        elif severity in ("warning", "medium", "high"):
            warning_count += 1

    return (
        jsonify(
            {
                "success": True,
                "message": "Alert summary for last 24 hours",
                "data": {
                    "total_alerts_24h": len(alerts),
                    "alert_types": alert_types,
                    "critical_count": critical_count,
                    "warning_count": warning_count,
                },
            }
        ),
        200,
    )


@bp.route("", methods=["GET"])
@device_auth_required
def list_alerts():
    """Kritik alarmları listele (son 500 kayıt, en yeni önce)."""
    try:
        limit = int(request.args.get("limit", 50))
    except (TypeError, ValueError):
        limit = 50
    limit = max(1, min(limit, 500))

    device_id = request.args.get("device_id")
    severity = request.args.get("severity")
    unread_only = request.args.get("unread_only", "false").lower() == "true"

    query: Dict[str, Any] = {}
    if device_id:
        query["device_id"] = device_id
    if severity:
        query["severity"] = severity
    if unread_only:
        query["read"] = {"$ne": True}

    cursor = db.critical_events.find(query).sort("timestamp", -1).limit(limit)
    alerts = []
    for doc in cursor:
        alerts.append(
            {
                "_id": str(doc.get("_id", "")),
                "device_id": doc.get("device_id"),
                "event_type": doc.get("event_type"),
                "severity": doc.get("severity"),
                "message": doc.get("message"),
                "location": doc.get("location"),
                "value": doc.get("value"),
                "threshold": doc.get("threshold"),
                "timestamp": (
                    doc.get("timestamp").isoformat() if doc.get("timestamp") else None
                ),
                "created_at": (
                    doc.get("created_at").isoformat() if doc.get("created_at") else None
                ),
                "read": doc.get("read", False),
            }
        )
    return jsonify({"alerts": alerts, "count": len(alerts)}), 200


@bp.route("/<alert_id>/read", methods=["PATCH"])
@device_auth_required
def mark_alert_read(alert_id: str):
    """Belirli bir alarımı okundu olarak işaretle."""
    try:
        oid = ObjectId(alert_id)
    except (InvalidId, TypeError):
        return jsonify({"error": "invalid alert id"}), 400

    try:
        result = db.critical_events.update_one(
            {"_id": oid}, {"$set": {"read": True, "read_at": datetime.now(UTC)}}
        )
        if result.matched_count == 0:
            return jsonify({"error": "alert not found"}), 404

        # WebSocket ile real-time bildirim
        broadcast_notification(
            "system",
            {
                "type": "alert_read",
                "alert_id": alert_id,
                "message": "Alarm okundu olarak işaretlendi",
            },
        )
        return jsonify({"message": "alert marked as read", "alert_id": alert_id}), 200
    except PyMongoError as exc:
        logger.exception("mark alert read failed: %s", exc)
        return jsonify({"error": "server error"}), 500


@bp.route("/<alert_id>", methods=["DELETE"])
@device_auth_required
def delete_alert(alert_id: str):
    """Belirli bir alarımı sil."""
    try:
        oid = ObjectId(alert_id)
    except (InvalidId, TypeError):
        return jsonify({"error": "invalid alert id"}), 400

    try:
        result = db.critical_events.delete_one({"_id": oid})
        if result.deleted_count == 0:
            return jsonify({"error": "alert not found"}), 404
        return jsonify({"message": "alert deleted", "alert_id": alert_id}), 200
    except PyMongoError as exc:
        logger.exception("delete alert failed: %s", exc)
        return jsonify({"error": "server error"}), 500
