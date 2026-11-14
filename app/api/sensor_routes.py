"""TOPRAK - Sunucuya veri aktarımı (app/api/sensor_routes.py).

Toplu veri kabul endpoint'i (§13.1):

    POST /api/sensors/batch

Gereksinimler:
    - Kimliği doğrulanmış cihazlardan sadece kabul.
    - İstek boyutunu sınırlandır (sample: 500 mesaj / 200 KB).
    - Girdi şemasını doğrulayın (schema_version, message_type, priority).
    - Mükerrer mesajları tanıyalı (duplicate).
    - Her mesaj için kabul veya ret sonucu döndürün.
    - Kısmi başarıyı destekleyin.
    - Hata ayrıntılarını hatalı bilgi sızdırmaz.
"""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Any
from typing import Dict
from typing import List

from flask import Blueprint
from flask import jsonify
from flask import request
from pymongo.errors import PyMongoError

from app.core.security import device_auth_required  # → modül için (§13.1)
from app.core.security import user_auth_required
from app.database import db
from app.iot.models import SCHEMA_VERSION

logger = logging.getLogger(__name__)

bp = Blueprint("sensor_routes", __name__, url_prefix="/api/sensors")


@bp.route("/history", methods=["GET"])
@user_auth_required
def sensor_history():
    """Son N saatin sensör okumaları (dashboard)."""
    from datetime import UTC
    from datetime import timedelta

    from app.schemas.response import error_response
    from app.schemas.response import success_response

    try:
        hours = int(request.args.get("hours", 24))
    except (TypeError, ValueError):
        hours = 24
    hours = max(1, min(hours, 168))

    since = datetime.now(UTC).replace(tzinfo=None) - timedelta(hours=hours)
    try:
        cursor = (
            db.sensor_readings.find(
                {"timestamp": {"$gte": since}, "metadata.user_id": request.user_id}
            )
            .sort("timestamp", -1)
            .limit(100)
        )
        readings = []
        for doc in cursor:
            readings.append(
                {
                    "_id": str(doc.get("_id", "")),
                    "device_id": (doc.get("metadata") or {}).get("device_id")
                    or doc.get("device_id"),
                    "sensor_type": doc.get("sensor_type") or doc.get("type"),
                    "value": doc.get("value"),
                    "unit": doc.get("unit"),
                    "timestamp": (
                        doc.get("timestamp").isoformat()
                        if hasattr(doc.get("timestamp"), "isoformat")
                        else doc.get("timestamp")
                    ),
                }
            )
    except PyMongoError as exc:
        logger.exception("sensor history failed: %s", exc)
        return error_response("Sensör geçmişi alınamadı", 500)

    return success_response(
        data=readings,
        message="Sensor history",
        meta={"count": len(readings), "requested_hours": hours},
    )


def _validate_payload(data: Dict[str, Any]) -> tuple[bool, str]:
    """
    PAYLOAD'i doğrular. True + mesaj döner.
    """
    if "schema_version" not in data:
        return False, "missing schema_version"
    if data.get("schema_version") != SCHEMA_VERSION:
        return False, f"unsupported schema_version {data.get('schema_version')}"
    if "message_id" not in data:
        return False, "missing message_id"
    if "device_id" not in data:
        return False, "missing device_id"
    if "message_type" not in data:
        return False, "missing message_type"
    if "priority" not in data:
        return False, "missing priority"
    if "created_at" not in data:
        return False, "missing created_at"
    if "sequence_number" not in data:
        return False, "missing sequence_number"
    if "payload" not in data:
        return False, "missing payload"
    if data["priority"] not in ("P0", "P1", "P2", "P3"):
        return False, f"invalid priority {data['priority']}"
    return True, ""


@bp.route("/batch", methods=["POST"])
@device_auth_required
def batch_receive():
    """
    TOPLU VERI KAYIT I
    """
    max_records = 500
    max_bytes = 200 * 1024  # 200 KB

    try:
        limit = int(request.args.get("limit", max_records))
    except (TypeError, ValueError):
        limit = max_records
    limit = max(1, min(limit, max_records))

    content_length = request.content_length or 0
    if content_length > max_bytes:
        return jsonify({"error": "request too large", "max_bytes": max_bytes}), 413

    data = request.get_json(silent=True) or {}
    if not isinstance(data, dict):
        return jsonify({"error": "invalid JSON (expected object)"}), 400

    results: List[Dict[str, Any]] = []
    duplicate_count = accepted_count = rejected_count = 0

    # Batched acceptance process
    messages: List[Dict[str, Any]] = data.get("messages", [])
    if not isinstance(messages, list):
        messages = [data]

    for msg in messages:
        if not isinstance(msg, dict):
            results.append(
                {
                    "message_id": None,
                    "status": "rejected",
                    "error_code": "INVALID_MESSAGE",
                }
            )
            rejected_count += 1
            continue

        msg_id = msg.get("message_id") or "unknown"
        is_valid, reason = _validate_payload(msg)
        if not is_valid:
            results.append(
                {
                    "message_id": msg_id,
                    "status": "rejected",
                    "error_code": f"INVALID_PAYLOAD:{reason}",
                }
            )
            rejected_count += 1
            continue

        # Duplicate check (§9)
        existing = db.sensor_readings.find_one(
            {
                "message_id": msg["message_id"],
            },
            sort=[("timestamp", -1)],
        )
        if existing:
            results.append(
                {
                    "message_id": msg_id,
                    "status": "duplicate",
                }
            )
            duplicate_count += 1
            continue

        # Insert (idempotent)
        try:
            # Insert reading
            doc = {
                "device_id": msg["device_id"],
                "farm_id": msg.get("farm_id", ""),
                "message_id": msg["message_id"],
                "message_type": msg["message_type"],
                "priority": msg["priority"],
                "payload": msg.get("payload", {}),
                "metadata": msg.get("metadata", {}),
                "created_at": datetime.utcnow(),
            }
            db.sensor_readings.insert_one(doc)
            results.append({"message_id": msg_id, "status": "accepted"})
            accepted_count += 1
        except (
            PyMongoError,
            TypeError,
            ValueError,
            KeyError,
            AttributeError,
        ) as exc:
            logger.warning("Sensor batch insert failed: %s", exc)
            results.append(
                {
                    "message_id": msg_id,
                    "status": "rejected",
                    "error_code": "SERVER_ERROR",
                }
            )
            rejected_count += 1

    # Return partial success
    status = "success"
    if rejected_count > 0:
        status = "partial"
    if accepted_count == 0:
        status = "empty"

    return (
        jsonify(
            {
                "request_id": f"req-{datetime.utcnow().timestamp()}",
                "results": results,
                "stats": {
                    "accepted": accepted_count,
                    "duplicate": duplicate_count,
                    "rejected": rejected_count,
                    "total": len(results),
                    "status": status,
                },
            }
        ),
        200,
    )
