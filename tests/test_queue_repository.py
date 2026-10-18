# -*- coding: utf-8 -*-
"""TOPRAK — QueueRepository birim testleri (şartname #8, #10, #16).

`app/storage/queue_repository.py::QueueRepository` sınıfının
kuyruk CRUD, durum geçişleri ve kapasite politikasını test eder.
Gerçek MongoDB gerektirmez — sahte collection kullanılır.
"""

from datetime import datetime
from typing import Any
from typing import Dict
from typing import List
from unittest.mock import MagicMock

import pytest

from app.iot.models import QueueState
from app.storage.queue_repository import QueueRepository


class _FakeCollection:
    """MongoDB koleksiyonunun minimal sahte sürümü."""

    def __init__(self, docs=None):
        self.docs: Dict[str, Dict[str, Any]] = {}
        self.update_one_calls = []
        self.update_many_calls = []
        self.delete_many_calls = []
        self.insert_one_calls = []
        self.count_documents_calls = []
        self.aggregate_calls = []
        self._next_id = 1

        if docs:
            for doc in docs:
                self.insert_one(doc)

    def insert_one(self, doc):
        doc_id = f"doc_{self._next_id}"
        self._next_id += 1
        stored = dict(doc)
        stored["_id"] = doc_id
        self.docs[doc_id] = stored
        self.insert_one_calls.append(doc)
        return MagicMock(inserted_id=doc_id)

    def find_one(self, filter_doc):
        for doc in self.docs.values():
            if self._matches(doc, filter_doc):
                return dict(doc)
        return None

    def update_one(self, filter_doc, update_doc):
        self.update_one_calls.append((filter_doc, update_doc))
        matched = False
        for doc in self.docs.values():
            if self._matches(doc, filter_doc):
                matched = True
                if "$set" in update_doc:
                    doc.update(update_doc["$set"])
                if "$inc" in update_doc:
                    for k, v in update_doc["$inc"].items():
                        doc[k] = doc.get(k, 0) + v
                break
        return MagicMock(modified_count=1 if matched else 0)

    def update_many(self, filter_doc, update_doc):
        self.update_many_calls.append((filter_doc, update_doc))
        count = 0
        for doc in self.docs.values():
            if self._matches(doc, filter_doc):
                if "$set" in update_doc:
                    doc.update(update_doc["$set"])
                count += 1
        return MagicMock(modified_count=count)

    def delete_one(self, filter_doc):
        for _id, doc in list(self.docs.items()):
            if self._matches(doc, filter_doc):
                del self.docs[_id]
                return MagicMock(deleted_count=1)
        return MagicMock(deleted_count=0)

    def delete_many(self, filter_doc):
        self.delete_many_calls.append(filter_doc)
        to_delete = [
            _id for _id, doc in self.docs.items() if self._matches(doc, filter_doc)
        ]
        for _id in to_delete:
            del self.docs[_id]
        return MagicMock(deleted_count=len(to_delete))

    def count_documents(self, filter_doc):
        self.count_documents_calls.append(filter_doc)
        return sum(1 for doc in self.docs.values() if self._matches(doc, filter_doc))

    def find(self, filter_doc, sort=None, limit=None, **kwargs):
        matched = [
            dict(doc) for doc in self.docs.values() if self._matches(doc, filter_doc)
        ]
        return _FakeCursor(matched)

    def aggregate(self, pipeline):
        self.aggregate_calls.append(pipeline)
        match_stage = pipeline[0] if pipeline else {}
        match_filter = match_stage.get("$match", {})
        group_stage = pipeline[1] if len(pipeline) > 1 else {}
        group_id = group_stage.get("$group", {}).get("_id", "")

        docs = [doc for doc in self.docs.values() if self._matches(doc, match_filter)]

        if group_id == "$state":
            groups: Dict[str, int] = {}
            for doc in docs:
                key = doc.get("state")
                groups[key] = groups.get(key, 0) + 1
        else:
            groups = {group_id: len(docs)}

        return [{"_id": k, "count": v} for k, v in groups.items()]

    @staticmethod
    def _matches(doc, filter_doc):
        for k, v in filter_doc.items():
            doc_val = doc.get(k)
            if isinstance(v, dict):
                if "$in" in v:
                    if doc_val not in v["$in"]:
                        return False
                elif "$gt" in v:
                    if not (doc_val is not None and doc_val > v["$gt"]):
                        return False
                elif "$lt" in v:
                    if not (doc_val is not None and doc_val < v["$lt"]):
                        return False
                else:
                    if doc_val != v:
                        return False
            elif doc_val != v:
                return False
        return True


