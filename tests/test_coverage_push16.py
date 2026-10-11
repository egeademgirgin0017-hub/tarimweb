"""Kapsam bosluklari: AI veri toplayici ve AI REST uclari."""

from unittest.mock import MagicMock
from unittest.mock import patch

from flask import Flask

from ai.data.collector import DataCollector

flask_app = Flask(__name__)


# ----------------------------------------------------------- data collector


def test_data_collector_without_db():
    collector = DataCollector()
    collector.db = None
    assert collector.get_sensor_history("d1") == []
    assert collector.get_all_devices() == []
    assert collector.prepare_training_data() == {"error": "MongoDB bağlantısı yok"}
    assert collector.save_prediction("d1", {}) is None
    assert collector.get_predictions("d1") == []


def test_data_collector_with_db():
    collector = DataCollector()
    collector.db = MagicMock()

    collector.db.devices.find.return_value = [
        {"_id": "abc"},
        {"device_id": "d2", "_id": "x"},
    ]
    devices = collector.get_all_devices()
    assert devices[0]["device_id"] == "abc"
    assert devices[1]["device_id"] == "d2"

    collector.db.sensor_readings.aggregate.return_value = [{"_id": "d1", "readings": 3}]
    data = collector.prepare_training_data(days=1)
    assert data["total_readings"] == 3
    assert data["device_count"] == 1

    collector.save_prediction("d1", {"x": 1})
    assert collector.db.ai_predictions.insert_one.called

    collector.db.ai_predictions.find.return_value.sort.return_value.limit.return_value = [
        {"x": 1}
    ]
    assert collector.get_predictions("d1") == [{"x": 1}]

    collector.db.sensor_readings.find.return_value.sort.return_value = [{"a": 1}]
    assert collector.get_sensor_history("d1") == [{"a": 1}]


# ------------------------------------------------------------------ ai api


def test_ai_api_view_functions():
    from ai.api import check_anomaly
    from ai.api import health
    from ai.api import predict_irrigation
    from ai.api import recommend_crops

    with flask_app.test_request_context("/x", method="POST", json={}):
        _body, status = predict_irrigation()
        assert status == 400

    with flask_app.test_request_context(
        "/x",
        method="POST",
        json={"soil_moisture": 10, "temperature": 35, "humidity": 20},
    ):
        resp = predict_irrigation()
    assert resp.get_json()["needs_irrigation"] is True

    with flask_app.test_request_context("/x", method="POST", json={}):
        _body, status = recommend_crops()
        assert status == 400

    with patch("ai.api.crops") as crops:
        crops.recommend.return_value = [{"crop": "bugday"}]
        with flask_app.test_request_context(
            "/x", method="POST", json={"top_n": 2, "soil_moisture": 30}
        ):
            resp = recommend_crops()
    assert resp.get_json()["recommendations"] == [{"crop": "bugday"}]

    with flask_app.test_request_context("/x", method="POST", json={}):
        _body, status = check_anomaly()
        assert status == 400

    with flask_app.test_request_context("/x", method="POST", json={"soil_moisture": 5}):
        resp = check_anomaly()
    body = resp.get_json()
    assert body["status"] == "critical"
    assert body["count"] == 1

    with flask_app.test_request_context("/api/ai/health"):
        resp = health()
    assert resp.get_json()["status"] == "healthy"
