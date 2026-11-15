"""Kapsam testleri: gunluk ozet servisi ve WebSocket event handler'lari.

``app.services.daily_summary`` daha once hic calistirilmiyordu (0%);
``app.ws.events`` yalnizca import ediliyordu. Bu dosya iki modulu de
gercek dallariyla calistirir.
"""

from datetime import UTC
from datetime import datetime
from datetime import timedelta
from types import SimpleNamespace

import pytest
from bson import ObjectId

from app.services import daily_summary
from app.ws import events as ws_events

# ── Gunluk ozet servisi ─────────────────────────────────────────


class TestDailySummaryQueries:
    def test_get_user_fields_and_devices(self, mongodb):
        mongodb.fields.insert_one({"owner_id": "u1", "name": "Kuzey"})
        mongodb.devices.insert_one({"field_id": "f1", "device_id": "dev-1"})
        mongodb.devices.insert_one({"field_id": "f2", "device_id": "dev-2"})

        fields = daily_summary.get_user_fields("u1")
        assert fields[0]["name"] == "Kuzey"
        assert isinstance(fields[0]["_id"], str)

        devices = daily_summary.get_field_devices("f1")
        assert [d["device_id"] for d in devices] == ["dev-1"]
        assert isinstance(devices[0]["_id"], str)

    def test_get_latest_sensor_readings_aggregates(self, mongodb):
        now = datetime.now(UTC)
        mongodb.sensor_readings.insert_many(
            [
                {
                    "metadata": {"device_id": "dev-1"},
                    "timestamp": now - timedelta(hours=1),
                    "temperature": 20,
                    "humidity": 50,
                    "soil_moisture": 40,
                    "ph": 6.5,
                },
                {
                    "metadata": {"device_id": "dev-1"},
                    "timestamp": now - timedelta(hours=2),
                    "temperature": 30,
                    "humidity": 60,
                    "soil_moisture": 50,
                    "ph": 7.5,
                },
            ]
        )
        rows = daily_summary.get_latest_sensor_readings(["dev-1"])
        assert len(rows) == 1
        assert rows[0]["count"] == 2
        assert rows[0]["avg_temperature"] == 25


class TestWeatherSummary:
    def test_maps_provider_result(self, app, monkeypatch):
        monkeypatch.setattr(
            daily_summary,
            "get_weather",
            lambda city, key: {
                "success": True,
                "temperature": 21,
                "description": "Açık",
            },
        )
        with app.app_context():
            result = daily_summary.get_weather_summary("Konya")
        assert result == {
            "temperature": 21,
            "condition": "Açık",
            "rain_probability": 0,
        }

    def test_missing_description_defaults(self, app, monkeypatch):
        monkeypatch.setattr(
            daily_summary,
            "get_weather",
            lambda city, key: {"success": True, "temperature": 5},
        )
        with app.app_context():
            result = daily_summary.get_weather_summary("Konya")
        assert result["condition"] == "Bilgi yok"

    def test_provider_failure(self, app, monkeypatch):
        monkeypatch.setattr(
            daily_summary, "get_weather", lambda city, key: {"success": False}
        )
        with app.app_context():
            result = daily_summary.get_weather_summary("Konya")
        assert result["temperature"] is None
        assert result["condition"] == "Bilgi yok"

    def test_empty_city_skips_provider(self, app):
        with app.app_context():
            assert daily_summary.get_weather_summary("")["temperature"] is None


class TestBuildFieldSummary:
    @pytest.fixture(autouse=True)
    def _stubs(self, monkeypatch):
        monkeypatch.setattr(
            daily_summary,
            "IrrigationOptimizer",
            SimpleNamespace(
                get_irrigation_advice=lambda field_id, crop: {
                    "action": "sulama_gerekli",
                    "minutes": 30,
                }
            ),
        )
        monkeypatch.setattr(
            daily_summary,
            "DiseaseDetector",
            SimpleNamespace(
                check_disease_risk=lambda field_id: {"risk_score": 65, "risk": "high"}
            ),
        )
        monkeypatch.setattr(
            daily_summary,
            "get_weather_summary",
            lambda city, country: {
                "temperature": 25,
                "condition": "Güneşli",
                "rain_probability": 0,
            },
        )

    def test_with_readings(self, monkeypatch):
        monkeypatch.setattr(
            daily_summary,
            "get_latest_sensor_readings",
            lambda device_ids, hours=24: [
                {
                    "avg_temperature": 24.55,
                    "avg_humidity": 55.44,
                    "avg_soil_moisture": 42.22,
                    "avg_ph": 6.66,
                    "count": 12,
                }
            ],
        )
        summary = daily_summary.build_field_summary(
            {"field_id": "f1", "name": "Kuzey", "crop_type": "buğday", "city": "Konya"},
            ["dev-1"],
        )
        assert summary["sensor_readings"]["temperature"] == 24.6
        assert summary["sensor_readings"]["reading_count"] == 12
        assert summary["irrigation"]["action"] == "sulama_gerekli"
        assert summary["disease_risk"]["risk_score"] == 65

    def test_without_readings(self, monkeypatch):
        monkeypatch.setattr(
            daily_summary,
            "get_latest_sensor_readings",
            lambda device_ids, hours=24: [],
        )
        summary = daily_summary.build_field_summary({"_id": "f1"}, [])
        assert summary["field_id"] == "f1"
        assert summary["field_name"] == "f1"
        assert summary["crop_type"] == "bilinmiyor"
        assert summary["sensor_readings"]["temperature"] == 0

    def test_weather_failure_fallback(self, monkeypatch):
        monkeypatch.setattr(
            daily_summary,
            "get_latest_sensor_readings",
            lambda device_ids, hours=24: [],
        )

        def _boom(city, country):
            raise ConnectionError("offline")

        monkeypatch.setattr(daily_summary, "get_weather_summary", _boom)
        summary = daily_summary.build_field_summary({"field_id": "f1"}, [])
        assert summary["weather"]["condition"] == "Bilgi yok"


