# -*- coding: utf-8 -*-
"""TOPRAK — LocalQueue sorgu API testleri (app/storage/local_queue.py).

`get_queue_stats` (aggregation) ve `get_status` (find_one) doğrudan
`LocalQueue` sınıfı üzerinden test edilir. Sahte db enjekte edilir —
gerçek MongoDB GEREKTİRMEZ.
"""

from unittest.mock import MagicMock

from app.iot.models import QueueState
from app.storage.local_queue import LocalQueue


def _queue_with(aggregate_rows=None, find_one_doc=None):
    """Sahte db + sahte koleksiyon ile LocalQueue kurar."""
    db = MagicMock()
    collection = db.local_buffer
    collection.aggregate.return_value = aggregate_rows or []
    collection.find_one.return_value = find_one_doc
    return LocalQueue("device_001", db_instance=db), collection


# ===== get_queue_stats: aggregation ile durum sayımı =====


def test_get_queue_stats_counts_by_state():
    """Aggregation satırlarına göre durum sayıları toplanır."""
    rows = [
        {"_id": QueueState.PENDING.value, "count": 5},
        {"_id": QueueState.IN_FLIGHT.value, "count": 2},
        {"_id": QueueState.DEAD_LETTER.value, "count": 1},
    ]
    queue, collection = _queue_with(aggregate_rows=rows)

    stats = queue.get_queue_stats()

    assert stats["device_id"] == "device_001"
    assert stats["total"] == 8  # 5 + 2 + 1
    assert stats["pending"] == 5
    assert stats["in_flight"] == 2
    assert stats["dead_letter"] == 1
    assert stats["by_state"][QueueState.PENDING.value] == 5


def test_get_queue_stats_empty_returns_zeroes():
    """Aggregation boşsa tüm sayaçlar 0 döner."""
    queue, _ = _queue_with(aggregate_rows=[])

    stats = queue.get_queue_stats()

    assert stats["total"] == 0
    assert stats["pending"] == 0
    assert stats["acknowledged"] == 0
    assert stats["retry_wait"] == 0
    assert stats["dead_letter"] == 0
    assert stats["by_state"] == {}


def test_get_queue_stats_pipeline_shape():
    """Aggregation pipeline device_id ile filtreler ve state'e göre gruplar."""
    queue, collection = _queue_with(aggregate_rows=[])

    queue.get_queue_stats()

    pipeline = collection.aggregate.call_args[0][0]
    assert pipeline[0] == {"$match": {"device_id": "device_001"}}
    assert pipeline[1]["$group"]["_id"] == "$state"
    assert pipeline[1]["$group"]["count"] == {"$sum": 1}


# ===== get_status: tek kaydı find_one ile getirir =====


def test_get_status_returns_document():
    """find_one sonucu olduğu gibi döner."""
    doc = {"_id": "e1", "state": QueueState.PENDING.value, "last_error": None}
    queue, collection = _queue_with(find_one_doc=doc)

    result = queue.get_status("e1")

    assert result == doc
    collection.find_one.assert_called_once_with({"_id": "e1"})


def test_get_status_returns_none_when_missing():
    """Kayıt yoksa None döner."""
    queue, _ = _queue_with(find_one_doc=None)

    assert queue.get_status("missing") is None
