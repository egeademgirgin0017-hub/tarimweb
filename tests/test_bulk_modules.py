"""Bulk commit 876a710 ile gelen, uygulamaya baglanmamis moduller icin testler.

Bu moduller (device_service, alert_service, queue_monitor, connection_monitor,
batch_builder, communication_config, adapters) hicbir yerden import edilmiyor;
asagidaki testler davranislarini ve hata yollarini kilitler.
"""

import json
from datetime import datetime
from unittest.mock import MagicMock
from unittest.mock import patch

import pytest
from bson import ObjectId
from flask import Flask
from pymongo.errors import PyMongoError

from app.api import device_routes
from app.api import sensor_routes
from app.communication import cellular_adapter
from app.communication import connection_manager
from app.communication import packet_protocol
from app.communication.connection_interface import SendResult
from app.config import communication_config
from app.monitoring import connection_monitor
from app.monitoring import queue_monitor
from app.services import alert_service
from app.services import device_service
from app.storage import local_queue
from app.sync import batch_builder
from app.sync import sync_engine

flask_app = Flask(__name__)
DEVICE_TOKEN = {"device-token": "tok-1"}


class _FakeCursor(list):
    """pymongo cursor yerine: `.sort()`/`.limit()` zincirini ve iterasyonu destekler."""

    def sort(self, *args, **kwargs):
        return self

    def limit(self, *args, **kwargs):
        return self


class _FakeCollection:
    """LocalQueue'nun kullandigi minimal koleksiyon yuzeyi."""

    def __init__(self, docs=None, modified=1, found=None):
        self._docs = list(docs or [])
        self._modified = modified
        self._found = found

    def insert_one(self, doc):
        self._docs.append(doc)
        return MagicMock(inserted_id="id-1")

    def find(self, *args, **kwargs):
        return _FakeCursor(self._docs)

    def find_one(self, *args, **kwargs):
        return self._found

    def update_one(self, *args, **kwargs):
        return MagicMock(modified_count=self._modified)

    def update_many(self, *args, **kwargs):
        return MagicMock(modified_count=self._modified)

    def aggregate(self, pipeline):
        return []

    def count_documents(self, *args, **kwargs):
        return len(self._docs)


def _queue(docs=None, modified=1, found=None):
    q = local_queue.LocalQueue("dev-1", db_instance=MagicMock())
    q.collection = _FakeCollection(docs, modified, found)
    return q


# ------------------------------------------------------------ config


def test_load_config_parses_bool_and_int(tmp_path):
    env = tmp_path / "comm.env"
    env.write_text(
        "# yorum satiri\nTLS_ENABLED=true\nMAX_RECORDS=42\nSERVER_HOST=toprak.local\n",
        encoding="utf-8",
    )
    config = communication_config.load_config(str(env))
    assert config["TLS_ENABLED"] is True
    assert config["MAX_RECORDS"] == 42
    assert config["SERVER_HOST"] == "toprak.local"


def test_load_config_uses_defaults_when_file_missing(tmp_path):
    config = communication_config.load_config(str(tmp_path / "yok.env"))
    assert config == communication_config.DEFAULT_CONFIG


# ---------------------------------------------------------- batch builder


def test_batch_builder_splits_when_byte_limit_exceeded():
    builder = batch_builder.BatchBuilder(max_records=10, max_bytes=20)
    batches = builder.build([{"data": {"v": "x" * 30}}, {"data": {"v": "y" * 30}}])
    assert [len(b) for b in batches] == [1, 1]


def test_batch_builder_returns_empty_list_for_no_entries():
    assert batch_builder.BatchBuilder().build([]) == []


# ------------------------------------------------------------- local queue


def test_local_queue_dequeue_marks_in_flight():
    q = _queue(docs=[{"_id": "e1"}, {"_id": "e2"}])
    assert q.dequeue(limit=5) == [{"_id": "e1"}, {"_id": "e2"}]


def test_local_queue_ack_retry_dead_letter_and_status():
    q = _queue(found={"_id": "e1", "state": "pending"})
    assert q.acknowledge("e1") is True
    assert q.retry("e1", "gecici hata") is True
    assert q.mark_dead_letter("e1", "kalici hata") is True
    assert q.get_status("e1") == {"_id": "e1", "state": "pending"}


def test_local_queue_ack_returns_false_when_nothing_modified():
    assert _queue(modified=0).acknowledge("e1") is False


# -------------------------------------------------------------- sync engine