class _FakeCursor:
    def __init__(self, docs):
        self._docs = docs
        self._sort_order = []

    def sort(self, *args, **kwargs):
        if len(args) == 2:
            key, direction = args
        else:
            key = args[0]
            direction = 1
        self._sort_order.append((key, direction))
        return self

    def _apply_sort(self):
        if not self._sort_order:
            return
        matched = list(self._docs)
        # MongoDB semantic: ilk sort anahtari birincil, ikincisi ayracidir.
        # _FakeCursor siralari siralama uygulayarak ekler, bu yuzden sondan
        # başa dogru siralamak gerekir (en son eklenen en az onemli).
        for key, direction in reversed(self._sort_order):
            reverse = direction == -1
            matched.sort(key=lambda d: d.get(key, 0), reverse=reverse)
        self._docs = matched

    def limit(self, n):
        self._apply_sort()
        self._docs = self._docs[:n]
        return self

    def __iter__(self):
        self._apply_sort()
        return iter(self._docs)

    def __len__(self):
        self._apply_sort()
        return len(self._docs)


def _make_repo(entries=None):
    fake_db = MagicMock()
    fake_collection = _FakeCollection(entries)
    fake_db.local_buffer = fake_collection
    return QueueRepository(db_instance=fake_db), fake_collection


def _entry(
    message_id,
    state=QueueState.PENDING.value,
    priority=0,
    device_id="device_001",
    **extra,
):
    doc = {
        "device_id": device_id,
        "data_type": "measurement",
        "data": {},
        "message_id": message_id,
        "created_at": datetime.utcnow(),
        "state": state,
        "attempted_sync_count": 0,
        "last_sync_attempt": None,
        "next_retry_at": None,
        "last_error": None,
        "priority": priority,
        "priority_level": None,
    }
    doc.update(extra)
    return doc


# ===== insert_entry =====


def test_insert_entry_creates_document():
    repo, collection = _make_repo()
    entry_id = repo.insert_entry(
        device_id="dev-1",
        data_type="measurement",
        data={"temperature": 21.5},
        message_id="m1",
        priority=0,
    )

    assert entry_id is not None
    doc = collection.find_one({"message_id": "m1"})
    assert doc is not None
    assert doc["state"] == QueueState.PENDING.value
    assert doc["device_id"] == "dev-1"
    assert doc["priority"] == 0


def test_insert_entry_sets_pending_by_default():
    repo, collection = _make_repo()
    repo.insert_entry(
        device_id="dev-1",
        data_type="event",
        data={"severity": "high"},
        message_id="m2",
    )
    doc = collection.find_one({"message_id": "m2"})
    assert doc["state"] == QueueState.PENDING.value


# ===== acknowledge =====


def test_acknowledge_marks_acknowledged():
    repo, collection = _make_repo([_entry("m1")])
    doc = collection.find_one({"message_id": "m1"})
    entry_id = doc["_id"]

    assert repo.acknowledge(entry_id) is True
    updated = collection.find_one({"_id": entry_id})
    assert updated["state"] == QueueState.ACKNOWLEDGED.value
    assert updated["acknowledged_at"] is not None


def test_acknowledge_unknown_id_returns_false():
    repo, collection = _make_repo()
    assert repo.acknowledge("nonexistent") is False


# ===== mark_in_flight =====


def test_mark_in_flight_changes_pending_to_in_flight():
    repo, collection = _make_repo([_entry("m1")])
    doc = collection.find_one({"message_id": "m1"})
    entry_id = doc["_id"]

    assert repo.mark_in_flight(entry_id) is True
    updated = collection.find_one({"_id": entry_id})
    assert updated["state"] == QueueState.IN_FLIGHT.value


def test_mark_in_flight_only_from_pending():
    repo, collection = _make_repo([_entry("m1", state=QueueState.ACKNOWLEDGED.value)])
    doc = collection.find_one({"message_id": "m1"})
    entry_id = doc["_id"]

    assert repo.mark_in_flight(entry_id) is False


# ===== mark_pending =====


def test_mark_pending_changes_in_flight_back_to_pending():
    repo, collection = _make_repo([_entry("m1", state=QueueState.IN_FLIGHT.value)])
    doc = collection.find_one({"message_id": "m1"})
    entry_id = doc["_id"]

    assert repo.mark_pending(entry_id, error="timeout") is True
    updated = collection.find_one({"_id": entry_id})
    assert updated["state"] == QueueState.PENDING.value
    assert updated["last_error"] == "timeout"
    assert updated["last_sync_attempt"] is not None


# ===== mark_retry_wait =====


