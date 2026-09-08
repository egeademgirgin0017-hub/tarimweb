"""
Heartbeat Monitor - Track device health and detect failures.
"""
import logging
from datetime import datetime, timedelta
from typing import Optional

from app.database import db
from app.services.notifications import send_push_notification

logger = logging.getLogger(__name__)


class HeartbeatMonitor:
    """Monitor device heartbeats and detect anomalies."""
    
    HEARTBEAT_INTERVAL_SECONDS = 300  # 5 minutes expected
    OFFLINE_THRESHOLD_SECONDS = 900  # 15 minutes = offline
    
    @classmethod
    def record_heartbeat(cls, device_id: str, data: Optional[dict] = None) -> dict:
        """Record a heartbeat from a device."""
        now = datetime.utcnow()
        
        # Store heartbeat
        heartbeat = {
            "device_id": device_id,
            "timestamp": now,
            "data": data or {},
        }
        db.heartbeats.insert_one(heartbeat)
        
        # Update device last_seen
        db.devices.update_one(
            {"device_id": device_id},
            {"$set": {"last_seen": now, "status": "online"}}
        )
        
        # Trim old heartbeats (keep last 24h per device)
        cutoff = now - timedelta(hours=24)
        db.heartbeats.delete_many({
            "device_id": device_id,
            "timestamp": {"$lt": cutoff}
        })
        
        return heartbeat
    
    @classmethod
    def check_device_health(cls, device_id: str) -> dict:
        """Check if a device is healthy based on heartbeat history."""
        now = datetime.utcnow()
        last_heartbeat = db.heartbeats.find_one(
            {"device_id": device_id},
            sort=[("timestamp", -1)]
        )
        
        if not last_heartbeat:
            return {
                "device_id": device_id,
                "healthy": False,
                "reason": "no_heartbeat_recorded",
                "last_seen": None
            }
        
        elapsed = (now - last_heartbeat["timestamp"]).total_seconds()
        
        if elapsed > cls.OFFLINE_THRESHOLD_SECONDS:
            status = "offline"
            healthy = False
            reason = f"No heartbeat for {int(elapsed)}s"
        elif elapsed > cls.HEARTBEAT_INTERVAL_SECONDS * 2:
            status = "delayed"
            healthy = True
            reason = f"Delayed heartbeat ({int(elapsed)}s)"
        else:
            status = "online"
            healthy = True
            reason = "OK"
        
        # Calculate uptime percentage (last 24h)
        day_ago = now - timedelta(hours=24)
        total_expected = 24 * 60 * 60 / cls.HEARTBEAT_INTERVAL_SECONDS
        actual_heartbeats = db.heartbeats.count_documents({
            "device_id": device_id,
            "timestamp": {"$gte": day_ago}
        })
        uptime_pct = min(100, (actual_heartbeats / total_expected) * 100) if total_expected > 0 else 0
        
        return {
            "device_id": device_id,
            "healthy": healthy,
            "status": status,
            "reason": reason,
            "last_seen": last_heartbeat["timestamp"],
            "elapsed_seconds": int(elapsed),
            "uptime_24h": round(uptime_pct, 1),
        }
    
    @classmethod
    def check_all_devices(cls) -> list:
        """Check health of all registered devices."""
        devices = list(db.devices.find({}, {"device_id": 1}))
        results = []
        offline_devices = []
        
        for device in devices:
            health = cls.check_device_health(device["device_id"])
            results.append(health)
            
            if not health["healthy"]:
                offline_devices.append(device["device_id"])
                # Update device status
                db.devices.update_one(
                    {"device_id": device["device_id"]},
                    {"$set": {"status": "offline"}}
                )
        
        if offline_devices:
            logger.warning(f"Devices offline: {offline_devices}")
        
        return results
    
    @classmethod
    def get_heartbeat_history(cls, device_id: str, hours: int = 24) -> list:
        """Get heartbeat history for a device."""
        cutoff = datetime.utcnow() - timedelta(hours=hours)
        return list(db.heartbeats.find(
            {"device_id": device_id, "timestamp": {"$gte": cutoff}},
            {"_id": 0}
        ).sort("timestamp", -1))
