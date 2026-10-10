"""TOPRAK - Kritik alarm endpoint'i (app/api/alert_routes.py).

POST /api/alerts — Kritik alarmları ayrı bir endpoint'den kabul eder.
Kritik alarmlar normallerde 1-2 saniyede gönderilir (P0).
İstenmeyen alanlar yoktur; sadece gerekli alanları kabul edin.
"""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Any
from typing import Dict

from bson.errors import InvalidId
from flask import Blueprint
from flask import jsonify
from flask import request
from pymongo.errors import PyMongoError

from app.core.security import device_auth_required  # (§13.1)
from app.database import db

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
        "event_id": f"evt-{datetime.utcnow().timestamp()}",
        "event_type": event_type,
        "severity": severity,
        "message": message,
        "timestamp": datetime.utcnow(),
        "location": data.get("location", None),
        "value": data.get("value", None),
        "threshold": data.get("threshold", None),
        "created_at": datetime.utcnow(),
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
