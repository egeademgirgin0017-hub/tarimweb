# -*- coding: utf-8 -*-
"""TOPRAK — LocalQueue birim testleri (şartname §8, §10).

`app/storage/local_queue.py::LocalQueue` kuyruğun CRUD ve durum geçişlerini
test eder. Gerçek MongoDB gerektirmez — sahte db instance'ı enjekte edilir.
"""

from datetime import datetime
from unittest.mock import MagicMock

import pytest

from app.iot.models import QueueState
from app.storage.local_queue import LocalQueue


class _FakeCollection:
    """MongoDB koleksiyonunun minimal sahte sürümü."""

    def __init__(self):
        self.docs = {}
        self.update_one_calls = []
        self.delete_many_calls = []
        self.insert_one_calls = []
        self.aggregate_calls = []
        self.count_documents_calls = []

    def insert_one(self, doc):
        doc_id = str(len(self.docs) + 1)
        self.docs[doc_id] = dict(doc)
        self.docs[doc_id]["_id"] = doc_id
        self.insert_one_calls.append(doc)
        return MagicMock(inserted_id=doc_id)

    def find_one(self, filter_doc):
        for doc in self.docs.values():
            if all(doc.get(k) == v for k, v in filter_doc.items()):
                return dict(doc)
        return None

    def update_one(self, filter_doc, update_doc):
        self.update_one_calls.append((filter_doc, update_doc))
        matched = False
        for doc in self.docs.values():
            if all(doc.get(k) == v for k, v in filter_doc.items()):
                matched = True
                if "$set" in update_doc:
                    doc.update(update_doc["$set"])
                if "$inc" in update_doc:
                    for k, v in update_doc["$inc"].items():
                        doc[k] = doc.get(k, 0) + v
                break
        return MagicMock(modified_count=1 if matched else 0)

    def _matches_filter(self, doc, filter_doc):
        for k, v in filter_doc.items():
            if isinstance(v, dict) and "$in" in v:
                if doc.get(k) not in v["$in"]:
                    return False
            elif doc.get(k) != v:
                return False
        return True

    def update_many(self, filter_doc, update_doc):
        count = 0
        for doc in self.docs.values():
            if self._matches_filter(doc, filter_doc):
                if "$set" in update_doc:
                    doc.update(update_doc["$set"])
                count += 1
        return MagicMock(modified_count=count)

    def delete_many(self, filter_doc):
        to_delete = [
            _id
            for _id, doc in self.docs.items()
            if all(doc.get(k) == v for k, v in filter_doc.items())
        ]
        for _id in to_delete:
            del self.docs[_id]
        return MagicMock(deleted_count=len(to_delete))

    def count_documents(self, filter_doc):
        count = sum(
            1
            for doc in self.docs.values()
            if all(doc.get(k) == v for k, v in filter_doc.items())
        )
        self.count_documents_calls.append(filter_doc)
        return count

    def find(self, filter_doc, sort=None, limit=None, **kwargs):
        # Sahte implementasyon: sort ve limit'i uygular
        matched = [
            doc
            for doc in self.docs.values()
            if all(doc.get(k) == v for k, v in filter_doc.items())
        ]

        if sort:
            for key, direction in reversed(sort):
                matched.sort(key=lambda d: d.get(key, 0), reverse=(direction == -1))

        if limit is not None:
            matched = matched[:limit]

        return _FakeCursor(matched)

    def aggregate(self, pipeline):
        self.aggregate_calls.append(pipeline)
        # Basit $match + $group desteği
        match_stage = pipeline[0] if pipeline else {}
        match_filter = match_stage.get("$match", {})
        group_stage = pipeline[1] if len(pipeline) > 1 else {}
        group_id = group_stage.get("$group", {}).get("_id", "")

        docs = [
            doc
            for doc in self.docs.values()
            if all(doc.get(k) == v for k, v in match_filter.items())
        ]

        if group_id == "$state":
            groups = {}
            for doc in docs:
                key = doc.get("state")
                groups[key] = groups.get(key, 0) + 1
        else:
            groups = {group_id: len(docs)}

        return [{"_id": k, "count": v} for k, v in groups.items()]


class _FakeCursor:
    def __init__(self, docs):
        self._docs = docs
        self._sort_keys = []
        self._limit_n = None

    def sort(self, *args, **kwargs):
        if len(args) == 2:
            key, direction = args
        else:
            key = args[0]
            direction = 1
        self._sort_keys.append((key, direction))
        reverse = direction == -1
        self._docs.sort(key=lambda d: d.get(key, 0), reverse=reverse)
        return self

    def limit(self, n):
        self._limit_n = n
        self._docs = self._docs[:n]
        return self

    def __iter__(self):
        return iter(self._docs)

    def __len__(self):
        return len(self._docs)


def _make_queue(entries=None):
    """Sahte MongoDB ile LocalQueue örneği oluşturur."""
    fake_db = MagicMock()
    fake_db.local_buffer = _FakeCollection()
    if entries:
        for entry in entries:
            fake_db.local_buffer.insert_one(entry)
    return LocalQueue(device_id="device_001", db_instance=fake_db)


# ===== enqueue =====


def test_enqueue_adds_entry():
    queue = _make_queue()
    entry_id = queue.enqueue(
        message_id="m1",
        data_type="measurement",
        data={"temperature": 21.5},
        priority=0,
    )
    assert entry_id is not None
    doc = queue.collection.find_one({"message_id": "m1"})
    assert doc is not None
    assert doc["state"] == QueueState.PENDING.value
    assert doc["attempted_sync_count"] == 0


