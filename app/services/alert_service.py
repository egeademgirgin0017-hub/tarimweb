"""TOPRAK - Kritik alarm hizmeti (services/alert_service.py).

Kritik alarmları (P0) ayrı işleyen hizmet katmanı.
Yerel kalıcı kayıt, öncelikli gönderim ve operatör bildirimi.
"""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Any
from typing import Dict
from typing import Optional

from app.database import db
from app.services.sensor_service import SensorService
from app.storage.local_queue import LocalQueue

logger = logging.getLogger(__name__)


class AlertService:
    """
    Kritik alarm hizmeti (§12).

    Akış:
      1. Alarm oluştu (P0)
      2. Yerel kalıcı kayıt (local_buffer)
      3. Öncelikli gönderim (P0)
      4. Sunucu onayı
      5. Tamamlandı
    """

    def __init__(self, device_id: str):
        self.device_id = device_id
        self.local_queue = LocalQueue(device_id)

    def create_event(
        self,
        event_type: str,
        message: str,
        *,
        value: Optional[float] = None,
        threshold: Optional[float] = None,
        location: Optional[Dict[str, float]] = None,
    ) -> Dict[str, Any]:
        """Kritik olay mesajı oluşturur."""
        return {
            "device_id": self.device_id,
            "event_type": event_type,
            "severity": "critical",
            "message": message,
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "value": value,
            "threshold": threshold,
            "location": location,
            "created_at": datetime.utcnow(),
        }

    def dispatch(self, event: Dict[str, Any]) -> Dict[str, Any]:
        """
        Alarmı gönderir. Return: status, entry_id
        """
        entry_id = self.local_queue.enqueue(
            message_id=event["event_id"] or event["message"],
            data_type="event",
            data=event,
            priority=1,
            priority_level="P0",
        )

        # Local critical record
        doc = {
            "device_id": self.device_id,
            "event_id": event.get("event_id", ""),
            "event_type": event.get("event_type", ""),
            "severity": "critical",
            "message": event.get("message", ""),
            "value": event.get("value"),
            "threshold": event.get("threshold"),
            "location": event.get("location"),
            "state": "pending",
            "created_at": event.get("created_at", datetime.utcnow()),
            "acknowledged_at": None,
            "attempted_sync_count": 0,
            "last_sync_attempt": None,
            "next_retry_at": None,
            "last_error": None,
        }
        db.critical_events.insert_one(doc)

        status = {
            "event_id": event.get("event_id", ""),
            "status": "queued",
            "entry_id": entry_id,
            "pending": True,
            "retry_count": 0,
        }
        logger.warning(
            "Critical event dispatched: device=%s event=%s entry_id=%s",
            self.device_id,
            event.get("event_type", ""),
            entry_id,
        )
        return status
