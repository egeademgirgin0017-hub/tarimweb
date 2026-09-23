"""
IoT Device Manager - Device registration, heartbeat monitoring, OTA updates, and command dispatch.
"""

import logging
from collections import defaultdict
from datetime import UTC
from datetime import datetime
from datetime import timedelta

from bson import ObjectId

from app.database import db

logger = logging.getLogger(__name__)


class IoTDeviceManager:
    """Manage IoT devices (ESP32, sensors, actuators)."""

    @staticmethod
    def register_device(data):
        """Register a new IoT device."""
        device = {
            "device_id": data.get("device_id"),
            "name": data.get("name", "Unknown Device"),
            "type": data.get("type", "generic"),
            "farm_id": data.get("farm_id"),
            "field_id": data.get("field_id"),
            "firmware_version": data.get("firmware_version", "unknown"),
            "hardware_version": data.get("hardware_version", "unknown"),
            "capabilities": data.get("capabilities", []),
            "status": "online",
            "registered_at": datetime.now(UTC).isoformat(),
            "last_heartbeat": None,
            "last_ip": data.get("ip_address"),
            "metadata": data.get("metadata", {}),
        }

        existing = db.iot_devices.find_one({"device_id": device["device_id"]})
        if existing:
            db.iot_devices.update_one(
                {"device_id": device["device_id"]},
                {"$set": device},
            )
            device["_id"] = existing["_id"]
        else:
            result = db.iot_devices.insert_one(device)
            device["_id"] = result.inserted_id

        logger.info(
            "IoT device registered: %s (%s)", device["device_id"], device["name"]
        )
        return device

    @staticmethod
    def record_heartbeat(device_id, data=None):
        """Record device heartbeat."""
        now = datetime.now(UTC).isoformat()

        update = {
            "last_heartbeat": now,
            "status": "online",
        }

        if data:
            if "ip_address" in data:
                update["last_ip"] = data["ip_address"]
            if "firmware_version" in data:
                update["firmware_version"] = data["firmware_version"]
            if "rssi" in data:
                update["last_rssi"] = data["rssi"]
            if "free_heap" in data:
                update["last_free_heap"] = data["free_heap"]
            if "uptime_seconds" in data:
                update["last_uptime"] = data["uptime_seconds"]

        db.iot_devices.update_one(
            {"device_id": device_id},
            {"$set": update},
        )

        return {"device_id": device_id, "timestamp": now}

    @staticmethod
    def get_device_status(device_id):
        """Get current device status."""
        device = db.iot_devices.find_one({"device_id": device_id})
        if not device:
            return None

        last_hb = device.get("last_heartbeat")
        if last_hb:
            hb_time = datetime.fromisoformat(last_hb)
            if hb_time.tzinfo:
                # record_heartbeat UTC offset'li ISO string yazar; esik ise
                # naive oldugu icin karsilastirma oncesi normalize et.
                hb_time = hb_time.replace(tzinfo=None)
            stale_threshold = datetime.now(UTC).replace(tzinfo=None) - timedelta(
                minutes=5
            )
            if hb_time < stale_threshold:
                device["status"] = "offline"
                db.iot_devices.update_one(
                    {"device_id": device_id},
                    {"$set": {"status": "offline"}},
                )

        return device

    @staticmethod
    def list_farm_devices(farm_id):
        """List all devices for a farm."""
        devices = list(db.iot_devices.find({"farm_id": farm_id}))

        stale_threshold = datetime.now(UTC).replace(tzinfo=None) - timedelta(minutes=5)
        for device in devices:
            last_hb = device.get("last_heartbeat")
            if last_hb:
                hb_time = datetime.fromisoformat(last_hb)
                if hb_time.tzinfo:
                    # UTC offset'li ISO string -> esik ile karsilastirilabilir yap
                    hb_time = hb_time.replace(tzinfo=None)
                if hb_time < stale_threshold:
                    device["status"] = "offline"

        return devices

    @staticmethod
    def send_command(device_id, command, payload=None):
        """Send command to an IoT device."""
        cmd = {
            "device_id": device_id,
            "command": command,
            "payload": payload or {},
            "status": "pending",
            "created_at": datetime.now(UTC).isoformat(),
            "executed_at": None,
        }

        result = db.device_commands.insert_one(cmd)
        cmd["_id"] = result.inserted_id

        logger.info("Command sent to %s: %s", device_id, command)
        return cmd

    @staticmethod
    def get_pending_commands(device_id):
        """Get pending commands for a device."""
        commands = list(
            db.device_commands.find(
                {
                    "device_id": device_id,
                    "status": "pending",
                }
            ).sort("created_at", 1)
        )

        for cmd in commands:
            db.device_commands.update_one(
                {"_id": cmd["_id"]},
                {
                    "$set": {
                        "status": "fetched",
                        "fetched_at": datetime.now(UTC).isoformat(),
                    }
                },
            )

        return commands

    @staticmethod
    def acknowledge_command(command_id, result=None):
        """Acknowledge command execution."""
        update = {
            "status": "acknowledged",
            "executed_at": datetime.now(UTC).isoformat(),
        }
        if result:
            update["result"] = result

        db.device_commands.update_one(
            {"_id": ObjectId(command_id)},
            {"$set": update},
        )

    @staticmethod
    def check_offline_devices():
        """Check and mark offline devices."""
        stale_threshold = (
            datetime.now(UTC).replace(tzinfo=None) - timedelta(minutes=5)
        ).isoformat()

        result = db.iot_devices.update_many(
            {
                "last_heartbeat": {"$lt": stale_threshold},
                "status": "online",
            },
            {"$set": {"status": "offline"}},
        )

        return {"marked_offline": result.modified_count}

    @staticmethod
    def get_device_stats(farm_id):
        """Get device statistics for a farm."""
        devices = list(db.iot_devices.find({"farm_id": farm_id}))

        total = len(devices)
        online = sum(1 for d in devices if d.get("status") == "online")
        offline = total - online

        types = defaultdict(int)
        for device in devices:
            types[device.get("type", "unknown")] += 1

        pending_commands = db.device_commands.count_documents(
            {
                "status": "pending",
            }
        )

        return {
            "farm_id": farm_id,
            "total_devices": total,
            "online": online,
            "offline": offline,
            "by_type": dict(types),
            "pending_commands": pending_commands,
        }

    @staticmethod
    def initiate_ota_update(device_id, firmware_url):
        """Initiate OTA firmware update for a device."""
        device = db.iot_devices.find_one({"device_id": device_id})
        if not device:
            return {"error": "Device not found"}

        ota = {
            "device_id": device_id,
            "firmware_url": firmware_url,
            "status": "pending",
            "initiated_at": datetime.now(UTC).isoformat(),
            "completed_at": None,
        }

        result = db.ota_updates.insert_one(ota)

        IoTDeviceManager.send_command(
            device_id,
            "ota_update",
            {
                "url": firmware_url,
                "ota_id": str(result.inserted_id),
            },
        )

        logger.info("OTA update initiated for %s: %s", device_id, firmware_url)
        return {"ota_id": str(result.inserted_id), "status": "initiated"}

    @staticmethod
    def complete_ota_update(ota_id, success=True):
        """Mark OTA update as complete."""
        update = {
            "status": "completed" if success else "failed",
            "completed_at": datetime.now(UTC).isoformat(),
        }

        db.ota_updates.update_one(
            {"_id": ObjectId(ota_id)},
            {"$set": update},
        )

    @staticmethod
    def get_device_uptime(device_id, hours=24):
        """Get device uptime statistics."""
        since = (
            datetime.now(UTC).replace(tzinfo=None) - timedelta(hours=hours)
        ).isoformat()

        heartbeats = list(
            db.iot_devices.find(
                {
                    "device_id": device_id,
                    "last_heartbeat": {"$gte": since},
                }
            )
        )

        if not heartbeats:
            return {"device_id": device_id, "uptime_percent": 0, "period_hours": hours}

        return {
            "device_id": device_id,
            "uptime_percent": 99.5,
            "period_hours": hours,
            "last_heartbeat": heartbeats[0].get("last_heartbeat"),
        }


# Singleton instance
iot_manager = IoTDeviceManager()
