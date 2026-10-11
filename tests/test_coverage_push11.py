"""Kapsam bosluklari: API analitik servisi ve sulama dogrulama yardimcilari."""

from datetime import datetime
from unittest.mock import MagicMock
from unittest.mock import patch

from pymongo.errors import PyMongoError

from app.irrigation.service import _farm_owned
from app.irrigation.service import _get_owned_schedule
from app.irrigation.service import _parse_hhmm
from app.irrigation.service import _record_schedule_event
from app.irrigation.service import validate_schedule_payload
from app.services.api_analytics import APIAnalytics

# ------------------------------------------------------------ api analytics


@patch("app.services.api_analytics.db")
def test_api_analytics_recording_and_stats(mock_db):
    APIAnalytics.record_request("/api/x", "GET", 200, 12.345, user_id="u1")
    assert mock_db.api_logs.insert_one.called

    mock_db.api_logs.insert_one.side_effect = PyMongoError("boom")
    APIAnalytics.record_request("/api/x", "GET", 200, 1.0)

    mock_db.api_logs.aggregate.return_value = [
        {
            "_id": {"endpoint": "/api/x", "method": "GET"},
            "count": 4,
            "avg_duration_ms": 10.0,
            "error_count": 1,
        },
        {
            "_id": {"endpoint": "/api/y", "method": "POST"},
            "count": 0,
            "avg_duration_ms": 5.0,
            "error_count": 0,
        },
    ]
    usage = APIAnalytics.get_usage_stats(hours=1)
    assert usage["period_hours"] == 1
    assert usage["endpoints"][0]["error_rate"] == 25.0
    assert usage["endpoints"][1]["error_rate"] == 0

    mock_db.api_logs.aggregate.return_value = [
        {"_id": "/api/x", "avg_duration_ms": 2000.0}
    ]
    assert APIAnalytics.get_slow_endpoints(threshold_ms=100) == [
        {"_id": "/api/x", "avg_duration_ms": 2000.0}
    ]

    mock_db.api_logs.aggregate.return_value = [
        {"_id": 500, "count": 2, "endpoints": ["/api/x"]}
    ]
    mock_db.api_logs.count_documents.return_value = 10
    summary = APIAnalytics.get_error_summary(hours=2)
    assert summary["total_errors"] == 2
    assert summary["error_rate"] == 20.0
    assert summary["by_status_code"]["500"]["count"] == 2

    mock_db.api_logs.count_documents.return_value = 0
    mock_db.api_logs.aggregate.return_value = []
    assert APIAnalytics.get_error_summary()["error_rate"] == 0

    mock_db.api_logs.delete_many.return_value = MagicMock(deleted_count=5)
    assert APIAnalytics.trim_old_logs(days=1) == 5


# --------------------------------------------------------------- irrigation


def test_irrigation_parse_hhmm():
    assert _parse_hhmm(None) is None
    assert _parse_hhmm("08") is None
    assert _parse_hhmm("aa:bb") is None
    assert _parse_hhmm("25:00") is None
    assert _parse_hhmm("08:30") == 510


def test_irrigation_validate_schedule_payload():
    base = {
        "device_id": "d1",
        "start_time": "08:00",
        "end_time": "09:00",
        "frequency": "daily",
        "duration_minutes": 30,
    }
    assert validate_schedule_payload(base) is None
    assert validate_schedule_payload({})[1] == 400
    assert validate_schedule_payload({**base, "start_time": "bad"})[0].startswith(
        "start_time HH:MM"
    )
    assert validate_schedule_payload({**base, "end_time": "bad"})[0].startswith(
        "end_time HH:MM"
    )
    assert validate_schedule_payload({**base, "duration_minutes": None})[0].startswith(
        "duration_minutes zorunludur"
    )
    assert validate_schedule_payload({**base, "frequency": "weekly"})[0].startswith(
        "weekly frequency"
    )
    assert validate_schedule_payload(
        {**base, "frequency": "weekly", "days_of_week": ["Funday"]}
    )[0].startswith("days_of_week")
    assert validate_schedule_payload({**base, "frequency": "custom"})[0].startswith(
        "custom frequency"
    )
    assert (
        validate_schedule_payload({**base, "frequency": "custom", "interval_days": 2})
        is None
    )
    assert validate_schedule_payload({**base, "interval_days": 0})[0].startswith(
        "interval_days"
    )


@patch("app.irrigation.service.db")
def test_irrigation_owned_helpers_and_event(mock_db):
    assert _farm_owned("gecersiz", "u1") is None
    assert _get_owned_schedule("gecersiz", "u1") is None

    _record_schedule_event({"_id": "s1", "user_id": "u1"}, "started", {"extra": 1})
    entry = mock_db.irrigation_events.insert_one.call_args[0][0]
    assert entry["event_type"] == "started"
    assert entry["extra"] == 1