def test_mark_retry_wait_sets_next_retry_at():
    repo, collection = _make_repo([_entry("m1")])
    doc = collection.find_one({"message_id": "m1"})
    entry_id = doc["_id"]
    next_retry = datetime.utcnow()

    assert repo.mark_retry_wait(entry_id, next_retry, error="network") is True
    updated = collection.find_one({"_id": entry_id})
    assert updated["state"] == QueueState.RETRY_WAIT.value
    assert updated["next_retry_at"] == next_retry
    assert updated["last_error"] == "network"


# ===== mark_dead_letter =====


def test_mark_dead_letter():
    repo, collection = _make_repo([_entry("m1")])
    doc = collection.find_one({"message_id": "m1"})
    entry_id = doc["_id"]

    assert repo.mark_dead_letter(entry_id, "permanent") is True
    updated = collection.find_one({"_id": entry_id})
    assert updated["state"] == QueueState.DEAD_LETTER.value
    assert updated["last_error"] == "permanent"


# ===== increment_attempt =====


def test_increment_attempt_increases_counter():
    repo, collection = _make_repo([_entry("m1")])
    doc = collection.find_one({"message_id": "m1"})
    entry_id = doc["_id"]

    assert repo.increment_attempt(entry_id) is True
    updated = collection.find_one({"_id": entry_id})
    assert updated["attempted_sync_count"] == 1


# ===== get_by_id =====


def test_get_by_id_returns_entry():
    repo, collection = _make_repo([_entry("m1")])
    doc = collection.find_one({"message_id": "m1"})
    entry_id = doc["_id"]

    found = repo.get_by_id(entry_id)
    assert found is not None
    assert found["message_id"] == "m1"


def test_get_by_id_unknown_returns_none():
    repo, collection = _make_repo()
    assert repo.get_by_id("nonexistent") is None


# ===== get_pending =====


def test_get_pending_returns_pending_sorted_by_priority():
    repo, collection = _make_repo(
        [
            _entry("m1", priority=2),
            _entry("m2", priority=0),
            _entry("m3", priority=1),
        ]
    )

    pending = repo.get_pending("device_001", limit=10)
    ids = [d["message_id"] for d in pending]
    assert ids == ["m2", "m3", "m1"]  # priority 0, 1, 2


def test_get_pending_respects_limit():
    repo, collection = _make_repo(
        [
            _entry("m1"),
            _entry("m2"),
            _entry("m3"),
        ]
    )

    pending = repo.get_pending("device_001", limit=2)
    assert len(pending) == 2


# ===== get_in_flight =====


def test_get_in_flight_returns_in_flight():
    repo, collection = _make_repo(
        [
            _entry("m1", state=QueueState.IN_FLIGHT.value),
            _entry("m2", state=QueueState.PENDING.value),
        ]
    )

    in_flight = repo.get_in_flight("device_001")
    assert len(in_flight) == 1
    assert in_flight[0]["message_id"] == "m1"


# ===== get_by_state =====


def test_get_by_state_filters_by_state():
    repo, collection = _make_repo(
        [
            _entry("m1", state=QueueState.ACKNOWLEDGED.value),
            _entry("m2", state=QueueState.PENDING.value),
        ]
    )

    acked = repo.get_by_state("device_001", QueueState.ACKNOWLEDGED)
    assert len(acked) == 1
    assert acked[0]["message_id"] == "m1"


# ===== count_by_state =====


def test_count_by_state_groups_correctly():
    repo, collection = _make_repo(
        [
            _entry("m1", state=QueueState.PENDING.value),
            _entry("m2", state=QueueState.PENDING.value),
            _entry("m3", state=QueueState.ACKNOWLEDGED.value),
        ]
    )

    counts = repo.count_by_state("device_001")
    assert counts.get(QueueState.PENDING.value) == 2
    assert counts.get(QueueState.ACKNOWLEDGED.value) == 1


# ===== count_pending / count_total =====


def test_count_pending():
    repo, collection = _make_repo(
        [
            _entry("m1", state=QueueState.PENDING.value),
            _entry("m2", state=QueueState.PENDING.value),
            _entry("m3", state=QueueState.ACKNOWLEDGED.value),
        ]
    )

    assert repo.count_pending("device_001") == 2


def test_count_total():
    repo, collection = _make_repo(
        [
            _entry("m1"),
            _entry("m2"),
            _entry("m3"),
        ]
    )

    assert repo.count_total("device_001") == 3


# ===== delete_acknowledged =====


def test_delete_acknowledged_removes_acked():
    repo, collection = _make_repo(
        [
            _entry("m1", state=QueueState.ACKNOWLEDGED.value),
            _entry("m2", state=QueueState.PENDING.value),
            _entry("m3", state=QueueState.ACKNOWLEDGED.value),
        ]
    )

    deleted = repo.delete_acknowledged("device_001")
    assert deleted == 2

    remaining = list(collection.find({"device_id": "device_001"}))
    assert len(remaining) == 1
    assert remaining[0]["message_id"] == "m2"


