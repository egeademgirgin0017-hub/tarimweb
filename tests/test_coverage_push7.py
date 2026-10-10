"""Kapsam bosluklari: IoT anomali dedektoru ve sulama optimizasyonu."""

from unittest.mock import MagicMock
from unittest.mock import patch

from bson import ObjectId
from flask import Flask
from pymongo.errors import PyMongoError

from app.analytics.optimization import calculate_irrigation
from app.analytics.optimization import get_irrigation_recommendation
from app.analytics.optimization import get_weather_forecast
from app.analytics.optimization import schedule_irrigation
from app.iot.anomaly_detector import AnomalyDetector
from app.iot.anomaly_detector import _notify_push

flask_app = Flask(__name__)


# ------------------------------------------------------ iot anomaly detector


@patch("app.iot.anomaly_detector.db")
def test_iot_anomaly_thresholds_and_batch(mock_db):
    mock_db.sensor_readings.aggregate.return_value = []

    critical = AnomalyDetector.check_reading("d1", "temperature", 999)
    assert critical["anomaly"] is True
    assert critical["severity"] == "critical"

    assert AnomalyDetector.check_reading("d1", "temperature", 25)["anomaly"] is False
    assert AnomalyDetector.check_reading("d1", "bilinmeyen", 5)["anomaly"] is False

    batch = AnomalyDetector.check_batch("d1", {"temperature": 999, "humidity": 50})
    assert len(batch) == 1


@patch("app.iot.anomaly_detector.db")
def test_iot_anomaly_statistical_paths(mock_db):
    mock_db.sensor_readings.aggregate.return_value = [
        {
            "_id": None,
            "values": [10.0] * 10,
            "count": 10,
            "mean": 10.0,
            "min": 10.0,
            "max": 10.0,
        }
    ]
    assert AnomalyDetector.check_reading("d1", "humidity", 50)["anomaly"] is False

    values = [10.0, 11.0, 9.0, 10.5, 9.5, 10.2, 9.8, 10.1, 9.9, 10.3]
    mock_db.sensor_readings.aggregate.return_value = [
        {
            "_id": None,
            "values": values,
            "count": 10,
            "mean": 10.0,
            "min": 9.0,
            "max": 11.0,
        }
    ]
    outlier = AnomalyDetector.check_reading("d1", "humidity", 50)
    assert outlier["severity"] == "warning"

    mock_db.sensor_readings.aggregate.return_value = [
        {
            "_id": None,
            "values": [10.0, 10.4],
            "count": 10,
            "mean": 10.0,
            "min": 9.0,
            "max": 11.0,
        }
    ]
    slight = AnomalyDetector.check_reading("d1", "humidity", 10.7)
    assert slight["severity"] == "info"


@patch("app.iot.anomaly_detector.db")
def test_iot_anomaly_stats_and_summary(mock_db):
    mock_db.sensor_readings.aggregate.return_value = []
    assert AnomalyDetector._get_sensor_stats("d1", "humidity") is None

    mock_db.sensor_readings.aggregate.return_value = [
        {"_id": None, "values": [5.0], "count": 1, "mean": 5.0, "min": 5.0, "max": 5.0}
    ]
    assert AnomalyDetector._get_sensor_stats("d1", "humidity")["std"] == 0

    mock_db.sensor_readings.aggregate.return_value = [
        {
            "_id": None,
            "values": [5.0, 7.0],
            "count": 2,
            "mean": 6.0,
            "min": 5.0,
            "max": 7.0,
        }
    ]
    pair = AnomalyDetector._get_sensor_stats("d1", "humidity")
    assert pair["count"] == 2
    assert "values" not in pair

    mock_db.anomalies.find.return_value.sort.return_value = [
        {"severity": "critical", "sensor_type": "temperature"},
        {"severity": "warning", "sensor_type": "humidity"},
    ]
    summary = AnomalyDetector.get_anomaly_summary("d1", hours=6)
    assert summary["total_anomalies"] == 2
    assert summary["by_severity"] == {"critical": 1, "warning": 1}
    assert summary["by_sensor"] == {"temperature": 1, "humidity": 1}

    recorded = AnomalyDetector.record_anomaly(
        "d1", "temperature", 99.0, "critical", "cok sicak"
    )
    assert recorded["severity"] == "critical"
    assert mock_db.anomalies.insert_one.called


@patch("app.iot.anomaly_detector.db")
def test_iot_anomaly_notify_push_paths(mock_db):
    _notify_push({"device_id": "d1"})  # uygulama baglami yok -> sessiz

    mock_db.push_subscriptions.find.return_value = [{"endpoint": "e1"}]
    with patch("app.push.utils._send_one", return_value=True):
        with flask_app.app_context():
            _notify_push({"device_id": "d1", "sensor_type": "t", "reason": "r"})
    assert mock_db.push_subscriptions.find.called

    mock_db.push_subscriptions.find.side_effect = PyMongoError("boom")
    with flask_app.app_context():
        _notify_push({"device_id": "d1"})


# ------------------------------------------------------------- optimization


@patch("app.analytics.optimization.db")
def test_optimization_recommendation_paths(mock_db):
    field_id = str(ObjectId())
    mock_db.fields.find_one.return_value = {
        "_id": ObjectId(field_id),
        "device_id": "d1",
        "location": {"city": "Konya"},
    }
    mock_db.sensor_readings.find_one.return_value = {
        "soil_moisture": 20,
        "temperature": 35,
    }
    rec = get_irrigation_recommendation(field_id)
    assert rec["needs_irrigation"] is True
    assert rec["field_id"] == field_id

    mock_db.fields.find_one.return_value = {"_id": ObjectId(field_id)}
    no_device = get_irrigation_recommendation(field_id)
    assert no_device["soil_moisture"] == 50

    mock_db.fields.find_one.return_value = None
    assert get_irrigation_recommendation(field_id)["error"] == "Tarla bulunamadı"

    mock_db.fields.find_one.side_effect = PyMongoError("boom")
    assert "error" in get_irrigation_recommendation(field_id)


@patch("app.analytics.optimization.db")
def test_optimization_schedule_paths(mock_db):
    mock_db.irrigation_schedules.insert_one.return_value = MagicMock(inserted_id="s1")
    schedule = schedule_irrigation("u1", "f1", {"duration_minutes": 10})
    assert schedule["_id"] == "s1"
    assert schedule["duration_minutes"] == 10
    assert schedule["status"] == "scheduled"

    mock_db.irrigation_schedules.insert_one.side_effect = PyMongoError("boom")
    assert "error" in schedule_irrigation("u1", "f1", None)


def test_optimization_weather_and_calculation():
    assert get_weather_forecast(None)["temperature"] == 25
    assert get_weather_forecast("Konya")["forecast"] == "Güneşli"

    rainy = calculate_irrigation(
        {"_id": None},
        {"soil_moisture": 10, "temperature": 35},
        {"rain_probability": 80},
    )
    assert rainy["water_saved_liters"] > 0
    assert rainy["field_id"] is None

    normal = calculate_irrigation({"_id": "x"}, None, None)
    assert normal["needs_irrigation"] is False
    assert normal["recommended_duration_minutes"] == 0
    assert normal["field_id"] == "x"
