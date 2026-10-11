"""TOPRAK - Cihaz yönetimi endpoint'i.

GET /api/devices/<device_id>/sync-status
GET /api/devices/<device_id>/queue-status

Cihaz durumu ve kuyruk durumlarını sorgular.
"""

from __future__ import annotations

import logging
from datetime import datetime

from bson import ObjectId
from bson.errors import InvalidId
from flask import Blueprint
from flask import jsonify
from flask import request

from app.core.security import device_auth_required
from app.database import db
from app.iot.models import ConnectionState
from app.iot.models import QueueState

logger = logging.getLogger(__name__)

bp = Blueprint("device_routes", __name__, url_prefix="/api/devices")


@bp.route("/<device_id>/sync-status", methods=["GET"])
@device_auth_required
def sync_status(device_id: str):
    """Senkronizasyon durumu sorgusu (§13.1, örnek)."""
    try:
        oid = ObjectId(device_id)
    except (InvalidId, TypeError):
        return jsonify({"error": "device not found"}), 404

    device = db.devices.find_one({"_id": oid})
    if not device:
        return jsonify({"error": "device not found"}), 404

    # Queue stats
    queue_stats = db.local_buffer.count_documents(
        {
            "device_id": device_id,
            "state": {"$ne": QueueState.ACKNOWLEDGED.value},
        }
    )

    return (
        jsonify(
            {
                "device_id": device_id,
                "profile_id": device.get("profile_id", ""),
                "last_successful_sync": device.get("last_successful_sync", None),
                "pending_sync_count": queue_stats,
                "status": device.get("status", "unknown"),
            }
        ),
        200,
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
    return (
        jsonify(
            {
                "device_id": device_id,
                "queue_entries": entries,
                "total_pending": db.local_buffer.count_documents(
                    {
                        "device_id": device_id,
                        "state": QueueState.PENDING.value,
                    }
                ),
            }
        ),
        200,
    )