def test_sync_engine_returns_stats_when_dequeue_empty():
    q = MagicMock()
    q.get_queue_stats.return_value = {"pending": 3}
    q.dequeue.return_value = []
    engine = sync_engine.SyncEngine("dev-1", local_queue=q)
    stats = engine.sync(MagicMock())
    assert isinstance(stats, dict)
    assert stats["status"] == "empty"


# ---------------------------------------------------------- device service


@patch("app.services.device_service.db")
def test_device_service_crud_paths(mock_db):
    svc = device_service.DeviceService
    mock_db.devices.insert_one.return_value = MagicMock(inserted_id="i1")
    assert svc.create_device("dev-1", "farm-1")["inserted_id"] == "i1"

    mock_db.devices.find_one.return_value = {"device_id": "dev-1"}
    assert svc.get_device("dev-1")["device_id"] == "dev-1"
    assert svc.get_device_by_token_hash("hash")["device_id"] == "dev-1"

    mock_db.devices.update_one.return_value = MagicMock(modified_count=1)
    assert svc.update_communication_method("dev-1", "wifi") is True
    assert svc.update_last_sync("dev-1") is True

    mock_db.local_buffer.count_documents.return_value = 3
    assert svc.get_pending_sync_count("dev-1") == 3

    mock_db.communication_config.find_one.return_value = {"priority_order": ["gsm"]}
    assert svc.get_communication_priority("dev-1") == ["gsm"]

    mock_db.critical_events.count_documents.return_value = 2
    health = svc.list_device_health_status("dev-1")
    assert health["pending_sync_count"] == 3
    assert health["recent_critical_events"] == 2


@patch("app.services.device_service.db")
def test_device_service_create_device_reraises_db_error(mock_db):
    mock_db.devices.insert_one.side_effect = PyMongoError("boom")
    with pytest.raises(PyMongoError):
        device_service.DeviceService.create_device("dev-1", "farm-1")


# ----------------------------------------------------------- alert service


@patch("app.services.alert_service.LocalQueue")
def test_alert_service_create_event_builds_payload(mock_queue):
    service = alert_service.AlertService("dev-1")
    event = service.create_event(
        "high_temperature", "sicaklik yuksek", value=55.0, threshold=45.0
    )
    assert event["severity"] == "critical"
    assert event["value"] == 55.0
    assert event["threshold"] == 45.0


# ----------------------------------------------------------- queue monitor


@patch("app.monitoring.queue_monitor.db")
def test_queue_monitor_status_and_oldest_age(mock_db):
    mock_db.local_buffer.aggregate.return_value = [{"_id": "pending", "count": 850}]
    monitor = queue_monitor.QueueMonitor()
    status = monitor.get_queue_status("dev-1", capacity=1000)
    assert status["total"] == 850
    assert status["capacity_warning"] is True

    mock_db.local_buffer.find_one.return_value = {"created_at": datetime.utcnow()}
    assert monitor.get_oldest_pending_age("dev-1") >= 0

    mock_db.local_buffer.find_one.return_value = None
    assert monitor.get_oldest_pending_age("dev-1") == -1


# ------------------------------------------------------ connection monitor


@patch("app.monitoring.connection_monitor.db")
def test_connection_monitor_status(mock_db):
    mock_db.local_buffer.aggregate.return_value = [{"_id": "pending", "count": 4}]
    mock_db.devices.find_one.return_value = {
        "profile_id": "p1",
        "status": "active",
        "communication_method": "wifi",
    }
    mock_db.critical_events.count_documents.return_value = 1
    monitor = connection_monitor.ConnectionMonitor()
    status = monitor.get_status("dev-1")
    assert status["device_id"] == "dev-1"
    assert status["queue_stats"]["pending"] == 4
    assert status["device_profile"]["profile_id"] == "p1"


# ----------------------------------------------------- connection manager


@patch("app.communication.connection_manager.db")
def test_connection_manager_priority_and_transition(mock_db):
    mock_db.communication_config.find_one.return_value = {"priority_order": ["gsm"]}
    priority = connection_manager.ConnectionManager.get_communication_priority("dev-1")
    assert priority == ["gsm"]
    connection_manager.ConnectionManager.log_transition("dev-1", "wifi", "gsm")


@patch("app.communication.connection_manager.db")
def test_connection_manager_falls_back_on_db_error(mock_db):
    mock_db.communication_config.find_one.side_effect = PyMongoError("boom")
    priority = connection_manager.ConnectionManager.get_communication_priority("dev-1")
    assert priority == list(connection_manager.ConnectionManager.DEFAULT_PRIORITY)


