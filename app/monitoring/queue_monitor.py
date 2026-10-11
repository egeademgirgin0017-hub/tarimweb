"""TOPRAK - Kuyruk izleme (monitoring/queue_monitor.py).

Kuyruk durumunu ve doluluk oranini izler.

Özellikler:
 - Kuyruk boyutu ve % seviyesi
 - En eski bekleyen mesajin yasi
 - Haziran (DEAD_LETTER) mesaj sayisi
 - Aktif connection turu
"""

from __future__ import annotations

import logging
from datetime import datetime
from datetime import timedelta
from typing import Any
from typing import Dict

from app.database import db

logger = logging.getLogger(__name__)


class QueueMonitor:
    """
    Kuyruk izleme servisi.

    Örnek kullanim:
        monitor = QueueMonitor()
        report = monitor.get_queue_status("device-123")
        if report["capacity_warning"]:
            logger.warning("...".format(**report))
    """

    def __init__(self, warning_pct: int = 80, critical_pct: int = 95):
        self.warning_pct = warning_pct
        self.critical_pct = critical_pct
        # Default kapasite (sample), configuration'de degistirilebilir
        self.default_capacity = 50000

    def get_queue_status(
        self, device_id: str, capacity: int | None = None
    ) -> Dict[str, Any]:
        """Kuyruk durumu ve istatistiklerini getirir."""
        queue_stats = self._get_queue_counts(device_id)
        total = queue_stats.get("total", 0)
        capacity = capacity or self.default_capacity
        capacity_pct = (total / capacity) * 100 if capacity > 0 else 0

        return {
            "device_id": device_id,
            "total": total,
            "capacity": capacity,
            "capacity_percent": round(capacity_pct, 2),
            "warning_threshold": self.warning_pct,
            "critical_threshold": self.critical_pct,
            "capacity_warning": capacity_pct >= self.warning_pct,
            "capacity_critical": capacity_pct >= self.critical_pct,
            "by_state": queue_stats.get("by_state", {}),
        }

    def _get_queue_counts(self, device_id: str) -> Dict[str, Any]:
        """State bazli kuyruk sayilarini hesaplar."""
        pipeline = [
            {"$match": {"device_id": device_id}},
            {
                "$group": {
                    "_id": "$state",
                    "count": {"$sum": 1},
                }
            },
        ]
        results = list(db.local_buffer.aggregate(pipeline))
        summary: Dict[str, int] = {}
        for item in results:
            summary[item["_id"]] = item["count"]

        return {
            "total": sum(summary.values()),
            "by_state": summary,
        }

    def get_oldest_pending_age(self, device_id: str) -> float:
        """
        En eski bekleyen mesajin ya si (saniye).
        Return: saniyeler.
        """
        doc = db.local_buffer.find_one(
            {
                "device_id": device_id,
                "state": "pending",
            },
            sort=[("created_at", 1)],
        )
        if not doc:
            return -1
        age: float = (datetime.utcnow() - doc["created_at"]).total_seconds()
        return max(0, age)

    def get_audit_log(self, device_id: str, limit: int = 50) -> Dict[str, Any]:
        """Odeme log bilgileri (sales, rent, etc)."""
        pipeline = [
            {"$match": {"device_id": device_id}},
            {"$sort": {"created_at": -1}},
            {"$limit": limit},
            {
                "$project": {
                    "_id": 1,
                    "data_type": 1,
                    "state": 1,
                    "created_at": 1,
                    "attempted_sync_count": 1,
                    "last_error": 1,
                },
            },
        ]
        entries = list(db.local_buffer.aggregate(pipeline))
        return {
            "device_id": device_id,
            "entries": entries,
            "generated_at": datetime.utcnow().isoformat() + "Z",
        }
