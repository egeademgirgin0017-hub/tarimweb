"""
IoT Device Manager - Registration, status tracking, and command dispatch.
"""

import logging
from datetime import UTC
from datetime import datetime
from datetime import timedelta
from typing import Optional
from typing import cast

from bson import ObjectId
from pymongo import ReturnDocument

from app.database import db

logger = logging.getLogger(__name__)


class DeviceManager:
    """Manage IoT devices: registration, status, and commands."""

    @staticmethod
    def register_device(
        user_id: str,
        device_id: str,
        device_type: str,
        firmware_version: str = "1.0.0",
        capabilities: Optional[list] = None,
    ) -> dict:
        """Register a new IoT device or update existing one."""
        now = datetime.now(UTC).replace(tzinfo=None)

        device = db.devices.find_one_and_update(
            {"device_id": device_id},
            {
                "$set": {
                    "user_id": user_id,
                    "device_type": device_type,
                    "firmware_version": firmware_version,
                    "capabilities": capabilities or [],
                    "status": "online",
                    "last_seen": now,
                    "updated_at": now,
                },
                "$setOnInsert": {
                    "created_at": now,
                    "registered_at": now,
                },
            },
            upsert=True,
            return_document=ReturnDocument.AFTER,
        )

        logger.info(f"Device registered: {device_id} for user {user_id}")
        return cast(dict, device)

    @staticmethod
    def get_user_devices(user_id: str) -> list:
        """Get all devices for a user."""
        return list(db.devices.find({"user_id": user_id}).sort("last_seen", -1))

    @staticmethod
    def get_device(device_id: str) -> Optional[dict]:
        """Get a specific device by ID."""
        return cast("Optional[dict]", db.devices.find_one({"device_id": device_id}))

    @staticmethod
    def update_status(
        device_id: str, status: str, metadata: Optional[dict] = None
    ) -> Optional[dict]:
        """Update device status (online/offline/sleeping/error)."""
        update = {
            "status": status,
            "last_seen": datetime.now(UTC).replace(tzinfo=None),
        }
        if metadata:
            update["metadata"] = metadata

        return cast(
            "Optional[dict]",
            db.devices.find_one_and_update(
                {"device_id": device_id},
                {"$set": update},
                return_document=ReturnDocument.AFTER,
            ),
        )

    @staticmethod
    def send_command(
        device_id: str, command: str, payload: Optional[dict] = None
    ) -> Optional[dict]:
        """Queue a command for a device to pick up."""
        # expires_at created_at + 24 saat OLARAK türetilir; ayrı bir
        # datetime.now() çağrısı mikrosaniye kayması yaratıp testi flaky
        # ediyordu (CI'da expires_at-created_at == 24h KIRILIRDI). Tek
        # referans = deterministik fark.
        now = datetime.now(UTC).replace(tzinfo=None)
        cmd_doc = {
            "device_id": device_id,
            "command": command,
            "payload": payload or {},
            "status": "pending",
            "created_at": now,
            "expires_at": now + timedelta(hours=24),
        }
        result = db.device_commands.insert_one(cmd_doc)
        cmd_doc["_id"] = result.inserted_id
        logger.info(f"Command queued: {command} for device {device_id}")
        return cmd_doc

    @staticmethod
    def get_pending_commands(device_id: str) -> list:
        """Get pending commands for a device (called by device)."""
        commands = list(
            db.device_commands.find(
                {
                    "device_id": device_id,
                    "status": "pending",
                    "expires_at": {"$gt": datetime.now(UTC).replace(tzinfo=None)},
                }
            ).sort("created_at", 1)
        )

        # Mark as delivered
        if commands:
            ids = [c["_id"] for c in commands]
            db.device_commands.update_many(
                {"_id": {"$in": ids}},
                {
                    "$set": {
                        "status": "delivered",
                        "delivered_at": datetime.now(UTC).replace(tzinfo=None),
                    }
                },
            )

        return commands

    @staticmethod
    def acknowledge_command(
        command_id: str, result: Optional[dict] = None
    ) -> Optional[dict]:
        """Acknowledge command execution by device."""
        return cast(
            "Optional[dict]",
            db.device_commands.find_one_and_update(
                {"_id": ObjectId(command_id)},
                {
                    "$set": {
                        "status": "completed",
                        "completed_at": datetime.now(UTC).replace(tzinfo=None),
                        "result": result or {},
                    }
                },
                return_document=ReturnDocument.AFTER,
            ),
        )

    @staticmethod
    def get_offline_devices(threshold_minutes: int = 60) -> list:
        """Get devices that haven't been seen recently."""
        cutoff = datetime.now(UTC).replace(tzinfo=None) - timedelta(
            minutes=threshold_minutes
        )
        return list(db.devices.find({"last_seen": {"$lt": cutoff}, "status": "online"}))

    @staticmethod
    def get_device_stats(user_id: str) -> dict:
        """Get aggregated device statistics."""
        pipeline = [
            {"$match": {"user_id": user_id}},
            {
                "$group": {
                    "_id": "$status",
                    "count": {"$sum": 1},
                    "last_seen": {"$max": "$last_seen"},
                }
            },
        ]
        stats = list(db.devices.aggregate(pipeline))
        return {
            "total": sum(s["count"] for s in stats),
            "by_status": {s["_id"]: s["count"] for s in stats},
            "devices": stats,
        }
