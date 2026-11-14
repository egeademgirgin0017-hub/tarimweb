# -*- coding: utf-8 -*-
r"""TOPRAK - Kalıcı yerel kuyruk repository katmanı (app/storage/queue_repository.py).

`LocalQueue` sine bir repository katmani ekler. MongoDB `local_buffer` koleksiyonu
ustunde CRUD islemlerini merkezi lesikirir. `local_queue.py` ile ayni veriyi
kullanir; cift sorumluluk olmaz.

Specification #16 dosya listesinde `storage/queue_repository.py` istenir.
"""

from __future__ import annotations

import logging
from datetime import UTC
from datetime import datetime
from typing import Any
from typing import Dict
from typing import List
from typing import Optional

from pymongo.errors import PyMongoError

from app.database import db
from app.iot.models import QueueState

logger = logging.getLogger(__name__)


class QueueRepository:
    """Kalıcı yerel kuyruk veritabanı erişim katmanı.

    Tüm MongoDB `local_buffer` işlemleri burada toplanır. `LocalQueue` bu sınıfı
    kullanabilir veya doğrudan `db.local_buffer` ile çalışmaya devam edebilir —
    ikisi aynı koleksiyonu hedefler.
    """

    COLLECTION_NAME = "local_buffer"

    def __init__(self, db_instance=None):
        self._db = db_instance if db_instance is not None else db
        self.collection = self._db.local_buffer

    # ── Yazma işlemleri ──

    def insert_entry(
        self,
        device_id: str,
        data_type: str,
        data: Dict[str, Any],
        message_id: str,
        priority: int = 0,
        priority_level: Optional[str] = None,
        created_at: Optional[datetime] = None,
    ) -> str:
        """Yeni bir kuyruk girişi ekler. Eklenen belgenin string _id'sini döner."""
        entry: Dict[str, Any] = {
            "device_id": device_id,
            "data_type": data_type,
            "data": data,
            "message_id": message_id,
            "created_at": created_at or datetime.now(UTC),
            "state": QueueState.PENDING.value,
            "attempted_sync_count": 0,
            "last_sync_attempt": None,
            "next_retry_at": None,
            "last_error": None,
            "priority": priority,
            "priority_level": priority_level,
        }
        result = self.collection.insert_one(entry)
        logger.debug(
            "QueueRepository: inserted message_id=%s device_id=%s",
            message_id,
            device_id,
        )
        return str(result.inserted_id)

    def acknowledge(self, entry_id: str) -> bool:
        """Girdiyi ACKNOWLEDGED olarak işaretler."""
        result = self.collection.update_one(
            {"_id": entry_id},
            {
                "$set": {
                    "state": QueueState.ACKNOWLEDGED.value,
                    "acknowledged_at": datetime.now(UTC),
                }
            },
        )
        return bool(result.modified_count > 0)

    def mark_in_flight(self, entry_id: str) -> bool:
        """Girdiyi IN_FLIGHT (gönderim ortasında) olarak işaretler."""
        result = self.collection.update_one(
            {"_id": entry_id, "state": QueueState.PENDING.value},
            {"$set": {"state": QueueState.IN_FLIGHT.value}},
        )
        return bool(result.modified_count > 0)

    def mark_pending(self, entry_id: str, error: Optional[str] = None) -> bool:
        """Girdiyi tekrar PENDING'e döndürür (yeniden deneme için)."""
        update: Dict[str, Any] = {
            "$set": {
                "state": QueueState.PENDING.value,
                "last_sync_attempt": datetime.now(UTC),
            }
        }
        if error is not None:
            update["$set"]["last_error"] = error
        result = self.collection.update_one(
            {"_id": entry_id, "state": QueueState.IN_FLIGHT.value},
            update,
        )
        return bool(result.modified_count > 0)

    def mark_retry_wait(
        self,
        entry_id: str,
        next_retry_at: datetime,
        error: Optional[str] = None,
    ) -> bool:
        """Girdiyi RETRY_WAIT durumuna alır."""
        update: Dict[str, Any] = {
            "$set": {
                "state": QueueState.RETRY_WAIT.value,
                "next_retry_at": next_retry_at,
            }
        }
        if error is not None:
            update["$set"]["last_error"] = error
        result = self.collection.update_one({"_id": entry_id}, update)
        return bool(result.modified_count > 0)

    def mark_dead_letter(self, entry_id: str, error: str) -> bool:
        """Girdiyi DEAD_LETTER (kalıcı hata) olarak işaretler."""
        result = self.collection.update_one(
            {"_id": entry_id},
            {
                "$set": {
                    "state": QueueState.DEAD_LETTER.value,
                    "last_error": error,
                }
            },
        )
        return bool(result.modified_count > 0)

    def increment_attempt(self, entry_id: str) -> bool:
        """Yeniden deneme sayacını 1 artırır."""
        result = self.collection.update_one(
            {"_id": entry_id},
            {"$inc": {"attempted_sync_count": 1}},
        )
        return bool(result.modified_count > 0)

    # ── Okuma işlemleri ──

    def get_by_id(self, entry_id: str) -> Optional[Dict[str, Any]]:
        """Tek bir kuyruk girdisini döner."""
        result: Optional[Dict[str, Any]] = self.collection.find_one({"_id": entry_id})
        return result

    def get_pending(
        self,
        device_id: str,
        limit: int = 100,
        sort_by_priority: bool = True,
    ) -> List[Dict[str, Any]]:
        """PENDING durumundaki girdileri döner, en yüksek önceliğe göre sıralı."""
        query: Dict[str, Any] = {
            "device_id": device_id,
            "state": QueueState.PENDING.value,
        }
        cursor = self.collection.find(query)
        if sort_by_priority:
            cursor = cursor.sort("priority", 1).sort("created_at", 1)
        else:
            cursor = cursor.sort("created_at", 1)
        cursor = cursor.limit(limit)
        return list(cursor)

    def get_in_flight(self, device_id: str) -> List[Dict[str, Any]]:
        """IN_FLIGHT durumundaki (gönderim ortasında kesilmiş) girdileri döner."""
        return list(
            self.collection.find(
                {
                    "device_id": device_id,
                    "state": QueueState.IN_FLIGHT.value,
                }
            ).sort("created_at", 1)
        )

    def get_by_state(
        self,
        device_id: str,
        state: QueueState,
        limit: int = 100,
    ) -> List[Dict[str, Any]]:
        """Belirli bir durumdaki girdileri döner."""
        return list(
            self.collection.find({"device_id": device_id, "state": state.value})
            .sort("created_at", 1)
            .limit(limit)
        )

    def get_all_for_device(
        self, device_id: str, limit: int = 1000
    ) -> List[Dict[str, Any]]:
        """Bir cihaza ait tüm kuyruk girdilerini döner."""
        return list(
            self.collection.find({"device_id": device_id})
            .sort("created_at", -1)
            .limit(limit)
        )

    def count_by_state(self, device_id: str) -> Dict[str, int]:
        """Durum bazlı sayıları döner."""
        pipeline = [
            {"$match": {"device_id": device_id}},
            {"$group": {"_id": "$state", "count": {"$sum": 1}}},
        ]
        results = list(self.collection.aggregate(pipeline))
        summary: Dict[str, int] = {}
        for item in results:
            summary[item["_id"]] = item["count"]
        return summary

    def count_pending(self, device_id: str) -> int:
        """PENDING kayıt sayısını döner."""
        return int(
            self.collection.count_documents(
                {"device_id": device_id, "state": QueueState.PENDING.value}
            )
        )

    def count_total(self, device_id: str) -> int:
        """Toplam kayıt sayısını döner."""
        return int(self.collection.count_documents({"device_id": device_id}))

    # ── Silme / bakım ──

    def delete_acknowledged(
        self, device_id: str, older_than: Optional[datetime] = None
    ) -> int:
        """ACKNOWLEDGED girdileri siler. İsteğe bağlı olarak belirli tarihten öncekiler."""
        query: Dict[str, Any] = {
            "device_id": device_id,
            "state": QueueState.ACKNOWLEDGED.value,
        }
        if older_than is not None:
            query["acknowledged_at"] = {"$lt": older_than}
        result = self.collection.delete_many(query)
        logger.info(
            "QueueRepository: deleted %d acknowledged entries for device %s",
            result.deleted_count,
            device_id,
        )
        return int(result.deleted_count)

    def delete_dead_letter(self, device_id: str) -> int:
        """DEAD_LETTER girdilerini siler."""
        result = self.collection.delete_many(
            {
                "device_id": device_id,
                "state": QueueState.DEAD_LETTER.value,
            }
        )
        logger.info(
            "QueueRepository: deleted %d dead-letter entries for device %s",
            result.deleted_count,
            device_id,
        )
        return int(result.deleted_count)

    def delete_by_message_id(self, device_id: str, message_id: str) -> int:
        """Belirli message_id'ye sahip girdiyi siler (idempotent temizlik)."""
        result = self.collection.delete_many(
            {"device_id": device_id, "message_id": message_id}
        )
        return int(result.deleted_count)

    # ── Enforcement / capacity ──

    def enforce_capacity(
        self,
        device_id: str,
        max_entries: int,
        warning_threshold: int,
    ) -> int:
        """Kuyruk kapasitesini zorlar. Silinen kayıt sayısını döner.

        Politika:
        1) Uyarı eşiğine ulaşıldığında log üretilir.
        2) max_entries aşıldığında önce ACKNOWLEDGED ve DEAD_LETTER silinir.
        3) Hala doluysa en eski P0 olmayan PENDING/RETRY_WAIT silinir.
        4) P0_CRITICAL ve IN_FLIGHT asla silinmez.
        """
        try:
            total = self.count_total(device_id)
        except PyMongoError as exc:
            logger.error("QueueRepository: capacity count failed: %s", exc)
            return 0

        if total >= warning_threshold:
            logger.warning(
                "QueueRepository: device %s queue at %d/%d (warning threshold %d)",
                device_id,
                total,
                max_entries,
                warning_threshold,
            )

        if total < max_entries:
            return 0

        deleted = 0

        # 1) ACKNOWLEDGED + DEAD_LETTER sil
        deleted += self.delete_acknowledged(device_id)
        deleted += self.delete_dead_letter(device_id)

        # 2) Hala doluysa en eski P0 olmayan PENDING/RETRY_WAIT sil
        try:
            still_total = self.count_total(device_id)
        except PyMongoError as exc:
            logger.error("QueueRepository: capacity re-count failed: %s", exc)
            return deleted

        if still_total >= max_entries:
            # priority 0 = P0_CRITICAL (en yüksek öncelik), priority > 0 silinebilir
            candidates = list(
                self.collection.find(
                    {
                        "device_id": device_id,
                        "state": {
                            "$in": [
                                QueueState.PENDING.value,
                                QueueState.RETRY_WAIT.value,
                            ]
                        },
                        "priority": {"$gt": 0},
                    }
                )
                .sort("created_at", 1)
                .limit(still_total - max_entries + 1)
            )
            for doc in candidates:
                self.collection.delete_one({"_id": doc["_id"]})
                deleted += 1
                logger.warning(
                    "QueueRepository: evicted non-P0 entry %s for device %s",
                    doc.get("message_id"),
                    device_id,
                )

        return deleted

    # ── Health ──

    def ping(self) -> bool:
        """Koleksiyon erişilebilir mi kontrol eder."""
        try:
            self.collection.find_one({})
            return True
        except PyMongoError:
            return False


# Modül seviyesinde otomatik singleton OLUŞTURULMAZ:
# db import anında henüz başlatılmamış olabilir (Database.client None).
# Kullanım: get_queue_repository() ile lazy instance alınır.


def get_queue_repository(db_instance=None) -> QueueRepository:
    """QueueRepository örneğini döner (lazy — ilk çağrıldığında oluşturur)."""
    return QueueRepository(db_instance=db_instance)
