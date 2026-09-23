"""IoT device management - heartbeat, OTA, anomaly detection."""

import logging
from datetime import UTC
from datetime import datetime
from datetime import timedelta
from typing import Optional
from typing import cast

from app.database import db

logger = logging.getLogger(__name__)


class IoTDeviceManager:
    """Manage IoT devices - ESP32 and similar."""

    HEARTBEAT_TIMEOUT = 300  # 5 minutes

    @staticmethod
    def check_heartbeat(device_id: str, last_seen: datetime) -> dict:
        """Check if device is alive based on last heartbeat."""
        now = datetime.now(UTC).replace(tzinfo=None)
        if last_seen.tzinfo:
            now = datetime.now(last_seen.tzinfo)

        delta = (now - last_seen).total_seconds()
        is_alive = delta < IoTDeviceManager.HEARTBEAT_TIMEOUT

        return {
            "device_id": device_id,
            "is_alive": is_alive,
            "last_seen": last_seen.isoformat(),
            "seconds_since_last_seen": int(delta),
            "status": "online" if is_alive else "offline",
        }

    @staticmethod
    def detect_anomaly(device_id: str, readings: list) -> Optional[dict]:
        """Detect anomalies in sensor readings."""
        if not readings or len(readings) < 3:
            return None

        # Simple statistical anomaly detection
        values = [r.get("value", 0) for r in readings if "value" in r]
        if not values:
            return None

        avg = sum(values) / len(values)
        std_dev = (sum((x - avg) ** 2 for x in values) / len(values)) ** 0.5

        latest = values[-1]
        z_score = abs(latest - avg) / std_dev if std_dev > 0 else 0

        if z_score > 3:  # 3 sigma rule
            return {
                "device_id": device_id,
                "anomaly_detected": True,
                "latest_value": latest,
                "average": round(avg, 2),
                "std_dev": round(std_dev, 2),
                "z_score": round(z_score, 2),
                "message": f"Anomali tespit edildi: {latest} (ortalama: {round(avg, 2)})",
            }

        return {
            "device_id": device_id,
            "anomaly_detected": False,
            "latest_value": latest,
            "average": round(avg, 2),
        }

    @staticmethod
    def validate_sensor_data(data: dict) -> dict:
        """Validate incoming sensor data."""
        errors = []

        # Required fields
        if "device_id" not in data:
            errors.append("device_id gerekli")

        # Value range checks
        temp = data.get("temperature")
        if temp is not None and (temp < -50 or temp > 80):
            errors.append(f"Sicaklik degeri gecersiz: {temp}")

        humidity = data.get("humidity")
        if humidity is not None and (humidity < 0 or humidity > 100):
            errors.append(f"Nem degeri gecersiz: {humidity}")

        soil_moisture = data.get("soil_moisture")
        if soil_moisture is not None and (soil_moisture < 0 or soil_moisture > 100):
            errors.append(f"Toprak nemi degeri gecersiz: {soil_moisture}")

        battery = data.get("battery")
        if battery is not None and (battery < 0 or battery > 100):
            errors.append(f"Batarya degeri gecersiz: {battery}")

        return {"valid": len(errors) == 0, "errors": errors}

    @staticmethod
    def calculate_battery_life(battery_pct: float, avg_current_ma: float = 80) -> dict:
        """Estimate remaining battery life."""
        # Assuming 18650 3000mAh battery
        capacity_mah = 3000
        remaining_mah = capacity_mah * (battery_pct / 100)

        if avg_current_ma <= 0:
            return {"error": "Gecersiz akim degeri"}

        hours_remaining = remaining_mah / avg_current_ma
        days_remaining = hours_remaining / 24

        return {
            "battery_percent": battery_pct,
            "estimated_hours": round(hours_remaining, 1),
            "estimated_days": round(days_remaining, 1),
            "status": (
                "kritik"
                if battery_pct < 10
                else ("dusuk" if battery_pct < 25 else "iyi")
            ),
        }

    @staticmethod
    def get_device_summary(devices: list) -> dict:
        """Get summary of all devices."""
        total = len(devices)
        online = sum(1 for d in devices if d.get("is_online", False))
        offline = total - online
        low_battery = sum(1 for d in devices if d.get("battery", 100) < 20)

        return {
            "total_devices": total,
            "online": online,
            "offline": offline,
            "low_battery": low_battery,
            "health_percentage": round((online / total * 100), 1) if total > 0 else 0,
        }

    @staticmethod
    def heartbeat(
        device_id: str,
        device_type: str = "esp32",
        battery_level: int | None = None,
        firmware_version: str | None = None,
        signal_strength: int | None = None,
        ip_address: str | None = None,
    ) -> dict:
        """Cihaz heartbeat kaydet."""
        now = datetime.now(UTC).replace(tzinfo=None)
        device = db.devices.find_one({"device_id": device_id})

        if device:
            db.devices.update_one(
                {"device_id": device_id},
                {
                    "$set": {
                        "last_seen": now,
                        "status": "online",
                        "battery_level": battery_level,
                        "firmware_version": firmware_version,
                        "signal_strength": signal_strength,
                        "ip_address": ip_address,
                        "updated_at": now,
                    }
                },
            )
        else:
            db.devices.insert_one(
                {
                    "device_id": device_id,
                    "device_type": device_type,
                    "name": device_id,
                    "status": "online",
                    "battery_level": battery_level,
                    "firmware_version": firmware_version or "1.0.0",
                    "signal_strength": signal_strength,
                    "ip_address": ip_address,
                    "last_seen": now,
                    "created_at": now,
                    "updated_at": now,
                }
            )

        db.heartbeats.insert_one(
            {
                "device_id": device_id,
                "timestamp": now,
                "battery_level": battery_level,
                "signal_strength": signal_strength,
            }
        )

        return {"device_id": device_id, "status": "ok", "timestamp": now.isoformat()}

    @staticmethod
    def get_pending_commands(device_id: str) -> list:
        """Cihaz icin bekleyen komutlari al."""
        commands = (
            db.device_commands.find({"device_id": device_id, "status": "pending"})
            .sort("created_at", 1)
            .limit(10)
        )

        result = []
        for cmd in commands:
            result.append(
                {
                    "command_id": str(cmd["_id"]),
                    "command": cmd["command"],
                    "payload": cmd.get("payload", {}),
                }
            )
            db.device_commands.update_one(
                {"_id": cmd["_id"]},
                {
                    "$set": {
                        "status": "sent",
                        "sent_at": datetime.now(UTC).replace(tzinfo=None),
                    }
                },
            )

        return result

    @staticmethod
    def get_all_devices() -> list:
        """Tum cihazlari listele."""
        devices = list(db.devices.find({}).sort("last_seen", -1))
        for d in devices:
            d["_id"] = str(d["_id"])
        return devices

    @staticmethod
    def get_device(device_id: str) -> Optional[dict]:
        """Cihaz detayi al."""
        device = db.devices.find_one({"device_id": device_id})
        if device:
            device["_id"] = str(device["_id"])
        return cast("dict | None", device)

    @staticmethod
    def send_command(device_id: str, command: str, payload: dict | None = None) -> bool:
        """Cihazla komut gonder (kuyruga ekle)."""
        device = db.devices.find_one({"device_id": device_id})
        if not device:
            return False

        db.device_commands.insert_one(
            {
                "device_id": device_id,
                "command": command,
                "payload": payload or {},
                "status": "pending",
                "created_at": datetime.now(UTC).replace(tzinfo=None),
            }
        )

        return True

    @staticmethod
    def get_stats() -> dict:
        """IoT istatistikleri."""
        total = db.devices.count_documents({})
        online = db.devices.count_documents({"status": "online"})
        offline = db.devices.count_documents({"status": "offline"})
        low_battery = db.devices.count_documents({"battery_level": {"$lt": 20}})

        return {
            "total": total,
            "online": online,
            "offline": offline,
            "low_battery": low_battery,
            "health_percentage": round((online / total * 100), 1) if total > 0 else 0,
        }

    @staticmethod
    def check_stale_devices() -> list:
        """Guncellemeyen cihazlari kontrol et."""
        cutoff = datetime.now(UTC).replace(tzinfo=None) - timedelta(minutes=15)
        stale = list(
            db.devices.find({"last_seen": {"$lt": cutoff}, "status": "online"})
        )

        for device in stale:
            db.devices.update_one(
                {"_id": device["_id"]}, {"$set": {"status": "offline"}}
            )
            device["_id"] = str(device["_id"])

        return stale


# Global instance
iot_manager = IoTDeviceManager()
