"""Çekirdek dashboard/smoke endpoint'leri.

Kökteki ad-hoc `test_verify.py` / `final_verify.py` yerine pytest ile
tek kaynaklı doğrulama: endpoint kayıtlı ve anlamlı HTTP yanıtı verir.
"""

import pytest

from app import create_app
from tests.conftest import auth_headers
from tests.conftest import register_and_login


@pytest.fixture
def app():
    application = create_app()
    application.config["TESTING"] = True
    yield application


@pytest.fixture
def client(app):
    return app.test_client()


# (path, allowed_status_codes) — 200 tercih; bazı uçlar auth isterse 401 de kabul.
CORE_ENDPOINTS = [
    ("/api/system/info", {200}),
    ("/health", {200}),
    ("/metrics", {200, 404}),  # prometheus opsiyonel olabilir
    ("/api/devices/battery", {200}),
    ("/api/alerts/summary", {200}),
    ("/api/sensors/history", {200}),
]

PROTECTED_PREFIXES = ("/api/devices/battery", "/api/sensors/history")


@pytest.mark.parametrize("path,allowed", CORE_ENDPOINTS)
def test_core_endpoint_reachable(client, path, allowed):
    headers = {}
    if path.startswith(PROTECTED_PREFIXES):
        headers = auth_headers(register_and_login(client))
    response = client.get(path, headers=headers)
    assert response.status_code in allowed, (
        f"{path} -> {response.status_code}, body={response.get_data(as_text=True)[:200]}"
    )


def test_system_info_payload(client):
    body = client.get("/api/system/info").get_json()
    assert body["success"] is True
    assert "version" in body["data"]
    assert body["data"]["name"]


def test_devices_battery_payload_shape(client):
    headers = auth_headers(register_and_login(client))
    body = client.get("/api/devices/battery", headers=headers).get_json()
    assert body["success"] is True
    data = body["data"]
    assert "devices" in data
    assert "low_battery_count" in data
    assert "average_battery" in data


def test_alerts_summary_payload_shape(client):
    headers = auth_headers(register_and_login(client))
    body = client.get("/api/alerts/summary", headers=headers).get_json()
    assert body["success"] is True
    data = body["data"]
    assert "total_alerts_24h" in data
    assert "alert_types" in data


def test_sensors_history_payload_shape(client):
    headers = auth_headers(register_and_login(client))
    body = client.get("/api/sensors/history?hours=2", headers=headers).get_json()
    assert body["success"] is True
    assert isinstance(body["data"], list)
    assert body["meta"]["requested_hours"] == 2
