# -*- coding: utf-8 -*-
"""TOPRAK — comms_api yeni endpoint'leri entegrasyon testleri.

`app/iot/comms_api.py`'ye eklenen lot sistemi endpoint'lerini test eder:
- GET  /devices/<device_id>/queue-stats
- GET  /devices/<device_id>/communication-config
- PUT  /devices/<device_id>/communication-config
- GET  /devices/<device_id>/buffer

Gerçek MongoDB gerektirmez — `comms_api.db` ve `app.storage.queue_repository.db`
mock'lanır; cihaz doğrulaması `app.core.security.verify_device_token` sahtelenir.
"""

from datetime import datetime
from typing import Any
from typing import Dict
from typing import List
from unittest.mock import MagicMock

import pytest
from flask import Flask

from app.iot.comms_api import iot_bp


class _FakeCollection:
    """MongoDB koleksiyonunun minimal sahte sürümü."""

    def __init__(self, docs=None):
        self.docs: Dict[str, Dict[str, Any]] = {}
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
        return MagicMock(inserted_id=doc_id)

    def find_one(self, filter_doc):
        for doc in self.docs.values():
            if self._matches(doc, filter_doc):
                return dict(doc)
        return None

    def update_one(self, filter_doc, update_doc, upsert=False, **kwargs):
        matched = False
        for doc in self.docs.values():
            if self._matches(doc, filter_doc):
                matched = True
                self._apply_update(doc, update_doc)
                break
        if not matched and upsert:
            new_doc = dict(filter_doc)
            self._apply_update(new_doc, update_doc)
            return self.insert_one(new_doc) and MagicMock(
                modified_count=0, upserted_id=new_doc.get("_id")
            )
        return MagicMock(modified_count=1 if matched else 0)

    def update_many(self, filter_doc, update_doc):
        count = 0
        for doc in self.docs.values():
            if self._matches(doc, filter_doc):
                self._apply_update(doc, update_doc)
                count += 1
        return MagicMock(modified_count=count)

    @staticmethod
    def _apply_update(doc, update_doc):
        if "$set" in update_doc:
            doc.update(update_doc["$set"])
        if "$inc" in update_doc:
            for k, v in update_doc["$inc"].items():
                doc[k] = doc.get(k, 0) + v

    def delete_many(self, filter_doc):
        to_delete = [
            _id for _id, doc in self.docs.items() if self._matches(doc, filter_doc)
        ]
        for _id in to_delete:
            del self.docs[_id]
        return MagicMock(deleted_count=len(to_delete))

    def count_documents(self, filter_doc):
        return sum(1 for doc in self.docs.values() if self._matches(doc, filter_doc))

    def find(self, filter_doc, sort=None, limit=None, **kwargs):
        matched = [
            dict(doc)
            for doc in self.docs.values()
            if self._matches(doc, filter_doc)
        ]
        if sort:
            for key, direction in reversed(sort):
                matched.sort(key=lambda d: d.get(key, 0), reverse=(direction == -1))
        if limit is not None:
            matched = matched[:limit]
        return _FakeCursor(matched)

    def aggregate(self, pipeline):
        match_stage = pipeline[0] if pipeline else {}
        match_filter = match_stage.get("$match", {})
        group_stage = pipeline[1] if len(pipeline) > 1 else {}
        group_id = group_stage.get("$group", {}).get("_id", "")

        docs = [
            doc
            for doc in self.docs.values()
            if self._matches(doc, match_filter)
        ]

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
                elif doc_val != v:
                    return False
            elif doc_val != v:
                return False
        return True


class _FakeCursor:
    """pymongo Cursor'un minimal sahte sürümü (sort/limit zincirleme)."""

    def __init__(self, docs):
        self._docs = list(docs)

    def __iter__(self):
        return iter(self._docs)

    def __len__(self):
        return len(self._docs)

    def sort(self, key_or_pairs, direction=None):
        if direction is not None:
            pairs = [(key_or_pairs, direction)]
        else:
            pairs = list(key_or_pairs)
        for key, dir_ in reversed(pairs):
            self._docs.sort(
                key=lambda d: (d.get(key) is None, d.get(key)),
                reverse=(dir_ == -1),
            )
        return self

    def limit(self, n):
        self._docs = self._docs[:n]
        return self


def _make_app():
    """Yeni bir Flask app'i kaydeder (blueprint tek seferde eklenir)."""
    flask_app = Flask(__name__)
    flask_app.register_blueprint(iot_bp)
    return flask_app


def _patch_auth(monkeypatch, device_id="dev-1", farm_id="farm-1"):
    """`device_auth_required` için sahte cihaz doğrulaması kurar."""
    from app.core import security

    device = {
        "_id": "oid-1",
        "device_id": device_id,
        "farm_id": farm_id,
        "user_id": "user-1",
    }
    monkeypatch.setattr(security, "verify_device_token", lambda: device)
    return device


def _patch_db(monkeypatch, comms_api, db_mock):
    """comms_api.db + queue_repository.db mock'larını kurar."""
    monkeypatch.setattr(comms_api, "db", db_mock)
    monkeypatch.setattr("app.storage.queue_repository.db", db_mock)


