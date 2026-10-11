"""Kapsam bosluklari: AI anomali tespiti ve gelismis analitik servisi."""

from unittest.mock import patch

from bson import ObjectId

from ai.services.anomaly_detector import AnomalyDetector

# ------------------------------------------------------- ai anomaly detector


def test_ai_anomaly_check_and_batch():
    detector = AnomalyDetector()
    anomalies = detector.check(
        {
            "device_id": "d1",
            "timestamp": "2026-05-01",
            "soil_moisture": 5,
            "temperature": 60,
            "humidity": "yuksek",
        }
    )
    types = {a["type"] for a in anomalies}
    assert types == {"critical_low", "out_of_range", "critical_high"}
    assert detector.check({"soil_moisture": 50}) == []

    results = detector.check_batch(
        [
            {"device_id": "d1", "timestamp": 1, "soil_moisture": 5},
            {"device_id": "d2", "timestamp": 2, "soil_moisture": 50},
        ]
    )
    assert len(results) == 1
    assert results[0]["device_id"] == "d1"


def test_ai_anomaly_sensor_failure_and_trend():
    detector = AnomalyDetector()
    assert detector.detect_sensor_failure([])["status"] == "unknown"
    assert detector.detect_sensor_failure([1, 2])["status"] == "insufficient_data"
    assert detector.detect_sensor_failure([0, 0, 0])["status"] == "failure"
    assert detector.detect_sensor_failure([5, 5, 5])["status"] == "stuck"
    assert detector.detect_sensor_failure([0, 0, 0.2, 0])["status"] == "failure"
    ok = detector.detect_sensor_failure([10, 20, 30])
    assert ok["status"] == "ok"
    assert ok["std"] > 0

    assert detector.detect_trend([1, 2])["trend"] == "unknown"
    assert detector.detect_trend([1, 2, 10, 20, 30])["trend"] == "increasing"
    assert detector.detect_trend([30, 20, 10, 5, 1])["trend"] == "decreasing"
    assert detector.detect_trend([10, 11, 10, 11, 10])["trend"] == "stable"


# ------------------------------------------------------------ analytics


@patch("app.services.analytics.db")
def test_analytics_user_activity(mock_db):
    from app.services.analytics import AnalyticsService

    mock_db.audit_logs.aggregate.return_value = [
        {"_id": {"date": "2026-05-01", "action": "login"}, "count": 2},
        {"_id": {"date": "2026-05-01", "action": "logout"}, "count": 1},
    ]
    activity = AnalyticsService.get_user_activity(str(ObjectId()), days=30)
    assert activity["total_actions"] == 3
    assert activity["daily_breakdown"] == {"2026-05-01": 3}

    # Gecersiz kimlik: string filtre denenir
    AnalyticsService.get_user_activity("gecersiz", days=0)
    assert mock_db.audit_logs.aggregate.called


@patch("app.services.analytics.db")
def test_analytics_farm_analytics(mock_db):
    from app.services.analytics import AnalyticsService

    farm_id = str(ObjectId())
    mock_db.farms.find_one.return_value = {"name": "Merkez"}
    mock_db.devices.find.return_value = [{"device_id": "d1"}]
    mock_db.sensor_readings.aggregate.return_value = [{"avg_value": 30, "count": 2}]
    mock_db.irrigation_logs.aggregate.return_value = [{"total_water": 100}]
    mock_db.harvests.aggregate.return_value = [{"_id": "bugday", "total_yield": 5}]

    analytics = AnalyticsService.get_farm_analytics(farm_id)
    assert analytics["farm_name"] == "Merkez"
    assert analytics["sensors"]["soil_moisture"]["avg_value"] == 30
    assert analytics["irrigation"]["total_water"] == 100
    assert analytics["yield"]["bugday"]["total_yield"] == 5

    only_sensors = AnalyticsService.get_farm_analytics(farm_id, metric="sensors")
    assert "irrigation" not in only_sensors

    assert AnalyticsService.get_farm_analytics("gecersiz") == {
        "error": "Invalid farm_id"
    }

    mock_db.farms.find_one.return_value = None
    assert AnalyticsService.get_farm_analytics(farm_id) == {"error": "Farm not found"}


@patch("app.services.analytics.db")
def test_analytics_empty_and_report(mock_db):
    from app.services.analytics import AnalyticsService

    farm_id = str(ObjectId())
    mock_db.farms.find_one.return_value = {"name": "Merkez"}
    mock_db.devices.find.return_value = []
    mock_db.irrigation_logs.aggregate.return_value = []
    mock_db.harvests.aggregate.return_value = []
    analytics = AnalyticsService.get_farm_analytics(farm_id)
    assert analytics["sensors"] == {}
    assert analytics["irrigation"] == {}
    assert analytics["yield"] == {}

    assert AnalyticsService._get_sensor_summary("gecersiz") == {}
    assert AnalyticsService._get_irrigation_stats("gecersiz") == {}
    assert AnalyticsService._get_yield_analysis("gecersiz") == {}

    from datetime import datetime

    mock_db.__getitem__.return_value.aggregate.return_value = [
        {"_id": "2026-05-01", "value": 1}
    ]
    series = AnalyticsService.get_time_series_data(
        "sensor_readings",
        "soil_moisture",
        datetime(2026, 5, 1),
        datetime(2026, 5, 2),
        interval="hour",
        filters={"device_id": "d1"},
    )
    assert series == [{"_id": "2026-05-01", "value": 1}]

    user_id = str(ObjectId())
    mock_db.users.find_one.return_value = {"name": "Ali"}
    mock_db.farms.find.return_value = [{"_id": ObjectId(), "name": "Tarla"}]
    report = AnalyticsService.generate_report(user_id)
    assert report["user_name"] == "Ali"
    assert report["farm_count"] == 1

    mock_db.users.find_one.return_value = None
    assert AnalyticsService.generate_report(user_id)["error"] == "User not found"
