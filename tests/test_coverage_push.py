"""Kapsam bosluklarini kapatan hedefli testler (adaptorler, servisler, docs)."""

import json
from unittest.mock import MagicMock
from unittest.mock import patch

import pytest

from app.api import alert_routes
from app.api import docs
from app.communication import satellite_adapter
from app.communication import wifi_adapter
from app.communication.connection_interface import SendResult
from app.compare.services import CompareService
from app.export.services import ExportService
from app.iot.models import ConnectionState
from app.search.services import SearchService

# ------------------------------------------------------------------ adapters


def test_wifi_adapter_lifecycle():
    adapter = wifi_adapter.WiFiAdapter(ssid="toprak", password="x")
    assert adapter.get_connection_state() == ConnectionState.DISCONNECTED
    assert adapter.is_available() is False
    assert adapter.send(b"abc", timeout=1.0) == SendResult.NO_DESTINATION

    adapter._available = True
    assert adapter.send(b"abc", timeout=1.0) == SendResult.SUCCESS
    assert adapter.request_ack("m-1", timeout=1.0) is False
    caps = adapter.get_capabilities()
    assert caps["method"] == "wifi"
    assert caps["uses_tls"] is True


def test_satellite_adapter_lifecycle():
    adapter = satellite_adapter.SatelliteAdapter(satellite_name="uydusat")
    assert adapter.get_connection_state() == ConnectionState.DISCONNECTED
    assert adapter.send(b"abc", timeout=1.0) == SendResult.NO_DESTINATION

    adapter._available = True
    assert adapter.send(b"abc", timeout=1.0) == SendResult.SUCCESS
    assert adapter.request_ack("m-1", timeout=1.0) is False
    assert adapter.get_capabilities()["max_payload"] == adapter.MAX_SHORT_MESSAGE


# -------------------------------------------------------------- search service


def test_search_service_suggest_and_index():
    service = SearchService()
    assert service.suggest("a") == []
    assert len(service.suggest("toprak")) == 2

    service.index_item("i1", "device", "Baslik", description="aciklama")
    assert service.index["i1"]["type"] == "device"
    assert service.index["i1"]["metadata"] == {}

    service.remove_from_index("i1")
    assert service.index == {}
    service.index_item("i2", "farm", "F")
    service.clear_index()
    assert service.index == {}


def test_search_service_search_returns_paging():
    result = SearchService().search("toprak", search_type="devices", limit=5, offset=2)
    assert result["query"] == "toprak"
    assert result["limit"] == 5
    assert result["offset"] == 2
    assert result["total"] == 0


# ------------------------------------------------------------- compare service


def test_compare_service_all_branches():
    service = CompareService()
    comparison = service.compare_devices(["d1", "d2"], ["soil"], "24h")
    assert len(comparison["results"]) == 2
    assert comparison["period"] == "24h"

    assert service.compare_fields(["f1"], [], "1h")["period"] == "1h"

    periods = service.compare_time_periods("d1", "1h", "24h")
    assert periods["period1"] == "1h"
    assert periods["comparison"] == {}


# -------------------------------------------------------------- export service


def test_export_service_crud():
    service = ExportService()
    created = service.create_export({"data_type": "devices", "format": "csv"})
    assert created["status"] == "pending"
    assert service.get_export(created["id"])["data_type"] == "devices"
    assert service.get_export("yok") is None

    processed = service.process_export(created["id"])
    assert processed["status"] == "completed"
    assert processed["record_count"] == 1000
    assert service.process_export("yok")["status"] == "failed"

    assert len(service.list_exports(data_type="devices")) == 1
    assert service.list_exports(status="completed")[0]["status"] == "completed"
    assert service.list_exports(data_type="farms") == []

    assert service.delete_export(created["id"]) is True
    assert service.delete_export("yok") is False


# --------------------------------------------------------------- audit logger

from datetime import datetime

from bson import ObjectId
from flask import Flask
from flask import g
from pymongo.errors import PyMongoError

from app import models
from app.services import audit

flask_app = Flask(__name__)


@patch("app.services.audit.db")
def test_audit_logger_log_writes_entry(mock_db):
    with flask_app.test_request_context("/x", method="POST"):
        audit.AuditLogger.log(
            "login", user_id=str(ObjectId()), resource_type="device", resource_id="d1"
        )
    entry = mock_db.audit_logs.insert_one.call_args[0][0]
    assert entry["action"] == "login"
    assert entry["resource_type"] == "device"
    assert entry["method"] == "POST"


