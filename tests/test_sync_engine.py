# -*- coding: utf-8 -*-
"""TOPRAK — SyncEngine birim testleri (şartname §10.2, §13.1; Senaryo A/D/E/F).

`app/sync/sync_engine.py::SyncEngine` kuyruktan batch alıp BAĞIMSIZ bir
`transport` callback ile gönderir ve sunucunun mesaj bazlı yanıtını işler:

    * Kısmi başarı desteklenir — mesaj bazlı accepted/duplicate/rejected (§13.1)
    * Transport hatasında tüm batch PENDING'e geri alınır ("failed", requeued)
    * Yanıt doğrulanamazsa (dict değil / results yok) hiçbir mesaj kabul
      sayılmaz — hepsi geri kuyruğa alınır (§10.2 güvenlik kuralı)
    * Gönderim öncesi mesajlar IN_FLIGHT işaretlenir (§8.2)

Kuyruk sahte (basit yardımcı sınıf) enjekte edilir, transport bir lambda'dır —
gerçek ağ/hardware/MongoDB GEREKTİRMEZ (Kural 13/15).
"""

import time
from unittest.mock import MagicMock

from app.iot.models import QueueState
from app.sync.sync_engine import SyncEngine


class _FakeQueue:
    """`LocalQueue` yerine geçen sahte kuyruk: dequeue + acknowledge + update."""

    def __init__(self, entries=None):
        self.entries = list(entries or [])
        self.acknowledged = []  # acknowledge() ile kuyruktan çıkarılan _id'ler
        self.updates = []  # collection.update_one çağrıları
        self.collection = MagicMock()
        self.collection.update_one.side_effect = self._record_update

    def _record_update(self, filter_doc, update_doc):
        self.updates.append((filter_doc, update_doc))
        return MagicMock(modified_count=1)

    def get_queue_stats(self):
        return {"pending": len(self.entries)}

    def dequeue(self, limit=100):
        return self.entries[:limit]

    def acknowledge(self, entry_id):
        self.acknowledged.append(entry_id)


def _entry(entry_id, message_id, data=None):
    """Kuyruk kaydı (dequeue dönüşü gibi)."""
    payload = {"message_id": message_id, "readings": []}
    if data is not None:
        payload = data
    return {
        "_id": entry_id,
        "device_id": "device_001",
        "data_type": "measurement",
        "data": payload,
        "message_id": message_id,
        "state": QueueState.PENDING.value,
    }


def _ok_transport(results):
    """Verilen `results` listesini dönen başarılı transport."""

    def transport(payload):
        return {"results": results}

    return transport


# ===== Senaryo A: normal bağlantı, tam başarı =====


def test_sync_all_accepted():
    """Tüm mesajlar kabul edilirse status=success, acknowledged sayısı sent'a eşit."""
    queue = _FakeQueue([_entry("e1", "m1"), _entry("e2", "m2")])
    engine = SyncEngine("device_001", local_queue=queue)

    stats = engine.sync(
        _ok_transport(
            [
                {"message_id": "m1", "status": "accepted"},
                {"message_id": "m2", "status": "accepted"},
            ]
        )
    )

    assert stats["status"] == "success"
    assert stats["sent"] == 2
    assert stats["acknowledged"] == 2
    assert stats["duplicates"] == 0
    assert stats["rejected"] == 0
    assert sorted(queue.acknowledged) == ["e1", "e2"]


def test_sync_duplicates_counted():
    """Duplicate yanıtı da başarı sayılır: acknowledged değil duplicates artar (Senaryo D)."""
    queue = _FakeQueue([_entry("e1", "m1"), _entry("e2", "m2")])
    engine = SyncEngine("device_001", local_queue=queue)

    stats = engine.sync(
        _ok_transport(
            [
                {"message_id": "m1", "status": "accepted"},
                {"message_id": "m2", "status": "duplicate"},
            ]
        )
    )

    assert stats["status"] == "success"
    assert stats["acknowledged"] == 1
    assert stats["duplicates"] == 1
    # Duplicate de kabul edildiğinden kuyruktan çıkarılır.
    assert sorted(queue.acknowledged) == ["e1", "e2"]