# ===== delete_dead_letter =====


def test_delete_dead_letter_removes_dead():
    repo, collection = _make_repo(
        [
            _entry("m1", state=QueueState.DEAD_LETTER.value),
            _entry("m2", state=QueueState.PENDING.value),
        ]
    )

    deleted = repo.delete_dead_letter("device_001")
    assert deleted == 1

    remaining = list(collection.find({"device_id": "device_001"}))
    assert len(remaining) == 1
    assert remaining[0]["message_id"] == "m2"


# ===== delete_by_message_id =====


def test_delete_by_message_id():
    repo, collection = _make_repo(
        [
            _entry("m1"),
            _entry("m2"),
        ]
    )

    deleted = repo.delete_by_message_id("device_001", "m1")
    assert deleted == 1

    remaining = list(collection.find({"device_id": "device_001"}))
    assert len(remaining) == 1
    assert remaining[0]["message_id"] == "m2"


# ===== enforce_capacity =====


def test_enforce_capacity_under_limit_deletes_nothing():
    repo, collection = _make_repo(
        [
            _entry("m1"),
            _entry("m2"),
        ]
    )

    deleted = repo.enforce_capacity("device_001", max_entries=100, warning_threshold=80)
    assert deleted == 0
    assert repo.count_total("device_001") == 2


def test_enforce_capacity_warning_at_threshold(caplog):
    """Uyarı eşiğine ulaşıldığında log üretilir, silinmez."""
    repo, collection = _make_repo(
        [
            _entry("m1"),
            _entry("m2"),
            _entry("m3"),
        ]
    )

    import logging

    with caplog.at_level(logging.WARNING, logger="app.storage.queue_repository"):
        deleted = repo.enforce_capacity(
            "device_001", max_entries=100, warning_threshold=3
        )

    assert deleted == 0
    assert any("queue at" in r.getMessage() for r in caplog.records)


def test_enforce_capacity_deletes_acknowledged_first():
    """max_entries aşıldığında önce ACKNOWLEDGED silinir."""
    repo, collection = _make_repo(
        [
            _entry("m1", state=QueueState.ACKNOWLEDGED.value),
            _entry("m2", state=QueueState.ACKNOWLEDGED.value),
            _entry("m3", state=QueueState.PENDING.value),
            _entry("m4", state=QueueState.PENDING.value),
        ]
    )

    deleted = repo.enforce_capacity("device_001", max_entries=3, warning_threshold=100)
    assert deleted == 2  # iki ACKNOWLEDGED silinir

    remaining = {d["message_id"] for d in collection.find({"device_id": "device_001"})}
    assert remaining == {"m3", "m4"}


def test_enforce_capacity_preserves_p0_and_in_flight():
    """P0_CRITICAL ve IN_FLIGHT asla silinmez."""
    repo, collection = _make_repo(
        [
            _entry("m1", priority=0, state=QueueState.PENDING.value),  # P0
            _entry("m2", priority=1, state=QueueState.IN_FLIGHT.value),  # IN_FLIGHT
            _entry("m3", priority=1, state=QueueState.PENDING.value),  # silinebilir
        ]
    )

    deleted = repo.enforce_capacity("device_001", max_entries=2, warning_threshold=100)
    assert deleted == 1  # yalnızca m3 silinir

    remaining = {d["message_id"] for d in collection.find({"device_id": "device_001"})}
    assert remaining == {"m1", "m2"}


def test_enforce_capacity_evicts_oldest_non_p0_first():
    """Aynı öncelikte en eski kayıt önce silinir; P0 asla silinmez."""
    repo, collection = _make_repo(
        [
            _entry("m1", priority=1, state=QueueState.PENDING.value),
            _entry("m2", priority=1, state=QueueState.PENDING.value),
            _entry("m3", priority=0, state=QueueState.PENDING.value),  # P0, koru
        ]
    )

    # 3 kayıt, max_entries=2, P0 korunur → 2 non-P0 silinir, remaining=1 (≤2)
    deleted = repo.enforce_capacity("device_001", max_entries=2, warning_threshold=100)
    assert deleted == 2

    remaining = {d["message_id"] for d in collection.find({"device_id": "device_001"})}
    assert remaining == {"m3"}  # yalnızca P0 kalır


# ===== ping =====


def test_ping_returns_true():
    repo, collection = _make_repo([_entry("m1")])
    assert repo.ping() is True


def test_ping_returns_false_on_error():
    from pymongo.errors import PyMongoError

    repo, collection = _make_repo()
    collection.find_one = MagicMock(side_effect=PyMongoError("db down"))
    assert repo.ping() is False
