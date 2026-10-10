"""Aşama 4 — Mükerrer önleme + kısmi başarı yanıtı (şartname §9, §13.1, §10.2).

`/api/iot/sync` endpoint'i artık her mesaj için tek tek kabul sonucu döner
(`results[]`): accepted | duplicate | rejected. `DuplicateKeyError`
(unique message_id indeksi) "duplicate" sayılır — yeniden gönderim ikinci
kayıt üretmez (Senaryo D). Kısmi başarı desteklenir (Senaryo E).

Testler sahte db (MagicMock) + sahte device auth ile çalışır; gerçek MongoDB
gerektirmez.
"""

from unittest.mock import MagicMock
from unittest.mock import patch

import pytest
from bson import ObjectId
from flask import Flask
from pymongo.errors import DuplicateKeyError
from pymongo.errors import PyMongoError

from app.iot.comms_api import iot_bp
from app.iot.models import SCHEMA_VERSION


@pytest.fixture
def app():
    app = Flask(__name__)
    app.config["TESTING"] = True
    app.register_blueprint(iot_bp)
    return app


@pytest.fixture
def client(app):
    return app.test_client()


def _measurement(message_id="msg-001", **overrides):
    m = {
        "message_id": message_id,
        "packet_id": message_id,
        "timestamp": "2026-10-10T12:00:00",
        "readings": [
            {
                "sensor_type": "temperature",
                "value": 25.0,
                "unit": "C",
                "timestamp": "2026-10-10T12:00:00",
            }
        ],
    }
    m.update(overrides)
    return m


def _event(message_id="evt-001", **overrides):
    e = {
        "message_id": message_id,
        "event_id": message_id,
        "event_type": "high_temperature",
        "severity": "critical",
        "timestamp": "2026-10-10T12:00:00",
        "message": "Sicaklik kritik",
    }
    e.update(overrides)
    return e


@patch("app.core.security.verify_device_token")
@patch("app.iot.comms_api.db")
def test_sync_returns_results_per_message(mock_db, mock_verify, client):
    """Yanıt her mesaj için results[] içerir (§13.1)."""
    mock_verify.return_value = {"device_id": "device_001", "farm_id": "farm_001"}
    mock_db.sensor_data.insert_one.return_value = MagicMock(inserted_id=ObjectId())

    response = client.post(
        "/api/iot/sync",
        json={"measurements": [_measurement()], "events": [_event()]},
        headers={"device-token": "valid"},
    )
    body = response.get_json()
    assert response.status_code == 200
    assert "results" in body
    statuses = {(r["message_id"], r["status"]) for r in body["results"]}
    assert ("msg-001", "accepted") in statuses
    assert ("evt-001", "accepted") in statuses


@patch("app.core.security.verify_device_token")
@patch("app.iot.comms_api.db")
def test_sync_reports_schema_version(mock_db, mock_verify, client):
    """Yanıt sunucunun desteklediği şema sürümünü bildirir (§7, §13.1)."""
    mock_verify.return_value = {"device_id": "device_001", "farm_id": "farm_001"}
    mock_db.sensor_data.insert_one.return_value = MagicMock(inserted_id=ObjectId())
    response = client.post(
        "/api/iot/sync",
        json={"measurements": [], "events": []},
        headers={"device-token": "v"},
    )
    body = response.get_json()
    assert body["schema_version"] == SCHEMA_VERSION


@patch("app.core.security.verify_device_token")
@patch("app.iot.comms_api.db")
def test_sync_duplicate_message_returns_duplicate(mock_db, mock_verify, client):
    """Senaryo D: aynı message_id ikinci kez gelince DuplicateKeyError yakalanır
    ve "duplicate" olarak bildirilir — ikinci ölçüm kaydı üretilmez (§9)."""
    mock_verify.return_value = {"device_id": "device_001", "farm_id": "farm_001"}
    # İlk insert başarılı, ikinci aynı message_id -> unique indeks ihlali.
    mock_db.sensor_data.insert_one.side_effect = [
        MagicMock(inserted_id=ObjectId()),
        DuplicateKeyError("E11000 duplicate key"),
    ]

    response = client.post(
        "/api/iot/sync",
        json={
            "measurements": [_measurement("dup-1"), _measurement("dup-1")],
            "events": [],
        },
        headers={"device-token": "v"},
    )
    body = response.get_json()
    assert response.status_code == 200
    dup = [r for r in body["results"] if r["status"] == "duplicate"]
    assert len(dup) == 1
    assert dup[0]["message_id"] == "dup-1"
    # İstemci için kabul sayılır (kuyruktan çıkar), ama yalnızca 1 kayıt yazıldı.
    assert body["processed_measurements"] == 2