def test_enqueue_priority_level_stored():
    queue = _make_queue()
    queue.enqueue(
        message_id="m2",
        data_type="event",
        data={"severity": "high"},
        priority_level="P0",
    )
    doc = queue.collection.find_one({"message_id": "m2"})
    assert doc["priority_level"] == "P0"


# ===== dequeue =====


def test_dequeue_returns_pending_and_marks_in_flight():
    queue = _make_queue()
    queue.enqueue(message_id="m1", data_type="measurement", data={"t": 1.0})
    queue.enqueue(message_id="m2", data_type="measurement", data={"t": 2.0})

    batch = queue.dequeue(limit=10)
    assert len(batch) == 2
    for doc in batch:
        assert doc["state"] == QueueState.IN_FLIGHT.value


def test_dequeue_respects_limit():
    queue = _make_queue()
    for i in range(5):
        queue.enqueue(message_id=f"m{i}", data_type="measurement", data={"t": i})

    batch = queue.dequeue(limit=2)
    assert len(batch) == 2


def test_dequeue_empty_returns_empty():
    queue = _make_queue()
    batch = queue.dequeue(limit=10)
    assert batch == []


# ===== get_in_flight =====


def test_get_in_flight_returns_in_flight_entries():
    queue = _make_queue()
    queue.enqueue(message_id="m1", data_type="measurement", data={})
    queue.enqueue(message_id="m2", data_type="measurement", data={})

    # Birini IN_FLIGHT yap
    doc = queue.collection.find_one({"message_id": "m1"})
    queue.collection.update_one(
        {"_id": doc["_id"]},
        {"$set": {"state": QueueState.IN_FLIGHT.value}},
    )

    in_flight = queue.get_in_flight()
    assert len(in_flight) == 1
    assert in_flight[0]["message_id"] == "m1"


def test_get_in_flight_empty_when_none():
    queue = _make_queue()
    queue.enqueue(message_id="m1", data_type="measurement", data={})
    assert queue.get_in_flight() == []


# ===== recover_in_flight =====


def test_recover_in_flight_marks_in_flight_to_retry_wait():
    queue = _make_queue()
    queue.enqueue(message_id="m1", data_type="measurement", data={})
    queue.enqueue(message_id="m2", data_type="measurement", data={})

    # Her ikisini IN_FLIGHT yap
    for mid in ("m1", "m2"):
        doc = queue.collection.find_one({"message_id": mid})
        queue.collection.update_one(
            {"_id": doc["_id"]},
            {"$set": {"state": QueueState.IN_FLIGHT.value}},
        )

    recovered = queue.recover_in_flight(max_attempts=1)
    assert recovered == 2

    for mid in ("m1", "m2"):
        doc = queue.collection.find_one({"message_id": mid})
        assert doc["state"] == QueueState.RETRY_WAIT.value


def test_recover_in_flight_empty_returns_zero():
    queue = _make_queue()
    assert queue.recover_in_flight(max_attempts=1) == 0


# ===== acknowledge =====


def test_acknowledge_marks_acknowledged():
    queue = _make_queue()
    queue.enqueue(message_id="m1", data_type="measurement", data={})
    doc = queue.collection.find_one({"message_id": "m1"})
    entry_id = doc["_id"]

    assert queue.acknowledge(entry_id) is True
    updated = queue.collection.find_one({"_id": entry_id})
    assert updated["state"] == QueueState.ACKNOWLEDGED.value
    assert updated["acknowledged_at"] is not None


def test_acknowledge_unknown_id_returns_false():
    queue = _make_queue()
    assert queue.acknowledge("nonexistent_id") is False


# ===== retry =====


def test_retry_marks_in_flight_back_to_pending():
    queue = _make_queue()
    queue.enqueue(message_id="m1", data_type="measurement", data={})
    doc = queue.collection.find_one({"message_id": "m1"})
    entry_id = doc["_id"]

    # Önce IN_FLIGHT yap
    queue.collection.update_one(
        {"_id": entry_id},
        {"$set": {"state": QueueState.IN_FLIGHT.value}},
    )

    assert queue.retry(entry_id, error="timeout") is True
    updated = queue.collection.find_one({"_id": entry_id})
    assert updated["state"] == QueueState.PENDING.value
    assert updated["last_error"] == "timeout"


# ===== mark_dead_letter =====


def test_mark_dead_letter():
    queue = _make_queue()
    queue.enqueue(message_id="m1", data_type="measurement", data={})
    doc = queue.collection.find_one({"message_id": "m1"})
    entry_id = doc["_id"]

    assert queue.mark_dead_letter(entry_id, "permanent_error") is True
    updated = queue.collection.find_one({"_id": entry_id})
    assert updated["state"] == QueueState.DEAD_LETTER.value
    assert updated["last_error"] == "permanent_error"


# ===== get_queue_stats =====


def test_get_queue_stats_groups_by_state():
    queue = _make_queue()
    queue.enqueue(message_id="m1", data_type="measurement", data={})
    queue.enqueue(message_id="m2", data_type="measurement", data={})
    queue.enqueue(message_id="m3", data_type="measurement", data={})

    # Bir tanesini acknowledge et
    doc = queue.collection.find_one({"message_id": "m1"})
    queue.acknowledge(doc["_id"])

    stats = queue.get_queue_stats()
    assert stats["device_id"] == "device_001"
    assert stats["total"] == 3
    assert stats["acknowledged"] == 1
    assert stats["pending"] == 2


# ===== get_status =====


def test_get_status_returns_entry():
    queue = _make_queue()
    queue.enqueue(message_id="m1", data_type="measurement", data={})
    doc = queue.collection.find_one({"message_id": "m1"})
    entry_id = doc["_id"]

    status = queue.get_status(entry_id)
    assert status is not None
    assert status["message_id"] == "m1"