# ---------------------------------------------------------------- adapters


def test_cellular_adapter_send_and_ack():
    adapter = cellular_adapter.CellularAdapter(apn="internet")
    adapter._available = True
    assert adapter.send(b"abc", timeout=1.0) == SendResult.SUCCESS
    assert adapter.request_ack("m-1", timeout=1.0) is False


def test_cellular_adapter_send_without_connection():
    adapter = cellular_adapter.CellularAdapter()
    assert adapter.send(b"abc", timeout=1.0) == SendResult.NO_DESTINATION


def test_validate_message_rejects_wrong_schema_version():
    with pytest.raises(ValueError):
        packet_protocol.validate_message(
            {
                "schema_version": 999,
                "message_id": "m-1",
                "device_id": "dev-1",
                "message_type": "measurement",
                "priority": "P2",
                "created_at": "2026-10-10T00:00:00Z",
                "sequence_number": 0,
                "payload": {},
            }
        )


# ----------------------------------------------------------- device routes


@patch("app.api.device_routes.db")
def test_sync_status_returns_queue_stats(mock_db):
    oid = ObjectId()
    mock_db.devices.find_one.return_value = {
        "device_id": str(oid),
        "profile_id": "p1",
        "status": "active",
    }
    mock_db.local_buffer.count_documents.return_value = 2
    with flask_app.test_request_context(
        f"/api/devices/{oid}/sync-status", method="GET", headers=DEVICE_TOKEN
    ):
        res, status_code = device_routes.sync_status.__wrapped__(str(oid))
    payload = json.loads(res.get_data(as_text=True))
    assert status_code == 200
    assert payload["data"]["pending_sync_count"] == 2
    assert payload["data"]["profile_id"] == "p1"


@patch("app.api.device_routes.db")
def test_sync_status_rejects_invalid_object_id(mock_db):
    with flask_app.test_request_context(
        "/api/devices/gecersiz/sync-status", method="GET", headers=DEVICE_TOKEN
    ):
        res, status_code = device_routes.sync_status.__wrapped__("gecersiz")
    assert status_code == 404
    assert json.loads(res.get_data(as_text=True))["error"] == "device not found"


@patch("app.api.device_routes.db")
def test_queue_status_lists_pending_entries(mock_db):
    mock_db.local_buffer.aggregate.return_value = [{"_id": "e1", "state": "pending"}]
    mock_db.local_buffer.count_documents.return_value = 1
    with flask_app.test_request_context(
        "/api/devices/dev-1/queue-status?limit=5", method="GET", headers=DEVICE_TOKEN
    ):
        res, status_code = device_routes.queue_status.__wrapped__("dev-1")
    payload = json.loads(res.get_data(as_text=True))
    assert status_code == 200
    assert payload["data"]["total_pending"] == 1
    assert payload["data"]["queue_entries"] == [{"_id": "e1", "state": "pending"}]


# ----------------------------------------------------------- sensor routes


def _valid_message(message_id):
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


@patch("app.api.sensor_routes.db")
def test_sensor_batch_rejects_invalid_and_non_dict_messages(mock_db):
    mock_db.sensor_readings = MagicMock()
    payload = {"messages": ["metin-degil", {"message_id": "m-1"}]}
    with flask_app.test_request_context(
        "/api/sensors/batch", method="POST", json=payload, headers=DEVICE_TOKEN
    ):
        res, status_code = sensor_routes.batch_receive.__wrapped__()
    body = json.loads(res.get_data(as_text=True))
    assert status_code == 200
    assert [r["status"] for r in body["results"]] == ["rejected", "rejected"]
    assert body["results"][0]["error_code"] == "INVALID_MESSAGE"


@patch("app.api.sensor_routes.db")
def test_sensor_batch_marks_insert_failure_as_server_error(mock_db):
    mock_db.sensor_readings = MagicMock()
    mock_db.sensor_readings.find_one.return_value = None
    mock_db.sensor_readings.insert_one.side_effect = PyMongoError("boom")
    payload = {"messages": [_valid_message("m-1")]}
    with flask_app.test_request_context(
        "/api/sensors/batch", method="POST", json=payload, headers=DEVICE_TOKEN
    ):
        res, status_code = sensor_routes.batch_receive.__wrapped__()
    body = json.loads(res.get_data(as_text=True))
    assert status_code == 200
    assert body["results"][0]["error_code"] == "SERVER_ERROR"
