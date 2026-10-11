"""Kapsam bosluklari: AI dashboard uclari."""

from datetime import datetime
from unittest.mock import patch

from bson import ObjectId

from ai.api.dashboard import _device_id
from ai.api.dashboard import _serialize_prediction
from tests.conftest import auth_headers
from tests.conftest import register_and_login

PREDICTION = {
    "needs_irrigation": True,
    "duration_minutes": 20,
    "confidence": 0.8,
    "reason": "kuru",
}


def test_ai_dashboard_helpers():
    out = _serialize_prediction(
        {"_id": ObjectId(), "created_at": datetime(2026, 1, 1), "x": 1}
    )
    assert isinstance(out["id"], str)
    assert out["created_at"].endswith("Z")
    assert out["x"] == 1

    assert _device_id({"device_id": "d1"}) == "d1"
    assert _device_id({"_id": "d2"}) == "d2"
    assert _device_id({}) is None


def test_ai_dashboard_overview_and_recommendations(client):
    token = register_and_login(client)
    headers = auth_headers(token)

    with (
        patch("ai.api.dashboard.collector") as collector,
        patch("ai.api.dashboard.predictor") as predictor,
        patch("ai.api.dashboard.detector") as detector,
    ):
        collector.get_all_devices.return_value = [
            {"device_id": "d1", "name": "ESP"},
            {},
        ]
        collector.get_sensor_history.return_value = [{"soil_moisture": 10}]
        predictor.predict.return_value = PREDICTION
        detector.check.return_value = [{"type": "critical_low"}]

        overview = client.get("/api/ai/dashboard/overview", headers=headers)
        assert overview.status_code == 200
        body = overview.get_json()
        assert body["device_count"] == 2
        assert len(body["devices"]) == 1
        assert body["devices"][0]["device_id"] == "d1"
        assert collector.save_prediction.called

        recs = client.get("/api/ai/dashboard/recommendations", headers=headers)
        assert recs.status_code == 200
        assert recs.get_json()["count"] == 1
        assert recs.get_json()["recommendations"][0]["action"] == "irrigate"


def test_ai_dashboard_crops_history_models(client):
    token = register_and_login(client)
    headers = auth_headers(token)

    with patch("ai.api.dashboard.recommender") as recommender:
        recommender.recommend.return_value = [{"crop": "bugday"}]
        assert (
            client.post("/api/ai/dashboard/crops", json={}, headers=headers).status_code
            == 400
        )
        resp = client.post("/api/ai/dashboard/crops", json={"soil": 1}, headers=headers)
        assert resp.get_json()["suggestions"] == [{"crop": "bugday"}]

    assert client.get("/api/ai/dashboard/history", headers=headers).status_code == 400
    assert (
        client.get(
            "/api/ai/dashboard/history?device_id=d1&limit=abc", headers=headers
        ).status_code
        == 400
    )
    assert (
        client.get(
            "/api/ai/dashboard/history?device_id=d1&limit=0", headers=headers
        ).status_code
        == 400
    )

    with patch("ai.api.dashboard.collector") as collector:
        collector.get_predictions.return_value = [
            {"_id": ObjectId(), "created_at": datetime(2026, 1, 1)}
        ]
        resp = client.get(
            "/api/ai/dashboard/history?device_id=d1&limit=5", headers=headers
        )
    assert resp.get_json()["count"] == 1
    assert isinstance(resp.get_json()["predictions"][0]["id"], str)

    with patch("ai.api.dashboard.current_models", return_value=[{"name": "m1"}]):
        resp = client.get("/api/ai/dashboard/models", headers=headers)
    assert resp.get_json()["models"] == [{"name": "m1"}]


def test_ai_dashboard_irrigation_command(client):
    token = register_and_login(client)
    headers = auth_headers(token)

    assert (
        client.post(
            "/api/ai/dashboard/irrigation-command", json={}, headers=headers
        ).status_code
        == 400
    )
    assert (
        client.post(
            "/api/ai/dashboard/irrigation-command",
            json={"device_id": "d1", "soil_moisture": "abc"},
            headers=headers,
        ).status_code
        == 400
    )

    with patch("ai.api.dashboard.predictor") as predictor:
        predictor.predict.return_value = {
            "minutes": 0,
            "confidence": 0.9,
            "reason": "kuru",
        }
        resp = client.post(
            "/api/ai/dashboard/irrigation-command",
            json={"device_id": "d1", "soil_moisture": 10},
            headers=headers,
        )
    assert resp.status_code == 201
    assert resp.get_json()["should_irrigate"] is True

    with (
        patch("ai.api.dashboard.predictor") as predictor,
        patch(
            "app.services.audit.AuditLogger.log",
            side_effect=RuntimeError("audit yok"),
        ),
    ):
        predictor.predict.return_value = {
            "minutes": 30,
            "confidence": 0.9,
            "reason": "yeterli",
        }
        resp = client.post(
            "/api/ai/dashboard/irrigation-command",
            json={"device_id": "d1", "soil_moisture": 60},
            headers=headers,
        )
    assert resp.status_code == 201
    assert resp.get_json()["should_irrigate"] is False
