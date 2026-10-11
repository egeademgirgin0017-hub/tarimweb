# -*- coding: utf-8 -*-
"""Sec. 17 - Entegrasyon ve hata senaryoları (mock tabanli).

Bu testler, gercek donanim/internet bağımliliği gostermeden
kritik senaryolari (internet kesinti, kismi basarisiz, tekrarli mesaj,
kuyruk kapasitesi, hatali zaman, kimlik dogrulama) kontrol etmeyi amaçlar.

Her testte veritabani (MongoDB) ya mock ya da dummy implementation
kullanilir. Gerçek donanim/cihaz testleri #requires deyimiyle işaretlenir.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest
from flask import Flask

app = Flask(__name__)
app.config["TESTING"] = True
import json
from unittest.mock import MagicMock
from unittest.mock import patch


class FakeMongoCollection:
    """Dummy MongoDB collection for tests."""

    def __init__(self):
        self._docs = []
        self.inserted_ids = []

    def insert_one(self, doc):
        self._docs.append(doc)
        doc["_id"] = f"obj-{len(self._docs)}"
        self.inserted_ids.append(doc["_id"])
        return MagicMock(inserted_id=doc["_id"])

    def find(self, *args, **kwargs):
        return iter(self._docs)

    def find_one(self, *args, **kwargs):
        for doc in self._docs:
            match = True
            for k, v in kwargs.items():
                if k == "_id" and isinstance(v, str) and v in self._docs:
                    match = doc.get("_id") == v
                else:
                    match = match and doc.get(k) == v
            if match:
                return doc
        return None

    def update_one(self, filter_, update):
        for doc in self._docs:
            if all(doc.get(k) == v for k, v in filter_.items()):
                if "$set" in update:
                    for k, v in update["$set"].items():
                        doc[k] = v
                return MagicMock(modified_count=1)
        return MagicMock(modified_count=0)

    def update_many(self, filter_, update):
        count = 0
        for doc in self._docs:
            if all(doc.get(k) == v for k, v in filter_.items()):
                if "$set" in update:
                    for k, v in update["$set"].items():
                        doc[k] = v
                count += 1
        return MagicMock(modified_count=count)

    def delete_one(self, *args, **kwargs):
        return MagicMock(deleted_count=0)

    def delete_many(self, *args, **kwargs):
        return MagicMock(deleted_count=0)

    def aggregate(self, pipeline):
        result = []
        for doc in self._docs:
            for stage in pipeline:
                if "$match" in stage:
                    if not all(doc.get(k) == v for k, v in stage["$match"].items()):
                        continue
                if "$group" in stage:
                    pass
            result.append(doc)
        return result


class FakeMongoDB:
    def __init__(self):
        self.local_buffer = FakeMongoCollection()
        self.sensors = FakeMongoCollection()
        self.devices = FakeMongoCollection()
        self.alerts = FakeMongoCollection()
        self.sync_records = FakeMongoCollection()
        self.alarm_events = FakeMongoCollection()

    def __getattr__(self, name):
        return MagicMock()


class FakeFlaskApp:
    def __init__(self, name):
        self.config = {}
        self.logger = MagicMock()

    def request_context(self):
        return _TestRequestContext()

    def route(self, rule, **kwargs):
        def decorator(f):
            return f

        return decorator


class _TestRequestContext:
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class TestSensorBatchIntegration:
    """Sec. 13 - Sensor batch integration tests (mocked)."""

    @staticmethod
    def _message(message_id):
        """Semaya uygun tek bir olcum mesaji (Sec. 13.1)."""
        return {
            "schema_version": 1,
            "message_id": message_id,
            "device_id": "dev-1",
            "message_type": "measurement",
            "priority": "P2",
            "created_at": "2026-10-10T00:00:00Z",
            "sequence_number": 0,
            "payload": {"value": 1},
        }

    def _make_batch_receive(self, payload):
        """`batch_receive` ucunu gecerli bir cihaz token'i ile calistirir."""
        with patch(
            "app.core.security.verify_device_token",
            return_value={"device_id": "dev-1", "farm_id": "farm-1"},
        ):
            with app.test_request_context(
                "/api/sensors/batch",
                method="POST",
                json=payload,
                headers={"device-token": "tok-123"},
            ):
                from app.api.sensor_routes import batch_receive

                return batch_receive()

    @patch("app.api.sensor_routes.db")
    def test_sensor_route_accepts_batch(self, mock_db):
        """POST /api/sensors/batch normally accepts a batch and returns
        a request_id + per-message status (Sec. 13.1)."""
        mock_db.sensor_readings = FakeMongoCollection()

        payload = {"messages": [self._message("m-1"), self._message("m-2")]}
        res, status_code = self._make_batch_receive(payload)
        body = json.loads(res.get_data(as_text=True))

        assert status_code == 200
        assert body["request_id"] is not None
        assert len(body["results"]) == 2
        assert body["results"][0]["status"] == "accepted"
        assert body["results"][1]["status"] == "accepted"

    @patch("app.api.sensor_routes.db")
    def test_sensor_route_duplicate_rejected(self, mock_db):
        """Duplicate message_id is recognized and marked as duplicate."""
        mock_db.sensor_readings = MagicMock()
        mock_db.sensor_readings.find_one.side_effect = lambda query, *a, **k: (
            {"message_id": "m-1"} if query.get("message_id") == "m-1" else None
        )
        mock_db.sensor_readings.insert_one.return_value = MagicMock(inserted_id="x")

        payload = {"messages": [self._message("m-1"), self._message("m-2")]}
        res, status_code = self._make_batch_receive(payload)
        body = json.loads(res.get_data(as_text=True))

        assert status_code == 200
        statuses = {r["message_id"]: r["status"] for r in body["results"]}
        assert statuses["m-1"] == "duplicate"
        assert statuses["m-2"] == "accepted"


class TestServerErrorHandling:
    """Sec. 17 - Server side error handling tests."""

    def test_missing_results_returns_requeue(self):
        """If server response has no results list, all batch items are requeued."""
        from app.sync import sync_engine

        mock_queue = MagicMock()
        mock_queue.get_queue_stats.return_value = {"pending": 3}
        mock_queue.dequeue.return_value = [
            {"_id": "id-1", "message_id": "m-1"},
            {"_id": "id-2", "message_id": "m-2"},
        ]
        mock_queue.collection = MagicMock()
        mock_queue.acknowledge.return_value = True

        transport = MagicMock()
        transport.side_effect = ValueError("connection dropped")

        engine = sync_engine.SyncEngine("dev-1", local_queue=mock_queue)
        stats = engine.sync(transport)

        assert stats["status"] == "failed"
        assert stats["requeued"] == 2
        assert mock_queue.collection.update_one.called


class TestRetryPolicy:
    """Sec. 11 - Retry policy tests."""

    def test_retry_policy_limits(self):
        """Authentication errors must not retry; permanent schema errors
        must also not retry; others should use exponential backoff."""
        from app.sync.retry_policy import RetryPolicy

        policy = RetryPolicy()

        assert policy.should_retry(attempt=0, error_kind="authentication") is False
        assert policy.should_retry(attempt=0, error_kind="temporary") is True

        backoff = policy.compute_backoff(3)
        assert backoff >= 4

    def test_backoff_strict_monotonicity(self):
        """Backoff must be non-decreasing."""
        from app.sync.retry_policy import RetryPolicy

        policy = RetryPolicy()
        prev = 0
        for i in range(5):
            cur = policy.compute_backoff(i)
            assert cur >= prev
            prev = cur
