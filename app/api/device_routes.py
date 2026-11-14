"""TOPRAK - Cihaz yönetimi endpoint'i.

GET /api/devices/battery
GET /api/devices/<device_id>/sync-status
GET /api/devices/<device_id>/queue-status

Cihaz durumu ve kuyruk durumlarını sorgular.
"""

from __future__ import annotations

import logging

from bson import ObjectId
from bson.errors import InvalidId
from flask import Blueprint
from flask import request
from pymongo.errors import PyMongoError

from app.core.security import device_auth_required
from app.core.security import user_auth_required
from app.database import db
from app.iot.models import QueueState
from app.schemas.response import error_response
from app.schemas.response import success_response

logger = logging.getLogger(__name__)

bp = Blueprint("device_routes", __name__, url_prefix="/api/devices")


@bp.route("/battery", methods=["GET"])
@user_auth_required
def device_battery_summary():
    """Tüm cihazların batarya özeti (dashboard)."""
    try:
        cursor = db.devices.find(
            {"user_id": request.user_id},
            {
                "device_id": 1,
                "name": 1,
                "device_type": 1,
                "battery_level": 1,
                "status": 1,
                "last_seen": 1,
            },
        )
        battery_data = []
        for device in cursor:
            level = device.get("battery_level")
            if level is None:
                continue
            last_seen = device.get("last_seen")
            battery_data.append(
                {
                    "device_id": device.get("device_id") or str(device.get("_id", "")),
                    "name": device.get("name"),
                    "device_type": device.get("device_type"),
                    "battery_level": level,
                    "status": device.get("status", "unknown"),
                    "last_seen": (
                        last_seen.isoformat()
                        if hasattr(last_seen, "isoformat")
                        else last_seen
                    ),
                }
            )
    except PyMongoError as exc:
        logger.exception("device battery summary failed: %s", exc)
        return error_response("Batarya özeti alınamadı", 500)

    avg = (
        sum(d["battery_level"] for d in battery_data) / len(battery_data)
        if battery_data
        else 0
    )
    return success_response(
        data={
            "devices": battery_data,
            "low_battery_count": sum(
                1 for d in battery_data if d["battery_level"] < 20
            ),
            "average_battery": round(avg, 1),
        },
        message="Device battery status",
    )


@bp.route("/<device_id>/sync-status", methods=["GET"])
@device_auth_required
def sync_status(device_id: str):
    """Senkronizasyon durumu sorgusu (§13.1, örnek)."""
    try:
        oid = ObjectId(device_id)
    except (InvalidId, TypeError):
        return error_response("device not found", 404)

    device = db.devices.find_one({"_id": oid})
    if not device:
        return error_response("device not found", 404)

    # Queue stats
    queue_stats = db.local_buffer.count_documents(
        {
            "device_id": device_id,
            "state": {"$ne": QueueState.ACKNOWLEDGED.value},
        }
    )

    return success_response(
        data={
            "device_id": device_id,
            "profile_id": device.get("profile_id", ""),
            "last_successful_sync": device.get("last_successful_sync", None),
            "pending_sync_count": queue_stats,
            "status": device.get("status", "unknown"),
        }
    )


@bp.route("/<device_id>/queue-status", methods=["GET"])
@device_auth_required
def queue_status(device_id: str):
    """Kuyruk durumunu sıralı olarak döndür (limit sayisi)."""
    try:
        limit = int(request.args.get("limit", 100))
    except (TypeError, ValueError):
        limit = 100
    limit = max(1, min(limit, 1000))

    pipeline = [
        {"$match": {"device_id": device_id}},
        {"$sort": {"priority": 1, "created_at": 1}},
        {"$limit": limit},
        {
            "$project": {
                "_id": 1,
                "data_type": 1,
                "created_at": 1,
                "state": 1,
                "attempted_sync_count": 1,
                "last_error": 1,
            },
        },
    ]

    entries = list(db.local_buffer.aggregate(pipeline))
    return success_response(
        data={
            "device_id": device_id,
            "queue_entries": entries,
            "total_pending": db.local_buffer.count_documents(
                {
                    "device_id": device_id,
                    "state": QueueState.PENDING.value,
                }
            ),
        }
    )
