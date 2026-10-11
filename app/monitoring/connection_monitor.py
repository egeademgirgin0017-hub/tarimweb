"""TOPRAK - Bağlantı izleme (monitoring/connection_monitor.py).

Sabitledig ayarlar (§18):
 - Aktif baglanma turu
 - Wifi durumu / GSM / Uydu / LoRa durumu
 - Bekleyen mesaj sayisi
 - Bekleyen kritic alarm sayisi
 - En eski bekleyen mesajin yasi
 - Basarili gönderim / başarisiz gönderim / yeniden gönderim sayisi
 - Kopyasiz mesaj sayisi
 - Son başarili senkronizasyon zamani
 - Son baglanti hatasi
 - Yerel depolama kullanim orani
 - Senkronizasyon süresi
 - Ortalama veri boyutu
"""

from __future__ import annotations

import logging
from datetime import datetime
from datetime import timedelta
from typing import Any
from typing import Dict
from typing import Optional

from app.database import db

logger = logging.getLogger(__name__)


class ConnectionMonitor:
    """
    Bağlantı ve durum izleme servisi (§18).
    """

    # Gecikme hedefi (saniyeler)
    # Bekleyen mesaj sayisi "oldest_pending_age" sonrası 5 dk

    def __init__(self, refresh_interval_seconds: int = 30):
        self.refresh_interval = refresh_interval_seconds

    def get_status(self, device_id: str) -> Dict[str, Any]:
        """Tum metrikleri döndürür."""
        stats = self._get_queue_stats(device_id)
        connection = self._get_connection_status(device_id)
        transmission = self._get_transmission_metrics(device_id)
        device = db.devices.find_one({"device_id": device_id})

        return {
            "device_id": device_id,
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "connection": connection,
            "queue_stats": stats,
            "transmission_metrics": transmission,
            "device_profile": {
                "profile_id": device.get("profile_id", "") if device else "",
                "status": device.get("status", "unknown") if device else "unknown",
                "firmware": device.get("firmware_version", "") if device else "",
            },
            "last_critical_event_count": db.critical_events.count_documents(
                {
                    "device_id": device_id,
                    "timestamp": {"$gte": datetime.utcnow() - timedelta(minutes=5)},
                }
            ),
        }

    def _get_transmission_metrics(self, device_id: str) -> Dict[str, Any]:
        """Gönderim sağlığı metrikleri (§18: başarılı/başarısız/tekrar gönderim).

        Bunlar kalıcı kuyruğun (`local_buffer`) **kendi durumlarından** türetilir;
        ayrı bir sayaç altyapısı gerektirmez:

        * `successful`        -> ACKNOWLEDGED (sunucu kabul etti, §10.3)
        * `failed`            -> DEAD_LETTER (kalıcı hata / azami deneme, §11)
        * `pending_retry`     -> RETRY_WAIT (geçici hata, bekleyen, §11)
        * `in_flight`         -> IN_FLIGHT (gönderim sürüyor, §8.2)
        * `retried`           -> en az bir kez denenmiş (`attempted_sync_count` > 0)
        * `oldest_pending_age_seconds` -> en eski bekleyen mesajın yaşı (§18);
          bekleyen yoksa `None`.

        Not: §18'in "senkronizasyon süresi", "mükerrer mesaj sayısı" ve "son
        başarılı senkronizasyon zamanı" metrikleri bir sync özeti kaydı
        (`sync_history`) ile gelir; bu kayıt cihaz-tarafı senkronizasyon
        orkestrasyonu (Aşama 8) ile birlikte doldurulur. Bu yüzden burada
        yalnızca kuyruğun kendi verisinden çıkarılabilen metrikler raporlanır
        (§21 — sahte veri üretilmez).
        """
        stats = self._get_queue_stats(device_id)

        # En az bir kez denenmiş mesaj sayısı (tekrar gönderim).
        retried = db.local_buffer.count_documents(
            {"device_id": device_id, "attempted_sync_count": {"$gt": 0}}
        )

        # En eski bekleyen (PENDING) mesajın yaşı.
        oldest_pending = db.local_buffer.find_one(
            {"device_id": device_id, "state": "pending"},
            sort=[("created_at", 1)],
        )
        oldest_age: Optional[float] = None
        created = oldest_pending.get("created_at") if oldest_pending else None
        if isinstance(created, datetime):
            oldest_age = max(0.0, (datetime.utcnow() - created).total_seconds())

        return {
            "successful": stats["acknowledged"],
            "failed": stats["dead_letter"],
            "pending_retry": stats["retry_wait"],
            "in_flight": stats["in_flight"],
            "retried": retried,
            "oldest_pending_age_seconds": oldest_age,
        }

    def _get_queue_stats(self, device_id: str) -> Dict[str, int]:
        """Kuyruk istatistiklerini dokunabilir."""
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
            "pending": summary.get("pending", 0),
            "in_flight": summary.get("in_flight", 0),
            "acknowledged": summary.get("acknowledged", 0),
            "retry_wait": summary.get("retry_wait", 0),
            "dead_letter": summary.get("dead_letter", 0),
        }

    def _get_connection_status(self, device_id: str) -> Dict[str, Any]:
        """Cihaz baglantisi durumu (sample) - production'da gerçek donanimla doldurulur."""
        device = db.devices.find_one({"device_id": device_id})
        if not device:
            return {"available": False, "method": "unknown", "state": "disconnected"}

        return {
            "available": True,
            "method": device.get("communication_method", "local_storage"),
            "state": "connected",  # sample; production'da gerçek durum
            "local_storage_usage_pct": device.get("local_storage_usage", 0.0),
            "last_successful_communication": device.get(
                "last_successful_communication", None
            ),
        }

    def generate_report(self, device_id: str) -> str:
        """Output report in human-readable form."""
        status = self.get_status(device_id)
        lines = [
            f"Connection report for device_id={device_id}",
            f"  Timestamp: {status['timestamp']}",
            f"  Connection method: {status['connection']['method']}",
            f"  Connection state: {status['connection']['state']}",
            f"  Local storage usage: {status['connection']['local_storage_usage_pct']}%",
            f"  Pending messages: {status['queue_stats']['pending']}",
            f"  In flight: {status['queue_stats']['in_flight']}",
            f"  Acknowledged: {status['queue_stats']['acknowledged']}",
            f"  Dead letter: {status['queue_stats']['dead_letter']}",
            f"  Critical events in last 5 min: {status['last_critical_event_count']}",
        ]
        logger.info("Connection monitoring report: %s", "\n".join(lines))
        return "\n".join(lines)