class TestGenerateDailySummary:
    @pytest.mark.parametrize(
        ("risk", "irrigation", "expected"),
        [
            (70, {"action": "bekle"}, "dikkat"),
            (40, {"action": "bekle"}, "uyari"),
            (10, {"action": "bekle"}, "normal"),
            (10, {"action": "sulama_gerekli"}, "dikkat"),
        ],
    )
    def test_overall_status(self, monkeypatch, risk, irrigation, expected):
        monkeypatch.setattr(
            daily_summary, "get_user_fields", lambda user_id: [{"field_id": "f1"}]
        )
        monkeypatch.setattr(
            daily_summary, "get_field_devices", lambda field_id: [{"device_id": "d1"}]
        )
        monkeypatch.setattr(
            daily_summary,
            "build_field_summary",
            lambda field, device_ids: {
                "disease_risk": {"risk_score": risk},
                "irrigation": irrigation,
            },
        )
        report = daily_summary.generate_daily_summary("u1")
        assert report["overall_status"] == expected
        assert report["total_fields"] == 1

    def test_empty_fields(self, monkeypatch):
        monkeypatch.setattr(daily_summary, "get_user_fields", lambda user_id: [])
        report = daily_summary.generate_daily_summary("u1")
        assert report["total_fields"] == 0
        assert report["avg_disease_risk"] == 0
        assert report["overall_status"] == "normal"


class TestSendDailySummaryEmail:
    def test_preferences_add_sms(self, mongodb, monkeypatch):
        captured = {}

        def _notify_user(**kwargs):
            captured.update(kwargs)
            return {"results": []}

        monkeypatch.setattr(daily_summary, "notify_user", _notify_user)
        mongodb.notification_preferences.insert_one(
            {
                "user_id": "u1",
                "email": "a@b.com",
                "phone": "+905551112233",
                "locale": "tr",
            }
        )
        report = {"date": "2026-01-01", "total_fields": 2, "fields": []}
        daily_summary.send_daily_summary_email("u1", report)
        assert captured["channels"] == ["email", "sms"]
        assert captured["context"]["email"] == "a@b.com"
        assert captured["template_name"] == "daily_summary"

    def test_without_preferences(self, monkeypatch):
        captured = {}
        monkeypatch.setattr(
            daily_summary,
            "notify_user",
            lambda **kwargs: captured.update(kwargs) or {"results": []},
        )
        daily_summary.send_daily_summary_email("u1", {})
        assert captured["channels"] == ["email"]
        assert captured["context"]["email"] is None
        assert captured["locale"] == "tr"


class TestRunDailySummaryJob:
    def test_runs_for_all_users(self, mongodb, monkeypatch):
        mongodb.users.delete_many({})
        mongodb.users.insert_many([{"_id": ObjectId()}, {"_id": ObjectId()}])
        monkeypatch.setattr(
            daily_summary,
            "generate_daily_summary",
            lambda user_id: {"user_id": user_id},
        )
        monkeypatch.setattr(
            daily_summary,
            "send_daily_summary_email",
            lambda user_id, report: {"results": []},
        )
        result = daily_summary.run_daily_summary_job()
        assert result["total_users"] == 2
        assert result["success_count"] == 2
        assert result["fail_count"] == 0


# ── WebSocket event handler'lari ────────────────────────────────


class TestWebSocketEvents:
    @pytest.fixture
    def calls(self, monkeypatch):
        recorded = []
        monkeypatch.setattr(
            ws_events, "emit", lambda *args, **kwargs: recorded.append(("emit", args))
        )
        monkeypatch.setattr(
            ws_events,
            "join_room",
            lambda *args, **kwargs: recorded.append(("join", args)),
        )
        monkeypatch.setattr(
            ws_events,
            "leave_room",
            lambda *args, **kwargs: recorded.append(("leave", args)),
        )
        return recorded

    def test_sensor_connect_and_disconnect(self, calls):
        ws_events.on_sensor_connect()
        ws_events.on_sensor_disconnect()
        assert calls[0][0] == "emit"

    def test_subscribe_and_unsubscribe(self, calls):
        ws_events.on_subscribe_field({"field_id": "f1"})
        ws_events.on_unsubscribe_field({"field_id": "f1"})
        assert ("join", ("field:f1",)) in calls
        assert ("leave", ("field:f1",)) in calls

    def test_subscribe_without_field_is_noop(self, calls):
        ws_events.on_subscribe_field(None)
        ws_events.on_unsubscribe_field({})
        assert calls == []

    def test_alerts_handlers(self, calls):
        ws_events.on_alerts_connect()
        ws_events.on_alerts_disconnect()
        ws_events.on_subscribe_alerts({})
        assert ("join", ("alerts:all",)) in calls
        assert len([c for c in calls if c[0] == "emit"]) == 2
