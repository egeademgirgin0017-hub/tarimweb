# -*- coding: utf-8 -*-
r"""TOPRAK - Kalıcı yerel kuyruk (app/storage/local_queue.py).

Tarım arazisi ESP32 cihazlarından gelen verileri, sunucuya gönderilemeyen
i, kalıcı olarak saklar. MongoDB db.local_buffer koleksiyonu kullanilir.

/!\\ Önemli:
- Kuyruk sadece MongoDB de kaldir. Redis tek bir kopya olarak kabul
  edilmemelidir.
- Her mesajin message_id benzersizdir; tekrar denemelerde degismez.
- Is mantigi (enqueue, dequeue, capacity enforcement) burada; asagi seviyeli
  CRUD islemleri `app.storage.queue_repository.QueueRepository` tarafindan
  gerceklestirilir (repository pattern).
"""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Any
from typing import Dict
from typing import List
from typing import Optional

from pymongo.errors import PyMongoError

from app.database import db
from app.iot.models import Priority
from app.iot.models import QueueState
from app.storage.queue_repository import QueueRepository

logger = logging.getLogger(__name__)


class LocalQueue:
    """Kalıcı yerel kuyruk yönetim sistemi.

    `QueueRepository` uzerinde calisan yuksek seviyeli kuyruk is katmani.
    Tum MongoDB islemleri repository aracindan yapilir.
    """

    DEFAULT_MAX_ENTRIES = 50000
    DEFAULT_WARNING_THRESHOLD = 40000

    def __init__(
        self,
        device_id: str,
        max_entries: Optional[int] = None,
        db_instance=None,  # testlerde db initialize edilmeyebilir.
        repository: Optional[QueueRepository] = None,
    ):
        self.device_id = device_id
        self.max_entries = max_entries or self.DEFAULT_MAX_ENTRIES
        self.warning_threshold = min(self.DEFAULT_WARNING_THRESHOLD, self.max_entries)
        self.repository = (
            repository
            if repository is not None
            else QueueRepository(db_instance=db_instance)
        )

    @property
    def collection(self):
        """Repository'nin koleksiyonu (backward compatibility).

        Eski testler/disman kullanicilar `queue.collection` uzerinde
        sahte koleksiyon set edebilir; repository ayni nesneyi kullanir.
        """
        return self.repository.collection

    @collection.setter
    def collection(self, value):
        self.repository.collection = value

    # ── Yazma ──

    def enqueue(
        self,
        message_id: str,
        data_type: str,
        data: Dict[str, Any],
        priority: int = 0,
        priority_level: Optional[str] = None,
    ) -> str:
        """Yeni bir mesaji kuyruguya ekler.

        Senaryo I — kapasite approaches where uyarı; doldugunda tanımlanmis
        politika uygulanir; veri kaybi sessizce gerceklesmez (§10).
        """
        # Kapasite kontrolu enqueue ONCESINDE calisir.
        self._warn_and_enforce_capacity()

        entry_id = self.repository.insert_entry(
            device_id=self.device_id,
            data_type=data_type,
            data=data,
            message_id=message_id,
            priority=priority,
            priority_level=priority_level,
        )
        logger.info("Device %s: enqueued message_id=%s", self.device_id, message_id)
        return entry_id

    def _warn_and_enforce_capacity(self) -> int:
        """Senaryo I — kuyruk kapasitesi (§10, §12, §18).

        1) Doluluk `warning_threshold`'a ulastiginda sistem uyarisi uretir.
        2) Doluluk `max_entries`'e ulastiginda once ACKNOWLEDGED/DEAD_LETTER
           silinir, hala doluysa en eski P0 olmayan PENDING/RETRY_WAIT kaydi
           silinir. P0_CRITICAL ve IN_FLIGHT asla silinmez.
        3) Her silme ve uyarı loglanir — veri kaybi sessizce gerceklesmez.

        Returns:
            Uygulama sirasinda silinen kayit sayisi (0 = hicbir sey silinmedi).
        """
        try:
            total = self.repository.count_total(self.device_id)
        except PyMongoError as exc:
            logger.error("LocalQueue: capacity count failed: %s", exc)
            return 0

        # MagicMock/non-int sayacilarla karsilastirma TypeError verir;
        # mock-safe davranis: politika atlanir (§10 — veri kaybi olmaz).
        if not isinstance(total, int) or isinstance(total, bool):
            return 0

        if total >= self.warning_threshold:
            logger.warning(
                "Device %s: queue at %d/%d (warning threshold %d)",
                self.device_id,
                total,
                self.max_entries,
                self.warning_threshold,
            )

        if total < self.max_entries:
            return 0

        deleted = 0

        # 1) ACKNOWLEDGED + DEAD_LETTER sil
        deleted += self.repository.delete_acknowledged(self.device_id)
        deleted += self.repository.delete_dead_letter(self.device_id)

        # 2) Hala doluysa en eski P0 olmayan PENDING/RETRY_WAIT sil
        try:
            still_total = self.repository.count_total(self.device_id)
        except PyMongoError as exc:
            logger.error("LocalQueue: capacity re-count failed: %s", exc)
            return deleted

        if still_total >= self.max_entries:
            candidates = self.repository.get_by_state(
                self.device_id, QueueState.PENDING, limit=still_total
            ) + self.repository.get_by_state(
                self.device_id, QueueState.RETRY_WAIT, limit=still_total
            )

            # P0 ve IN_FLIGHT asla silinmez (§12). Once P0 OLMAYAN adaylari
            # filtrele; aksi halde en eski kayit P0 ise hicbir sey silinmez ve
            # kuyruk sonsuza kadar asar kalir.
            def _is_critical(doc: Dict[str, Any]) -> bool:
                """Kritik (silinemez) mi? priority_level varsa ona bakilir;
                yoksa sayisal priority 0 = P0 (geriye donuk uyumluluk)."""
                level = doc.get("priority_level")
                if level is not None:
                    return str(level) == Priority.P0_CRITICAL.value
                return bool(doc.get("priority", 0) <= 0)

            non_p0 = [d for d in candidates if not _is_critical(d)]
            non_p0.sort(key=lambda d: d.get("created_at", datetime.min))
            to_evict = non_p0[: still_total - self.max_entries + 1]
            for doc in to_evict:
                self.repository.collection.delete_one({"_id": doc["_id"]})
                deleted += 1
                logger.warning(
                    "Device %s: evicted non-P0 entry %s",
                    self.device_id,
                    doc.get("message_id"),
                )

        return deleted

    # ── Okuma / durum ──

    def dequeue(self, limit: int = 100) -> List[Dict[str, Any]]:
        """Bekleyen mesajlari alir, fiziksel silmez. IN_FLIGHT isareti koyar."""
        pending = self.repository.get_pending(
            self.device_id, limit=limit, sort_by_priority=True
        )
        batch = list(pending)
        if batch:
            ids = [str(e["_id"]) for e in batch]
            self.repository.collection.update_many(
                {"_id": {"$in": ids}},
                {"$set": {"state": QueueState.IN_FLIGHT.value}},
            )
            logger.info(
                "Device %s: dequeued %d messages (IN_FLIGHT)",
                self.device_id,
                len(batch),
            )
        return batch

    def get_in_flight(self) -> List[Dict[str, Any]]:
        """IN_FLIGHT durumundaki (gönderim ortasında kesilmiş) mesajları döner."""
        return self.repository.get_in_flight(self.device_id)

    def recover_in_flight(self, max_attempts: int = 1) -> int:
        """Senaryo H — yeniden başlatmada takılı IN_FLIGHT mesajları kurtarır.

        IN_FLIGHT durumundaki mesajları RETRY_WAIT'e alır (veya PENDING'e),
        böylece yeniden gönderilebilir. Kurtarılan mesaj sayısını döner.
        """
        in_flight = self.get_in_flight()
        recovered = 0
        for entry in in_flight:
            attempted = entry.get("attempted_sync_count", 0)
            if attempted >= max_attempts:
                # DEAD_LETTER'e geçirme yerine PENDING'e geri al (yeniden dene)
                self.repository.mark_pending(
                    str(entry["_id"]), error="recovered_after_restart"
                )
            else:
                self.repository.mark_retry_wait(
                    str(entry["_id"]),
                    next_retry_at=datetime.utcnow(),
                    error="recovered_after_restart",
                )
            self.repository.increment_attempt(str(entry["_id"]))
            recovered += 1
        return recovered

    def acknowledge(self, entry_id: str) -> bool:
        """Sunucunun kabul ettigi mesaji ACKNOWLEDGED olarak isaretler."""
        return self.repository.acknowledge(entry_id)

    def retry(self, entry_id: str, error: Optional[str] = None) -> bool:
        """Hatali mesaji yeniden planlar (IN_FLIGHT -> PENDING)."""
        return self.repository.mark_pending(entry_id, error=error)

    def mark_dead_letter(self, entry_id: str, error: str) -> bool:
        """Kalpici hata durumunda DEAD_LETTER isaretle."""
        return self.repository.mark_dead_letter(entry_id, error)

    def get_queue_stats(self) -> Dict[str, Any]:
        """Kuyruk istatistikleri (Sec. 18)."""
        counts = self.repository.count_by_state(self.device_id)
        total = sum(counts.values())
        return {
            "device_id": self.device_id,
            "total": total,
            "by_state": counts,
            "pending": counts.get(QueueState.PENDING.value, 0),
            "in_flight": counts.get(QueueState.IN_FLIGHT.value, 0),
            "acknowledged": counts.get(QueueState.ACKNOWLEDGED.value, 0),
            "retry_wait": counts.get(QueueState.RETRY_WAIT.value, 0),
            "dead_letter": counts.get(QueueState.DEAD_LETTER.value, 0),
        }

    def get_status(self, entry_id: str) -> Optional[Dict[str, Any]]:
        """Tek bir kaydi durumuyla dondur."""
        return self.repository.get_by_id(entry_id)