@patch("app.services.audit.db")
def test_audit_logger_log_swallows_db_error(mock_db):
    mock_db.audit_logs.insert_one.side_effect = PyMongoError("boom")
    with flask_app.test_request_context("/x"):
        audit.AuditLogger.log("login")
    assert mock_db.audit_logs.insert_one.called


@patch("app.services.audit.db")
def test_audit_logger_queries(mock_db):
    user_id = str(ObjectId())
    mock_db.audit_logs.find.return_value.sort.return_value.skip.return_value.limit.return_value = [
        {"_id": ObjectId(), "user_id": ObjectId()}
    ]
    logs = audit.AuditLogger.get_user_logs(
        user_id,
        action="login",
        start_date=datetime(2026, 1, 1),
        end_date=datetime(2026, 2, 1),
    )
    assert isinstance(logs[0]["_id"], str)
    query = mock_db.audit_logs.find.call_args[0][0]
    assert query["action"] == "login"
    assert "$gte" in query["timestamp"]

    mock_db.audit_logs.find.return_value.sort.return_value.limit.return_value = [
        {"_id": "x"}
    ]
    assert audit.AuditLogger.get_resource_logs("device", "d1") == [{"_id": "x"}]

    mock_db.audit_logs.aggregate.return_value = [
        {"_id": "login", "count": 2, "last_occurrence": None}
    ]
    summary = audit.AuditLogger.get_activity_summary(user_id, days=7)
    assert summary["period"] == "7 days"
    assert summary["total_actions"] == 2


@patch("app.services.audit.db")
def test_audit_log_decorator_logs_and_calls(mock_db):
    seen = []

    @audit.audit_log("device_update", resource_type="device")
    def update(device_id):
        seen.append(device_id)
        return "ok"

    with flask_app.test_request_context("/x"):
        g.current_user = {"_id": ObjectId()}
        assert update(device_id="d1") == "ok"
    assert seen == ["d1"]
    assert mock_db.audit_logs.insert_one.call_args[0][0]["action"] == "device_update"


# -------------------------------------------------------------------- models


@patch("app.models.db")
def test_models_get_index_stats(mock_db):
    mock_db.list_collection_names.return_value = ["devices", "broken"]
    good = MagicMock()
    good.index_information.return_value = {"_id_": {}, "idx": {}}
    bad = MagicMock()
    bad.index_information.side_effect = TypeError("bozuk")
    mock_db.__getitem__.side_effect = {"devices": good, "broken": bad}.__getitem__
    stats = models.get_index_stats()
    assert stats["devices"]["index_count"] == 2
    assert "error" in stats["broken"]


@patch("app.models.indexes.init_db_indexes")
def test_models_init_db_indexes_delegates(mock_init):
    mock_init.return_value = {"created": 1}
    assert models.init_db_indexes() == {"created": 1}


# ---------------------------------------------------------------------- docs


def test_docs_swagger_ui_and_openapi(client):
    ui = client.get("/api/docs", follow_redirects=True)
    assert ui.status_code == 200
    assert b"SwaggerUIBundle" in ui.data

    spec = client.get("/api/docs/openapi.json")
    assert spec.status_code == 200
    body = spec.get_json()
    assert body["openapi"] == "3.0.3"
    assert "/api/docs/openapi.json" in body["paths"]


# -------------------------------------------------------------- alert routes


@patch("app.api.alert_routes.db")
def test_alert_route_creates_alert(mock_db):
    mock_db.critical_events.insert_one.return_value = MagicMock(inserted_id="a1")
    payload = {
        "device_id": "dev-1",
        "event_type": "high_temperature",
        "severity": "critical",
        "message": "sicaklik yuksek",
    }
    with flask_app.test_request_context("/api/alerts", method="POST", json=payload):
        res, status_code = alert_routes.create_alert.__wrapped__()
    body = json.loads(res.get_data(as_text=True))
    assert status_code == 201
    assert body["alert_id"] == "a1"


@patch("app.api.alert_routes.db")
def test_alert_route_rejects_invalid_payload(mock_db):
    with flask_app.test_request_context(
        "/api/alerts", method="POST", json={"severity": "yanlis"}
    ):
        res, status_code = alert_routes.create_alert.__wrapped__()
    assert status_code == 400
    assert "error" in json.loads(res.get_data(as_text=True))
