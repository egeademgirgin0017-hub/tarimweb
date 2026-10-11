"""TOPRAK - Sunucuya veri aktarımı (sync_engine.py).

SyncEngine, yerel kuyrukta biriken verilerin merkezi sunucuyla senkronize
edilmesinden sorumludur.

Senkronizasyon şu durumlarda başlatılabilmelidir:
  - Cihaz ilk kez sunucuya bağlandığında
  - Bağlantı kesildikten sonra yeniden kurulduğunda
  - Kuyrukta yeterli miktarda veri biriktiğinde
  - Yapılandırılmış senkronizasyon zamanlayıcısı çalıştığında
  - Kritik bir mesaj oluşturulduğunda
  - Önceki senkronizasyon başarısız olduğunda ve yeniden deneme zamanı geldiğinde
"""

from __future__ import annotations

import logging
import time
from typing import Any
from typing import Dict
from typing import List
from typing import Optional

from app.iot.models import QueueState
from app.storage.local_queue import LocalQueue
from app.sync.acknowledgement import is_accepted
from app.sync.acknowledgement import is_duplicate
from app.sync.acknowledgement import parse_results
from app.sync.acknowledgement import resolve_status
from app.sync.retry_policy import RetryPolicy

logger = logging.getLogger(__name__)


class SyncEngine:
    """Senkronizasyon motoru. Kısmi başarıyı destekler."""

    def __init__(
        self,
        device_id: str,
        max_records: int = 100,
        max_bytes: int = 50_000,
        local_queue: Optional[LocalQueue] = None,
    ):
        self.device_id = device_id
        self.max_records = max_records
        self.max_bytes = max_bytes
        self.retry_policy = RetryPolicy()
        self.local_queue = (
            local_queue if local_queue is not None else LocalQueue(device_id)
        )

    def sync(self, transport: Any) -> Dict[str, Any]:
        """
        Ana senkronizasyon akışı.

        Transport: def transport(payload) -> dict: ...
        """
        stats: Dict[str, Any] = {
            "device_id": self.device_id,
            "sent": 0,
            "acknowledged": 0,
            "duplicates": 0,
            "rejected": 0,
            "requeued": 0,
            "failed": 0,
            "status": "empty",
        }

        stats["pending"] = self.local_queue.get_queue_stats().get("pending", 0)
        if stats["pending"] == 0:
            stats["status"] = "empty"
            return stats

        batch = self.local_queue.dequeue(limit=self.max_records)
        if not batch:
            stats["status"] = "empty"
            return stats

        packed_batch: List[Dict[str, Any]] = []
        approx_bytes = 0
        for entry in batch:
            entry_bytes = len(str(entry))
            if packed_batch and approx_bytes + entry_bytes > self.max_bytes:
                break
            packed_batch.append(entry)
            approx_bytes += entry_bytes

        if not packed_batch:
            stats["status"] = "empty"
            return stats

        stats["sent"] = len(packed_batch)

        for entry in packed_batch:
            self.local_queue.collection.update_one(
                {"_id": entry["_id"]},
                {"$set": {"state": QueueState.IN_FLIGHT.value}},
            )

        try:
            response = transport(
                {
                    "device_id": self.device_id,
                    "farm_id": "",
                    "sync_id": f"sync-{int(time.time())}",
                    "messages": [e.get("data", {}) for e in packed_batch],
                }
            )
        except (
            OSError,
            RuntimeError,
            TypeError,
            ValueError,
            KeyError,
            AttributeError,
        ) as exc:
            logger.warning("Device %s: sync transport failed: %s", self.device_id, exc)
            for entry in packed_batch:
                self.local_queue.collection.update_one(
                    {"_id": entry["_id"]},
                    {
                        "$set": {
                            "state": QueueState.PENDING.value,
                            "last_error": str(exc),
                        }
                    },
                )
            stats["requeued"] = len(packed_batch)
            stats["status"] = "failed"
            return stats

        if not isinstance(response, dict) or "results" not in response:
            logger.warning("Device %s: sync response missing results[]", self.device_id)
            for entry in packed_batch:
                self.local_queue.collection.update_one(
                    {"_id": entry["_id"]},
                    {
                        "$set": {
                            "state": QueueState.PENDING.value,
                            "last_error": "missing_results",
                        }
                    },
                )
            stats["requeued"] = len(packed_batch)
            stats["status"] = "failed"
            return stats

        result_by_id = parse_results(response)

        for entry in packed_batch:
            mid = entry.get("message_id")
            status = resolve_status(result_by_id, mid)
            if is_accepted(status):
                self.local_queue.acknowledge(entry["_id"])
                if is_duplicate(status):
                    stats["duplicates"] += 1
                else:
                    stats["acknowledged"] += 1
            else:
                self.local_queue.collection.update_one(
                    {"_id": entry["_id"]},
                    {
                        "$set": {
                            "state": QueueState.PENDING.value,
                            "last_error": f"rejected:{status}",
                        }
                    },
                )
                stats["rejected"] += 1
                stats["requeued"] += 1

        stats["status"] = "success" if stats["rejected"] == 0 else "partial"
        logger.info(
            "Device %s: sync complete status=%s sent=%d ack=%d req=%d",
            self.device_id,
            stats["status"],
            stats["sent"],
            stats["acknowledged"],
            stats["requeued"],
        )
        return stats
