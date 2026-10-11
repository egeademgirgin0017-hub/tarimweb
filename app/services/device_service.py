"""TOPraK - Cihaz hizmeti (services/device_service.py).

Cihaz kaydı, durumu ve haberleşme öncelikleri ile ilgili işlemleri barındırır.
"""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Any
from typing import Dict
from typing import List
from typing import Optional
from typing import cast

from pymongo.errors import PyMongoError

from app.database import db

logger = logging.getLogger(__name__)


class DeviceService:
    """Cihaz yönetimi hizmeti."""

    @staticmethod
    def create_device(
        device_id: str,
        farm_id: str,
        *,
        profile_id: Optional[str] = None,
        firmware_version: str = "1.0.0",
        status: str = "active",
    ) -> Dict[str, Any]:
        """Yeni cihaz kaydı oluşturur."""
        doc = {
            "device_id": device_id,
            "farm_id": farm_id,
            "profile_id": profile_id,
            "firmware_version": firmware_version,
            "status": status,
            "communication_method": "local_storage",
            "created_at": datetime.utcnow(),
            "last_successful_communication": None,
            "pending_sync_count": 0,
        }
        try:
            result = db.devices.insert_one(doc)
            return {"device_id": device_id, "inserted_id": str(result.inserted_id)}
        except (
            PyMongoError,
            TypeError,
            ValueError,
            KeyError,
            AttributeError,
        ) as exc:
            logger.exception("failed to insert device: %s", exc)
            raise

    @staticmethod
    def get_device(device_id: str) -> Optional[Dict[str, Any]]:
        """Cihazı getirir."""
        return cast(
            Optional[Dict[str, Any]], db.devices.find_one({"device_id": device_id})
        )

    @staticmethod
    def get_device_by_token_hash(token_hash: str) -> Optional[Dict[str, Any]]:
        """Token hash'i ile cihaz getirilir."""
        return cast(
            Optional[Dict[str, Any]],
            db.devices.find_one({"device_token_hash": token_hash}),
        )

    @staticmethod
    def update_communication_method(device_id: str, method: str) -> bool:
        """Cihazin haberlesme yonemini günceller."""
        result = db.devices.update_one(
            {"device_id": device_id},
            {"$set": {"communication_method": method, "updated_at": datetime.utcnow()}},
        )
        return bool(result.modified_count > 0)

    @staticmethod
    def update_last_sync(device_id: str) -> bool:
        """Son başarili senkronizasyon zamanini günceller."""
        result = db.devices.update_one(
            {"device_id": device_id},
            {"$set": {"last_successful_communication": datetime.utcnow()}},
        )
        return bool(result.modified_count > 0)

    @staticmethod
    def get_pending_sync_count(device_id: str) -> int:
        """Bekleyen senkronizasyon sayisini döndürür."""
        return int(
            db.local_buffer.count_documents(
                {
                    "device_id": device_id,
                    "state": {"$ne": "acknowledged"},
                }
            )
        )

    @staticmethod
    def get_communication_priority(device_id: str) -> List[str]:
        """Cihazin haberlesme öncelik sırasini getirir."""
        config = db.communication_config.find_one({"device_id": device_id})
        if config:
            return list(config.get("priority_order", []))
        # Default: Wi-Fi -> GSM -> LoRa -> Satellite -> LocalStorage
        return ["wifi", "gsm", "lora", "satellite", "local_storage"]

    @staticmethod
    def list_device_health_status(device_id: str) -> Dict[str, Any]:
        """Cihaz sağlık durumunu döndürür (§3.1)."""
        device = db.devices.find_one({"device_id": device_id})
        if not device:
            return {"device_id": device_id, "status": "unknown"}

        pending = db.local_buffer.count_documents(
            {
                "device_id": device_id,
                "state": {"$ne": "acknowledged"},
            }
        )
        recent_events = db.critical_events.count_documents(
            {
                "device_id": device_id,
                "timestamp": {
                    "$gte": datetime.utcnow().replace(
                        day=1, hour=0, minute=0, second=0, microsecond=0
                    )
                },
            }
        )

        return {
            "device_id": device_id,
            "status": device.get("status", "unknown"),
            "firmware_version": device.get("firmware_version", ""),
            "pending_sync_count": pending,
            "recent_critical_events": recent_events,
            "last_seen": device.get("last_successful_communication", None),
        }