@patch("app.core.security.verify_device_token")
@patch("app.iot.comms_api.db")
def test_sync_partial_success_rejects_only_failed(mock_db, mock_verify, client):
    """Senaryo E: 100 mesajdan 1'i hata alırsa sadece o "rejected"; kalanlar
    "accepted" (kısmi başarı)."""
    mock_verify.return_value = {"device_id": "device_001", "farm_id": "farm_001"}
    # 3 ölçüm: 1. ve 3. başarılı, 2. geçici hata.
    mock_db.sensor_data.insert_one.side_effect = [
        MagicMock(inserted_id=ObjectId()),
        PyMongoError("temporary failure"),
        MagicMock(inserted_id=ObjectId()),
    ]

    measurements = [
        _measurement("m-ok-1"),
        _measurement("m-fail"),
        _measurement("m-ok-2"),
    ]
    response = client.post(
        "/api/iot/sync",
        json={"measurements": measurements, "events": []},
        headers={"device-token": "v"},
    )
    body = response.get_json()
    assert response.status_code == 200
    by_id = {r["message_id"]: r["status"] for r in body["results"]}
    assert by_id["m-ok-1"] == "accepted"
    assert by_id["m-ok-2"] == "accepted"
    assert by_id["m-fail"] == "rejected"
    # Reddedilen failed_ids'e de eklenir (geri uyumlu alan).
    assert "m-fail" in body["failed_ids"]
    # Durum partial (bazı mesajlar reddedildi).
    assert body["processed_measurements"] == 2


@patch("app.core.security.verify_device_token")
@patch("app.iot.comms_api.db")
def test_sync_duplicate_event_returns_duplicate(mock_db, mock_verify, client):
    """Kritik olay tekrar gönderimi de "duplicate" sayılır (§9)."""
    mock_verify.return_value = {"device_id": "device_001", "farm_id": "farm_001"}
    mock_db.critical_events.insert_one.side_effect = [
        MagicMock(inserted_id=ObjectId()),
        DuplicateKeyError("E11000 dup"),
    ]
    response = client.post(
        "/api/iot/sync",
        json={"measurements": [], "events": [_event("e-dup"), _event("e-dup")]},
        headers={"device-token": "v"},
    )
    body = response.get_json()
    dup = [r for r in body["results"] if r["status"] == "duplicate"]
    assert len(dup) == 1
    assert dup[0]["message_id"] == "e-dup"


@patch("app.core.security.verify_device_token")
@patch("app.iot.comms_api.db")
def test_sync_legacy_packet_id_accepted(mock_db, mock_verify, client):
    """Geri uyumluluk: message_id olmadan packet_id taşıyan eski istemci de
    kabul edilir; kimlik packet_id'den türetilir (§7)."""
    mock_verify.return_value = {"device_id": "device_001", "farm_id": "farm_001"}
    mock_db.sensor_data.insert_one.return_value = MagicMock(inserted_id=ObjectId())
    legacy = {
        "packet_id": "legacy-pkt",
        "timestamp": "2026-10-10T12:00:00",
        "readings": [{"type": "temperature", "value": 20.0}],
    }
    response = client.post(
        "/api/iot/sync",
        json={"measurements": [legacy], "events": []},
        headers={"device-token": "v"},
    )
    body = response.get_json()
    assert response.status_code == 200
    assert body["results"][0]["status"] == "accepted"
    # message_id, packet_id'den türetildi.
    assert body["results"][0]["message_id"] == "legacy-pkt"
