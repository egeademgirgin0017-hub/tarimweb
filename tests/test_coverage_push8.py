"""Kapsam bosluklari: IoT haberlesme yoneticisi ve monitoring servisi."""

import sys
from unittest.mock import MagicMock
from unittest.mock import patch

import pytest
from flask import Flask
from pymongo.errors import PyMongoError

from app.iot.comms_manager import CommunicationManager
from app.iot.comms_manager import SyncManager
from app.iot.models import CommunicationMethod
from app.iot.models import ConnectionState
from app.services.monitoring import HealthChecker
from app.services.monitoring import MetricsService
from app.services.monitoring import monitor_performance

# ------------------------------------------------------------ comms manager


def _raising_collection():
    m = MagicMock()
    for name in (
        "insert_one",
        "update_one",
        "delete_one",
        "update_many",
        "delete_many",
        "find",
        "find_one",
        "count_documents",
    ):
        getattr(m, name).side_effect = PyMongoError("boom")
    return m


@patch("app.iot.comms_manager.db")
def test_comms_priority_and_connected_selection(mock_db):
    mock_db.communication_config.find_one.return_value = {"priority_order": ["wifi"]}
    assert CommunicationManager.get_communication_priority("d1") == ["wifi"]

    mock_db.communication_config.find_one.side_effect = PyMongoError("boom")
    assert CommunicationManager.get_communication_priority("d1") == (
        CommunicationManager.DEFAULT_PRIORITY
    )

    assert CommunicationManager.is_usable_state(ConnectionState.CONNECTED) is True
    assert CommunicationManager.is_usable_state(ConnectionState.DISCONNECTED) is False

    priority = [
        CommunicationMethod.LOCAL_STORAGE,
        CommunicationMethod.WIFI,
        CommunicationMethod.GSM,
    ]
    with patch.object(
        CommunicationManager, "get_communication_priority", return_value=priority
    ):
        chosen = CommunicationManager.select_connected_method(
            "d1",
            {
                CommunicationMethod.WIFI: ConnectionState.DISCONNECTED,
                CommunicationMethod.GSM: ConnectionState.CONNECTED,
            },
        )
        assert chosen == CommunicationMethod.GSM

        none_usable = CommunicationManager.select_connected_method(
            "d1", {CommunicationMethod.WIFI: ConnectionState.DISCONNECTED}
        )
        assert none_usable == CommunicationMethod.LOCAL_STORAGE

        fallback = CommunicationManager.select_connected_method(
            "d1", {CommunicationMethod.LORA: ConnectionState.DEGRADED}
        )
        assert fallback == CommunicationMethod.LORA


@patch("app.iot.comms_manager.db")
def test_comms_error_paths(mock_db):
    mock_db.local_buffer = _raising_collection()

    with pytest.raises(PyMongoError):
        CommunicationManager.buffer_offline_data("d1", "f1", "measurement", {"v": 1})

    assert CommunicationManager.get_pending_buffer_data("d1") == []
    assert CommunicationManager.mark_buffer_synced("b1", "d1") is False
    assert CommunicationManager.get_buffer_stats("d1")["total_pending"] == 0
    assert CommunicationManager.cleanup_old_buffer_entries("d1") == 0

    mock_db.sensor_data.find_one.side_effect = PyMongoError("boom")
    assert SyncManager.check_duplicate("d1", "p1") is False
    assert SyncManager.check_duplicate("d1", "p1", data_type="bilinmeyen") is False

    mock_db.sync_history.insert_one.side_effect = PyMongoError("boom")
    assert SyncManager.record_sync_attempt("d1", "f1", "s1", 1, 0, "success") is False

    mock_db.sync_history.find_one.side_effect = PyMongoError("boom")
    status = SyncManager.get_sync_status("d1")
    assert status["pending_data_count"] == 0


@patch("app.iot.comms_manager.db")
def test_comms_buffer_stats_and_cleanup(mock_db):
    from datetime import datetime

    mock_db.local_buffer.find.return_value = [
        {"priority": 1, "created_at": datetime(2026, 1, 1)},
        {"priority": 0, "created_at": datetime(2026, 1, 2)},
    ]
    stats = CommunicationManager.get_buffer_stats("d1")
    assert stats["total_pending"] == 2
    assert stats["critical_events"] == 1
    assert stats["normal_measurements"] == 1

    mock_db.local_buffer.delete_many.return_value = MagicMock(deleted_count=3)
    assert CommunicationManager.cleanup_old_buffer_entries("d1", retention_days=1) == 3

    mock_db.sensor_data.find_one.return_value = {"packet_id": "p1"}
    assert SyncManager.check_duplicate("d1", "p1") is True
    mock_db.critical_events.find_one.return_value = None
    assert SyncManager.check_duplicate("d1", "e1", data_type="event") is False


@patch("app.iot.comms_manager.db")
def test_comms_run_sync_batch_breaks(mock_db):
    import json

    big = {"data": {"v": "x" * 200}, "_id": "b1", "message_id": "m1"}
    mock_db.local_buffer.count_documents.return_value = 2
    mock_db.local_buffer.find.return_value.sort.return_value.limit.return_value = [
        big,
        big,
    ]
    summary = SyncManager.run_sync_batch(
        "d1", "f1", lambda payload: {"results": []}, max_records=5, max_bytes=50
    )
    assert summary["sent"] == 1

    mock_db.local_buffer.find.return_value.sort.return_value.limit.return_value = [
        {"data": {"v": 1}, "_id": "b1", "message_id": "m1"}
    ]
    summary = SyncManager.run_sync_batch(
        "d1", "f1", lambda payload: {"results": []}, max_records=1, max_bytes=10_000
    )
    assert summary["sent"] == 1


# --------------------------------------------------------------- monitoring


def test_metrics_service_enabled_paths():
    app = Flask(__name__)
    service = MetricsService(app)
    client = app.test_client()

    metrics_resp = client.get("/metrics")
    assert metrics_resp.status_code == 200
    assert b"http_requests_total" in metrics_resp.data

    service.increment("bilinmeyen_metrik")
    service.gauge("bilinmeyen_metrik", 1.0)
    assert service.get_metrics()["enabled"] is True

    with service.track_db_query("devices", "find"):
        pass


def test_metrics_service_disabled_and_system_metrics():
    service = MetricsService()
    assert service.get_metrics() == {"enabled": False}
    service.increment("x")
    service.gauge("x", 1.0)
    with service.track_db_query("a", "b"):
        pass

    with patch.dict(sys.modules, {"psutil": None}):
        assert "error" in service.get_system_metrics()
        assert "error" in HealthChecker.get_system_stats()


def test_health_checker_websocket_stats_error():
    with patch.dict(sys.modules, {"app.services.websocket": None}):
        assert HealthChecker.get_websocket_stats() == {"status": "unknown"}


def test_monitor_performance_decorator():
    @monitor_performance("test_metric", {"a": 1})
    def sample():
        return 42

    assert sample() == 42

    @monitor_performance()
    def broken():
        raise ValueError("x")

    with pytest.raises(ValueError):
        broken()

    with patch("app.services.monitoring.metrics.increment", side_effect=KeyError("y")):
        assert sample() == 42