def test_sync_partial_success():
    """Bazı mesajlar reddedilirse status=partial; reddedilenler geri kuyruğa alınır."""
    queue = _FakeQueue([_entry("e1", "m1"), _entry("e2", "m2"), _entry("e3", "m3")])
    engine = SyncEngine("device_001", local_queue=queue)

    stats = engine.sync(
        _ok_transport(
            [
                {"message_id": "m1", "status": "accepted"},
                {"message_id": "m2", "status": "rejected"},
                {"message_id": "m3", "status": "accepted"},
            ]
        )
    )

    assert stats["status"] == "partial"
    assert stats["sent"] == 3
    assert stats["acknowledged"] == 2
    assert stats["rejected"] == 1
    assert stats["requeued"] == 1
    # Yalnızca kabul edilenler kuyruktan silindi.
    assert sorted(queue.acknowledged) == ["e1", "e3"]
    # Reddedilen PENDING'e alındı (sonraki denemede yeniden gönderilir).
    rejected_updates = [u for u in queue.updates if u[0]["_id"] == "e2"]
    assert rejected_updates
    # Son update geri-kuyruk update'ıdır (ilk update IN_FLIGHT işaretidir).
    assert rejected_updates[-1][1]["$set"]["state"] == QueueState.PENDING.value


def test_sync_unknown_message_rejected():
    """Sunucu yanıtında olmayan mesaj 'rejected' sayılır ve geri kuyruğa alınır (§10.2)."""
    queue = _FakeQueue([_entry("e1", "m1"), _entry("e2", "m2")])
    engine = SyncEngine("device_001", local_queue=queue)

    # Yanıt yalnızca m1 içeriyor — m2 yok.
    stats = engine.sync(_ok_transport([{"message_id": "m1", "status": "accepted"}]))

    assert stats["status"] == "partial"
    assert stats["acknowledged"] == 1
    assert stats["rejected"] == 1
    assert queue.acknowledged == ["e1"]


def test_sync_unknown_status_normalized_rejected():
    """Sunucu beklenmedik bir status döndürürse mesaj reddedilir (güvenli taraf)."""
    queue = _FakeQueue([_entry("e1", "m1")])
    engine = SyncEngine("device_001", local_queue=queue)

    stats = engine.sync(_ok_transport([{"message_id": "m1", "status": "weird_value"}]))

    assert stats["status"] == "partial"
    assert stats["rejected"] == 1
    assert stats["acknowledged"] == 0
    assert queue.acknowledged == []


# ===== Senaryo F: transport hatası — tüm batch geri kuyruğa alınır =====


def test_sync_transport_error_requeues_all():
    """Transport ağ hatası verirse hiçbir mesaj silinmez; status=failed."""
    queue = _FakeQueue([_entry("e1", "m1"), _entry("e2", "m2")])
    engine = SyncEngine("device_001", local_queue=queue)

    def broken_transport(payload):
        raise OSError("connection refused")

    stats = engine.sync(broken_transport)

    assert stats["status"] == "failed"
    assert stats["sent"] == 2
    assert stats["requeued"] == 2
    assert stats["acknowledged"] == 0
    # Hiçbir kayıt silinmedi.
    assert queue.acknowledged == []
    # Tüm kayıtlar PENDING'e (hatayla birlikte) geri alındı.
    # (İlk iki update IN_FLIGHT işaretidir; geri kuyruk update'ları sonradadır.)
    requeue_updates = queue.updates[2:]
    assert len(requeue_updates) == 2
    for filter_doc, update_doc in requeue_updates:
        assert update_doc["$set"]["state"] == QueueState.PENDING.value
        assert "connection refused" in update_doc["$set"]["last_error"]


def test_sync_missing_results_requeues_all():
    """Yanıtta results[] yoksa doğrulanamaz: tümü geri kuyruğa alınır (§10.2)."""
    queue = _FakeQueue([_entry("e1", "m1")])
    engine = SyncEngine("device_001", local_queue=queue)

    stats = engine.sync(lambda payload: {"unexpected": True})

    assert stats["status"] == "failed"
    assert stats["requeued"] == 1
    assert queue.acknowledged == []
    # İlk update IN_FLIGHT işaretidir; geri kuyruk update'ı sonradadır.
    assert queue.updates[-1][1]["$set"]["last_error"] == "missing_results"


def test_sync_non_dict_response_requeues_all():
    """Yanıt dict değilse (ör. liste/None) doğrulanamaz: tümü geri kuyruğa alınır."""
    queue = _FakeQueue([_entry("e1", "m1")])
    engine = SyncEngine("device_001", local_queue=queue)

    stats = engine.sync(lambda payload: ["not", "a", "dict"])

    assert stats["status"] == "failed"
    assert stats["requeued"] == 1
    assert queue.acknowledged == []


# ===== Boş kuyruk / sınır durumları =====


