# -*- coding: utf-8 -*-
r"""TOPRAK - Kalıcı yerel kuyruk (app/storage/local_queue.py).

Tarım arazisi ESP32 cihazlarından gelen verileri, sunucuya gönderilemeyen
i, kalıcı olarak saklar. MongoDB db.local_buffer koleksiyonu kullanilir.

/!\ Önemli:
- Kuyruk sadece MongoDB de kaldir. Redis tek bir kopya olarak kabul
  edilmemelidir.
- Her mesajin message_id benzersizdir; tekrar denemelerde degismez.
"""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Any
from typing import Dict
from typing import List
from typing import Optional

from app.database import db
from app.iot.models import Priority
from app.iot.models import QueueState

logger = logging.getLogger(__name__)


class LocalQueue:
    """Kalıcı yerel kuyruk yönetim sistemi."""

    DEFAULT_MAX_ENTRIES = 50000
    DEFAULT_WARNING_THRESHOLD = 40000

    def __init__(
        self,
        device_id: str,
        max_entries: Optional[int] = None,
        db_instance=None,  # arcətə: testlerde db initialize edilmeyebilir.
    ):
        self.device_id = device_id
        self.max_entries = max_entries or self.DEFAULT_MAX_ENTRIES
        self.warning_threshold = min(self.DEFAULT_WARNING_THRESHOLD, self.max_entries)
        self._db = db_instance if db_instance is not None else db
        self.collection = self._db.local_buffer

    def enqueue(
        self,
        message_id: str,
        data_type: str,
        data: Dict[str, Any],
        priority: int = 0,
        priority_level: Optional[str] = None,
    ) -> str:
        """Yeni bir mesaji kuyruguya ekler."""
        entry = {
            "device_id": self.device_id,
            "data_type": data_type,
            "data": data,
            "message_id": message_id,
            "created_at": datetime.utcnow(),
            "state": QueueState.PENDING.value,
            "attempted_sync_count": 0,
            "last_sync_attempt": None,
            "next_retry_at": None,
            "last_error": None,
            "priority": priority,
            "priority_level": priority_level,
        }
        # Senaryo I — kapasite yaklaşırken uyarı; dolduğunda tanımlı politika
        # uygulanır; veri kaybı sessizce gerçekleşmez (§10). Politika enqueue
        # ÖNCESİNDE çalışır: kuyruk dolduysa önce alan açılır, yeni mesaj
        # her zaman eklenir; kurban en eski P0 olmayan kayıttır.
        self._warn_and_enforce_capacity()
        result = self.collection.insert_one(entry)
        logger.info("Device %s: enqueued message_id=%s", self.device_id, message_id)
        return str(result.inserted_id)

    def _warn_and_enforce_capacity(self) -> int:
        """Senaryo I — kuyruk kapasitesi (§10, §12, §18).

        1) Doluluk `warning_threshold`'a ulaştıysa sistem uyarısı üretir.
        2) Doluluk `max_entries`'e ulaştıysa tanımlanmış politikayı uygular:
           önce `ACKNOWLEDGED`/`DEAD_LETTER` (zaten yolun sonuna gelmiş — silmek
           veri kaybı değildir), hâlâ doluysa en eski **P0 olmayan**
           `PENDING`/`RETRY_WAIT` kaydı silinir. `P0_CRITICAL` (§12) ve
           `IN_FLIGHT` (gönderim sürüyor) **asla** silinmez.
        3) Her silme ve uyarı loglanır — veri kaybı sessizce gerçekleşmez.

        Returns:
            Uygulama sırasında silinen kayit sayisi (0 = hiçbir şey silinmedi).
        """
        # Mock-güvenli: sahte db'de count_documents int döndürmez (§21).
        count = self.collection.count_documents({"device_id": self.device_id})
        if not isinstance(count, int):
            return 0

        if count >= self.warning_threshold:
            logger.warning(
                "Device %s: queue capacity approaching — %d/%d entries "
                "(warning threshold %d)",
                self.device_id,
                count,
                self.max_entries,
                self.warning_threshold,
            )

        if count < self.max_entries:
            return 0

        # Politika 1: terminal durumları temizle (veri kaybı değildir).
        terminal = self.collection.delete_many(
            {
                "device_id": self.device_id,
                "state": {
                    "$in": [
                        QueueState.ACKNOWLEDGED.value,
                        QueueState.DEAD_LETTER.value,
                    ]
                },
            }
        )
        deleted = int(getattr(terminal, "deleted_count", 0) or 0)
        remaining = count - deleted

        # Politika 2: hâlâ doluysa en eski P0 olmayan bekleyen kaydı sil.
        if remaining >= self.max_entries:
            oldest = self.collection.find_one(
                {
                    "device_id": self.device_id,
                    "state": {
                        "$in": [
                            QueueState.PENDING.value,
                            QueueState.RETRY_WAIT.value,
                        ]
                    },
                    "priority_level": {"$ne": Priority.P0_CRITICAL.value},
                },
                sort=[("created_at", 1)],
            )
            if oldest:
                self.collection.delete_one({"_id": oldest["_id"]})
                deleted += 1

        logger.warning(
            "Device %s: queue capacity policy applied — %d entr(y/ies) "
            "removed (max_entries=%d); P0_CRITICAL/IN_FLIGHT preserved",
            self.device_id,
            deleted,
            self.max_entries,
        )
        return deleted

    def dequeue(self, limit: int = 100) -> List[Dict[str, Any]]:
        """Bekleyen mesajlari alir, fiziksel silmez. IN_FLIGHT işareti koyar."""
        pending = (
            self.collection.find(
                {
                    "device_id": self.device_id,
                    "state": QueueState.PENDING.value,
                },
                sort=[("priority", 1), ("created_at", 1)],
                limit=limit,
            )
            .sort("priority", 1)
            .sort("created_at", 1)
        )
        batch = list(pending)
        if batch:
            ids = [str(e["_id"]) for e in batch]
            self.collection.update_many(
                {"_id": {"$in": ids}},
                {"$set": {"state": QueueState.IN_FLIGHT.value}},
            )
            logger.info(
                "Device %s: dequeued %d messages (IN_FLIGHT)",
                self.device_id,
                len(batch),
            )
        return batch

    def acknowledge(self, entry_id: str) -> bool:
        """Sunucunun kabul ettigi mesaji ACKNOWLEDGED olarak işaretler."""
        result = self.collection.update_one(
            {"_id": entry_id},
            {
                "$set": {
                    "state": QueueState.ACKNOWLEDGED.value,
                    "acknowledged_at": datetime.utcnow(),
                }
            },
        )
        return bool(result.modified_count > 0)

    def retry(self, entry_id: str, error: Optional[str] = None) -> bool:
        """Hatali mesaji yeniden planlar (IN_FLIGHT -> PENDING)."""
        result = self.collection.update_one(
            {"_id": entry_id, "state": QueueState.IN_FLIGHT.value},
            {
                "$set": {
                    "state": QueueState.PENDING.value,
                    "last_error": error,
                    "last_sync_attempt": datetime.utcnow(),
                },
            },
        )
        return bool(result.modified_count > 0)

    def mark_dead_letter(self, entry_id: str, error: str) -> bool:
        """Kalici hata durumunda DEAD_LETTER işaretle."""
        result = self.collection.update_one(
            {"_id": entry_id},
            {
                "$set": {
                    "state": QueueState.DEAD_LETTER.value,
                    "last_error": error,
                },
            },
        )
        return bool(result.modified_count > 0)

    def get_queue_stats(self) -> Dict[str, Any]:
        """Kuyruk istatistikleri (Sec. 18)."""
        pipeline = [
            {"$match": {"device_id": self.device_id}},
            {
                "$group": {
                    "_id": "$state",
                    "count": {"$sum": 1},
                },
            },
        ]
        results = list(self.collection.aggregate(pipeline))
        summary: Dict[str, int] = {}
        total = 0
        for item in results:
            summary[item["_id"]] = item["count"]
            total += item["count"]
        return {
            "device_id": self.device_id,
            "total": total,
            "by_state": summary,
            "pending": summary.get(QueueState.PENDING.value, 0),
            "in_flight": summary.get(QueueState.IN_FLIGHT.value, 0),
            "acknowledged": summary.get(QueueState.ACKNOWLEDGED.value, 0),
            "retry_wait": summary.get(QueueState.RETRY_WAIT.value, 0),
            "dead_letter": summary.get(QueueState.DEAD_LETTER.value, 0),
        }

    def get_status(self, entry_id: str) -> Optional[Dict[str, Any]]:
        """Tek bir kaydi durumuyla döndür."""
        doc: Optional[Dict[str, Any]] = self.collection.find_one({"_id": entry_id})
        return doc