def _make_db(local_buffer_docs=None, communication_config_docs=None):
    """Sahte `db` nesnesi döner; comms_api.db bu olacak."""
    db_mock = MagicMock()
    db_mock.local_buffer = _FakeCollection(local_buffer_docs)
    db_mock.communication_config = _FakeCollection(communication_config_docs)
    return db_mock


_HEADERS = {"device-token": "fake-token"}


# ===== queue-stats =====


def test_queue_stats_returns_stats(monkeypatch):
    from app.iot import comms_api

    app = _make_app()
    local_buffer_docs = [
        {
            "device_id": "dev-1",
            "data_type": "measurement",
            "data": {},
            "message_id": "m1",
            "created_at": datetime.utcnow(),
            "state": "pending",
            "priority": 0,
        },
        {
            "device_id": "dev-1",
            "data_type": "measurement",
            "data": {},
            "message_id": "m2",
            "created_at": datetime.utcnow(),
            "state": "acknowledged",
            "priority": 0,
        },
    ]
    db_mock = _make_db(local_buffer_docs=local_buffer_docs)
    _patch_db(monkeypatch, comms_api, db_mock)
    _patch_auth(monkeypatch)

    with app.test_client() as client:
        resp = client.get(
            "/api/iot/devices/dev-1/queue-stats", headers=_HEADERS
        )

    assert resp.status_code == 200
    data = resp.get_json()
    assert data["device_id"] == "dev-1"
    assert data["total"] == 2
    assert data["pending"] == 1
    assert data["acknowledged"] == 1


# ===== communication-config =====


def test_get_communication_config_returns_default(monkeypatch):
    from app.iot import comms_api

    app = _make_app()
    db_mock = _make_db()  # communication_config boş → default dönmeli
    _patch_db(monkeypatch, comms_api, db_mock)
    _patch_auth(monkeypatch)

    with app.test_client() as client:
        resp = client.get(
            "/api/iot/devices/dev-1/communication-config", headers=_HEADERS
        )

    assert resp.status_code == 200
    data = resp.get_json()
    assert data["device_id"] == "dev-1"
    assert "priority_order" in data
    assert data["priority_order"][0] == "wifi"


def test_put_communication_config_updates(monkeypatch):
    from app.iot import comms_api

    app = _make_app()
    db_mock = _make_db()
    _patch_db(monkeypatch, comms_api, db_mock)
    _patch_auth(monkeypatch)

    with app.test_client() as client:
        resp = client.put(
            "/api/iot/devices/dev-1/communication-config",
            json={"priority_order": ["gsm", "wifi", "lora"]},
            headers=_HEADERS,
        )

    assert resp.status_code == 200
    data = resp.get_json()
    assert data["status"] == "ok"

    # Veritabanında kaydedildi mi kontrol et
    saved = db_mock.communication_config.find_one({"device_id": "dev-1"})
    assert saved is not None
    assert saved["priority_order"] == ["gsm", "wifi", "lora"]


def test_put_communication_config_invalid_priority(monkeypatch):
    from app.iot import comms_api

    app = _make_app()
    db_mock = _make_db()
    _patch_db(monkeypatch, comms_api, db_mock)
    _patch_auth(monkeypatch)

    with app.test_client() as client:
        resp = client.put(
            "/api/iot/devices/dev-1/communication-config",
            json={"priority_order": ["invalid_method"]},
            headers=_HEADERS,
        )

    assert resp.status_code == 400


# ===== buffer =====


def test_buffer_returns_pending_messages(monkeypatch):
    from app.iot import comms_api

    app = _make_app()
    local_buffer_docs = [
        {
            "device_id": "dev-1",
            "data_type": "measurement",
            "data": {"temperature": 21.5},
            "message_id": "m1",
            "created_at": datetime.utcnow(),
            "state": "pending",
            "priority": 0,
        },
    ]
    db_mock = _make_db(local_buffer_docs=local_buffer_docs)
    _patch_db(monkeypatch, comms_api, db_mock)
    _patch_auth(monkeypatch)

    with app.test_client() as client:
        resp = client.get("/api/iot/devices/dev-1/buffer", headers=_HEADERS)

    assert resp.status_code == 200
    data = resp.get_json()
    assert data["device_id"] == "dev-1"
    assert data["count"] == 1
    assert len(data["messages"]) == 1
    assert data["messages"][0]["message_id"] == "m1"


def test_buffer_respects_limit(monkeypatch):
    from app.iot import comms_api

    app = _make_app()
    local_buffer_docs = [
        {
            "device_id": "dev-1",
            "data_type": "measurement",
            "data": {},
            "message_id": f"m{i}",
            "created_at": datetime.utcnow(),
            "state": "pending",
            "priority": 0,
        }
        for i in range(5)
    ]
    db_mock = _make_db(local_buffer_docs=local_buffer_docs)
    _patch_db(monkeypatch, comms_api, db_mock)
    _patch_auth(monkeypatch)

    with app.test_client() as client:
        resp = client.get(
            "/api/iot/devices/dev-1/buffer?limit=2", headers=_HEADERS
        )

    assert resp.status_code == 200
    data = resp.get_json()
    assert data["count"] == 2