def test_sync_empty_queue_returns_empty_status():
    """Kuyrukta bekleyen kayıt yoksa transport hiç çağrılmaz, status=empty."""
    queue = _FakeQueue([])
    engine = SyncEngine("device_001", local_queue=queue)
    transport_calls = []

    stats = engine.sync(lambda payload: transport_calls.append(payload))

    assert stats["status"] == "empty"
    assert stats["sent"] == 0
    assert stats["pending"] == 0
    assert transport_calls == []


def test_sync_marks_in_flight_before_send():
    """Gönderim öncesi mesajlar IN_FLIGHT işaretlenir (§8.2 — restart kurtarması)."""
    queue = _FakeQueue([_entry("e1", "m1")])
    engine = SyncEngine("device_001", local_queue=queue)
    seen_states = []

    def transport(payload):
        # Transport anında mesaj IN_FLIGHT durumunda olmalı.
        seen_states.append(queue.updates[0][1]["$set"]["state"])
        return {"results": [{"message_id": "m1", "status": "accepted"}]}

    engine.sync(transport)

    assert seen_states == [QueueState.IN_FLIGHT.value]


def test_sync_payload_shape():
    """Transport'a gönderilen payload device_id/farm_id/sync_id/messages içerir."""
    queue = _FakeQueue([_entry("e1", "m1", data={"message_id": "m1", "temp": 21.5})])
    engine = SyncEngine("device_001", local_queue=queue)
    seen_payload = {}

    def transport(payload):
        seen_payload.update(payload)
        return {"results": [{"message_id": "m1", "status": "accepted"}]}

    engine.sync(transport)

    assert seen_payload["device_id"] == "device_001"
    assert seen_payload["farm_id"] == ""
    assert seen_payload["sync_id"].startswith("sync-")
    assert seen_payload["messages"] == [{"message_id": "m1", "temp": 21.5}]


def test_sync_respects_max_records_limit():
    """max_records: batch o kadarıyla sınırlanır (kuyrukta daha fazla olsa bile)."""
    entries = [_entry(f"e{i}", f"m{i}") for i in range(10)]
    queue = _FakeQueue(entries)
    engine = SyncEngine("device_001", max_records=3, local_queue=queue)

    stats = engine.sync(
        _ok_transport([{"message_id": f"m{i}", "status": "accepted"} for i in range(3)])
    )

    assert stats["sent"] == 3
    assert stats["acknowledged"] == 3
    # dequeue(limit=max_records) ile çağrıldı.
    assert queue.acknowledged == ["e0", "e1", "e2"]


def test_sync_respects_max_bytes_limit():
    """max_bytes: batch bayt sınırını aşarsa paketleme durdurulur (batch bölünür)."""
    entries = [_entry(f"e{i}", f"m{i}") for i in range(5)]
    queue = _FakeQueue(entries)
    # Küçük bir bayt sınırı: ilk kayıt sonrası sınır aşılır, paketleme durur.
    engine = SyncEngine("device_001", max_records=10, max_bytes=200, local_queue=queue)

    stats = engine.sync(_ok_transport([{"message_id": "m0", "status": "accepted"}]))

    # Yalnızca bir kayıt paketlendi (diğerleri sonraki sync'a kalır).
    assert stats["sent"] == 1
    assert stats["acknowledged"] == 1


def test_sync_empty_after_dequeue_returns_empty():
    """pending > 0 ama dequeue boş dönerse (başka işlem tüketti) status=empty."""
    queue = _FakeQueue([])
    queue.get_queue_stats = lambda: {"pending": 5}  # sahte: pending var ama dequeue boş
    queue.dequeue = lambda limit=100: []
    engine = SyncEngine("device_001", local_queue=queue)

    stats = engine.sync(lambda payload: {"results": []})

    assert stats["status"] == "empty"
    assert stats["sent"] == 0


def test_sync_empty_yielding_batch_returns_empty():
    """dequeue truthy ama iterasyonu boş bir sonuç döndürürse (savunma dalı)
    paketleme yapılamaz; transport hiç çağrılmaz, status=empty döner."""
    queue = _FakeQueue([])
    queue.get_queue_stats = lambda: {"pending": 3}
    # Truthy (boş liste değil) ama `for entry in batch` hiç kayıt döndürmez.
    queue.dequeue = lambda limit=100: MagicMock()
    engine = SyncEngine("device_001", local_queue=queue)
    transport_calls = []

    stats = engine.sync(lambda payload: transport_calls.append(payload))

    assert stats["status"] == "empty"
    assert stats["sent"] == 0
    assert transport_calls == []
