"""Kapsam testleri: yeni API modulleri (harvest, rotation, fertilizer, simulator).

Bu uclarin buyuk bolumu yalniz sozlesme/chatbot testlerinde aniliyordu;
modul govdeleri ve dallari calistirilmiyordu.
"""

import json
from types import SimpleNamespace

import pytest
from conftest import auth_headers
from conftest import register_and_login
from conftest import register_and_login_email
from pymongo.errors import PyMongoError

from app.api import crop_rotation
from app.api import fertilizer_recommendation
from app.api import harvest_predictor
from app.api import notification_settings
from app.api import sensor_simulator


class _RaisingCollection:
    def find(self, *args, **kwargs):
        raise PyMongoError("boom")

    def find_one(self, *args, **kwargs):
        raise PyMongoError("boom")

    def insert_one(self, *args, **kwargs):
        raise PyMongoError("boom")

    def update_one(self, *args, **kwargs):
        raise PyMongoError("boom")


def _headers(client):
    return auth_headers(register_and_login(client))


# ── Harvest predictor ───────────────────────────────────────────


class TestHarvestPredictor:
    def test_supported_crops(self, client):
        resp = client.get("/api/harvest/crops", headers=_headers(client))
        assert resp.status_code == 200
        crops = resp.get_json()["crops"]
        assert "buğday" in crops and "domates" in crops

    def test_stages_known(self, client):
        resp = client.get("/api/harvest/stages/buğday", headers=_headers(client))
        assert resp.status_code == 200
        assert resp.get_json()["stages"]["tohum"] == 7

    def test_stages_alias(self, client):
        resp = client.get("/api/harvest/stages/mercil", headers=_headers(client))
        assert resp.status_code == 200
        assert resp.get_json()["crop_type"] == "mercil"

    def test_stages_unknown(self, client):
        resp = client.get("/api/harvest/stages/kiraz", headers=_headers(client))
        assert resp.status_code == 404

    def test_predict_missing_params(self, client):
        resp = client.post(
            "/api/harvest/predict",
            json={"crop_type": "buğday"},
            headers=_headers(client),
        )
        assert resp.status_code == 400
        assert "planting_date" in resp.get_json()["error"]

    def test_predict_and_persist(self, client, mongodb):
        resp = client.post(
            "/api/harvest/predict",
            json={
                "crop_type": "Buğday ",
                "planting_date": "2024-01-01",
                "weather_condition": "hot",
                "field_id": "f1",
            },
            headers=_headers(client),
        )
        assert resp.status_code == 200
        body = resp.get_json()
        assert body["crop_type"] == "buğday"
        assert body["weather_offset_days"] == 5
        assert body["field_id"] == "f1"
        assert mongodb.harvest_predictions.count_documents({}) == 1

    def test_predict_auto_weather_unreachable(self, client, monkeypatch):
        import urllib.request

        def _fail(*args, **kwargs):
            raise OSError("offline")

        monkeypatch.setattr(urllib.request, "urlopen", _fail)
        resp = client.post(
            "/api/harvest/predict",
            json={
                "crop_type": "arpa",
                "planting_date": "2024-05-01",
                "weather_condition": "auto",
            },
            headers=_headers(client),
        )
        assert resp.status_code == 200
        assert resp.get_json()["weather_condition"] == "normal"

    def test_infer_weather_temperature_branches(self, monkeypatch):
        import urllib.request

        class _Resp:
            def __init__(self, temp):
                self._temp = temp

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self):
                return json.dumps({"main": {"temp": self._temp}}).encode()

        from flask import Flask

        app = Flask(__name__)
        app.config["WEATHER_API_KEY"] = "key"
        with app.app_context():
            for temp, expected in [
                (5, "cold"),
                (40, "extreme_hot"),
                (30, "hot"),
                (20, "normal"),
            ]:
                monkeypatch.setattr(
                    urllib.request, "urlopen", lambda *a, t=temp, **k: _Resp(t)
                )
                assert harvest_predictor._infer_weather_from_api("X") == expected

    def test_infer_weather_without_key(self, monkeypatch):
        from flask import Flask

        app = Flask(__name__)
        app.config["WEATHER_API_KEY"] = ""
        with app.app_context():
            assert harvest_predictor._infer_weather_from_api("X") is None

    @pytest.mark.parametrize(
        ("days_ago", "crop", "weather", "status", "recommend"),
        [
            (-10, "buğday", "normal", "ilk_evre", "Gelişim devam ediyor"),
            (30, "buğday", "normal", "yaprak_gelisimi", "Gelişim devam ediyor"),
            (70, "mısır", "normal", "dolgu_evresi", "Hasat hazırlık"),
            (110, "buğday", "cold", "hasat_zamani", "Hasat zamanı geldi"),
            (105, "buğday", "normal", "hasat_onune", "2 hafta"),
        ],
    )
    def test_predict_progress_stages(self, days_ago, crop, weather, status, recommend):
        from datetime import UTC
        from datetime import datetime
        from datetime import timedelta

        date = datetime.now(UTC).replace(tzinfo=None) - timedelta(days=days_ago)
        result = harvest_predictor.predict_harvest(
            crop, date.strftime("%Y-%m-%d"), weather
        )
        assert result["status"] == status
        assert recommend in result["recommendation"]

    def test_recommendation_one_and_two_weeks(self):
        from datetime import UTC
        from datetime import datetime
        from datetime import timedelta

        today = datetime.now(UTC).replace(tzinfo=None)
        week = (today - timedelta(days=113)).strftime("%Y-%m-%d")
        result = harvest_predictor.predict_harvest("buğday", week)
        assert "1 hafta" in result["recommendation"]

        two_weeks = (today - timedelta(days=107)).strftime("%Y-%m-%d")
        result = harvest_predictor.predict_harvest("buğday", two_weeks)
        assert "2 hafta" in result["recommendation"]

    def test_invalid_date_and_unknown_crop(self):
        result = harvest_predictor.predict_harvest("bilinmeyen", "01/02/2024")
        assert result["crop_type"] == "bilinmeyen"
        assert result["base_days"] == 90
        assert result["growth_stages"] == []

    def test_persist_error_is_swallowed(self, client, monkeypatch):
        fake = SimpleNamespace(harvest_predictions=_RaisingCollection())
        monkeypatch.setattr(harvest_predictor, "db", fake)
        resp = client.post(
            "/api/harvest/predict",
            json={"crop_type": "arpa", "planting_date": "2024-01-01"},
            headers=_headers(client),
        )
        assert resp.status_code == 200
        assert resp.get_json()["crop_type"] == "arpa"


# ── Crop rotation ───────────────────────────────────────────────


class TestCropRotation:
    def test_families(self, client):
        resp = client.get("/api/crop-rotation/families", headers=_headers(client))
        assert resp.status_code == 200
        body = resp.get_json()
        assert body["families"]["buğday"] == "cereal"
        assert "nightshade" in body["rules"]

    def test_suggest_requires_fields(self, client):
        resp = client.post(
            "/api/crop-rotation/suggest", json={}, headers=_headers(client)
        )
        assert resp.status_code == 400

    def test_suggest_with_history(self, client, mongodb):
        headers = _headers(client)
        resp = client.post(
            "/api/crop-rotation/suggest",
            json={
                "field_id": "f1",
                "current_crop": "mercimek",
                "history": ["buğday", "arpa"],
            },
            headers=headers,
        )
        assert resp.status_code == 200
        body = resp.get_json()
        assert body["current_family"] == "legume"
        assert body["nitrogen_boost"] is True
        assert "buğday" in body["not_recommended"]
        assert "domates" in body["recommended_next_crops"]

    def test_suggest_unknown_crop_uses_defaults(self, client):
        resp = client.post(
            "/api/crop-rotation/suggest",
            json={"field_id": "f1", "current_crop": "kivi"},
            headers=_headers(client),
        )
        assert resp.status_code == 200
        body = resp.get_json()
        assert body["current_family"] == "other"
        assert body["break_years_suggested"] == 2

    def test_history_add_and_read(self, client):
        headers = _headers(client)
        first = client.post(
            "/api/crop-rotation/history/f1", json={"crop": "mercil"}, headers=headers
        )
        assert first.status_code == 200
        assert first.get_json()["history"] == ["mercimek"]

        client.post(
            "/api/crop-rotation/history/f1", json={"crop": "Buğday"}, headers=headers
        )
        read = client.get("/api/crop-rotation/history/f1", headers=headers)
        assert read.get_json()["history"] == ["mercimek", "buğday"]

    def test_history_requires_crop(self, client):
        resp = client.post(
            "/api/crop-rotation/history/f1", json={}, headers=_headers(client)
        )
        assert resp.status_code == 400

    def test_history_trims_to_five(self, client):
        headers = _headers(client)
        for crop in ["buğday", "arpa", "mısır", "domates", "patates", "biber"]:
            client.post(
                "/api/crop-rotation/history/f1", json={"crop": crop}, headers=headers
            )
        read = client.get("/api/crop-rotation/history/f1", headers=headers)
        assert len(read.get_json()["history"]) == 5

    def test_history_db_error_paths(self, client, monkeypatch):
        fake = SimpleNamespace(crop_rotation_history=_RaisingCollection())
        monkeypatch.setattr(crop_rotation, "db", fake)
        headers = _headers(client)
        assert (
            client.get("/api/crop-rotation/history/f1", headers=headers).get_json()[
                "history"
            ]
            == []
        )
        resp = client.post(
            "/api/crop-rotation/history/f1", json={"crop": "arpa"}, headers=headers
        )
        assert resp.status_code == 503


# ── Fertilizer recommendation ───────────────────────────────────


class TestFertilizer:
    def test_ph_correction_ranges(self):
        assert fertilizer_recommendation.get_ph_correction(4.5)["lime"] == 400
        assert fertilizer_recommendation.get_ph_correction(5.2)["lime"] == 300
        assert fertilizer_recommendation.get_ph_correction(6.0)["lime"] == 0
        assert fertilizer_recommendation.get_ph_correction(7.0)["lime"] == 0
        assert fertilizer_recommendation.get_ph_correction(8.0)["sulfur"] == 100
        assert fertilizer_recommendation.get_ph_correction(9.0)["sulfur"] == 200
        assert (
            fertilizer_recommendation.get_ph_correction(12.0)["note"]
            == "pH değeri tanımlanamadı"
        )

    def test_calculate_low_ph_and_deficits(self):
        result = fertilizer_recommendation.calculate_fertilizer(
            "buğday", 0, 0, 0, 4.5, 2
        )
        assert len(result["recommendations"]) == 4
        assert result["ph_correction"]["lime"] == 400
        assert result["estimated_cost_tl"] > 0

    def test_calculate_high_ph(self):
        result = fertilizer_recommendation.calculate_fertilizer(
            "arpa", 500, 500, 500, 8.5, 1
        )
        assert result["ph_correction"]["sulfur"] == 200
        assert result["recommendations"][0].startswith("Toprak besin")

    def test_calculate_unknown_crop(self):
        result = fertilizer_recommendation.calculate_fertilizer(
            "kivi", 100, 100, 100, 6.0, 1
        )
        assert result["crop_type"] == "kivi"
        assert result["fertilizer_needs_kg_per_da"]["nitrogen"] == 5.0

    def test_crops_and_prices(self, client):
        headers = _headers(client)
        crops = client.get("/api/fertilizer/crops", headers=headers)
        assert "buğday" in crops.get_json()["data"]["crops"]
        prices = client.get("/api/fertilizer/prices", headers=headers)
        assert prices.get_json()["data"]["prices_tl_per_kg"]["azot"] == 12.5

    def test_recommend_missing_params(self, client):
        resp = client.post(
            "/api/fertilizer/recommend",
            json={"crop_type": "buğday"},
            headers=_headers(client),
        )
        assert resp.status_code == 400
        assert "soil_n" in resp.get_json()["error"]

    def test_recommend_with_values(self, client):
        resp = client.post(
            "/api/fertilizer/recommend",
            json={
                "crop_type": "sunflower",
                "soil_n": 10,
                "soil_p": 10,
                "soil_k": 10,
                "ph": 6.5,
                "field_size_da": 5,
            },
            headers=_headers(client),
        )
        assert resp.status_code == 200
        data = resp.get_json()["data"]
        assert data["crop_type"] == "ayçiçeği"
        assert data["total_fertilizer_kg"]["nitrogen"] >= 0

    def test_recommend_field_lookup(self, client, mongodb):
        headers = _headers(client)
        token_user = mongodb.users.find_one({}, sort=[("created_at", -1)])
        mongodb.soil_tests.insert_one(
            {
                "user_id": str(token_user["_id"]),
                "field_id": "f1",
                "nitrogen": 10,
                "phosphorus": 10,
                "potassium": 10,
                "ph": 7.0,
            }
        )
        resp = client.post(
            "/api/fertilizer/recommend",
            json={"field_id": "f1", "crop_type": "buğday", "field_size_da": 1},
            headers=headers,
        )
        assert resp.status_code == 200
        data = resp.get_json()["data"]
        assert data["field_id"] == "f1"
        assert data["soil_analysis"]["ph"] == 7.0

    def test_soil_lookup_db_error(self, client, monkeypatch):
        fake = SimpleNamespace(soil_tests=_RaisingCollection())
        monkeypatch.setattr(fertilizer_recommendation, "db", fake)
        resp = client.post(
            "/api/fertilizer/recommend",
            json={"field_id": "f1", "crop_type": "buğday", "field_size_da": 1},
            headers=_headers(client),
        )
        assert resp.status_code == 400
        assert "soil_n" in resp.get_json()["error"]


# ── Notification settings ───────────────────────────────────────


class TestNotificationSettings:
    def test_get_default_empty(self, client):
        resp = client.get("/api/notification-settings", headers=_headers(client))
        assert resp.status_code == 200
        assert resp.get_json()["preferences"] == {}

    def test_save_and_read(self, client):
        headers = _headers(client)
        saved = client.post(
            "/api/notification-settings",
            json={
                "email": "a@b.com",
                "phone": "+905551112233",
                "locale": "en",
                "enabled_channels": ["email", "sms"],
            },
            headers=headers,
        )
        assert saved.status_code == 200
        assert saved.get_json()["success"] is True
        prefs = client.get("/api/notification-settings", headers=headers).get_json()[
            "preferences"
        ]
        assert prefs["email"] == "a@b.com"
        assert prefs["locale"] == "en"
        assert prefs["enabled_channels"] == ["email", "sms"]

    def test_invalid_locale(self, client):
        resp = client.post(
            "/api/notification-settings",
            json={"locale": "de"},
            headers=_headers(client),
        )
        assert resp.status_code == 400
        assert "dil" in resp.get_json()["error"]

    def test_invalid_channels(self, client):
        resp = client.post(
            "/api/notification-settings",
            json={"enabled_channels": "email"},
            headers=_headers(client),
        )
        assert resp.status_code == 400
        assert "liste" in resp.get_json()["error"]

    def test_test_email_requires_address(self, client):
        resp = client.post(
            "/api/notification-settings/test-email", json={}, headers=_headers(client)
        )
        assert resp.status_code == 400

    def test_test_email_success_and_failure(self, client, monkeypatch):
        headers = _headers(client)
        monkeypatch.setattr(
            notification_settings,
            "send_email",
            lambda **kwargs: {"success": True, "channel": "email"},
        )
        ok = client.post(
            "/api/notification-settings/test-email",
            json={"to_email": "a@b.com"},
            headers=headers,
        )
        assert ok.status_code == 200
        assert ok.get_json()["success"] is True

        monkeypatch.setattr(
            notification_settings,
            "send_email",
            lambda **kwargs: {"success": False, "error": "smtp"},
        )
        bad = client.post(
            "/api/notification-settings/test-email",
            json={"to_email": "a@b.com"},
            headers=headers,
        )
        assert bad.status_code == 500

    def test_test_sms(self, client):
        headers = _headers(client)
        missing = client.post(
            "/api/notification-settings/test-sms", json={}, headers=headers
        )
        assert missing.status_code == 400
        ok = client.post(
            "/api/notification-settings/test-sms",
            json={"to_phone": "+905551112233"},
            headers=headers,
        )
        assert ok.status_code == 200
        assert ok.get_json()["channel"] == "sms"


# ── Sensor simulator ────────────────────────────────────────────


@pytest.fixture
def admin_headers(client, mongodb):
    token, email = register_and_login_email(client)
    mongodb.users.update_one({"email": email}, {"$set": {"role": "admin"}})
    return auth_headers(token)


@pytest.fixture(autouse=True)
def _reset_simulator_state():
    yield
    sensor_simulator._simulator_state.update(
        {
            "running": False,
            "thread": None,
            "device_id": "sim-device-001",
            "interval_seconds": 5,
            "started_at": None,
            "readings_sent": 0,
            "alerts_sent": 0,
        }
    )


class TestSensorSimulator:
    def test_status(self, client, admin_headers):
        resp = client.get("/api/simulator/status", headers=admin_headers)
        assert resp.status_code == 200
        assert resp.get_json()["running"] is False

    def test_start_stop(self, client, admin_headers, monkeypatch):
        monkeypatch.setattr(sensor_simulator, "_simulation_loop", lambda: None)
        started = client.post(
            "/api/simulator/start",
            json={"device_id": "dev-x", "interval_seconds": "abc"},
            headers=admin_headers,
        )
        assert started.status_code == 201
        assert started.get_json()["interval_seconds"] == 5

        stopped = client.post("/api/simulator/stop", headers=admin_headers)
        assert stopped.status_code == 200
        assert stopped.get_json()["message"] == "Simulator durduruldu"

        stopped_again = client.post("/api/simulator/stop", headers=admin_headers)
        assert stopped_again.get_json()["message"] == "Simulator zaten durdurulmus"

    def test_already_running(self, client, admin_headers):
        sensor_simulator._simulator_state.update(running=True, thread=None)
        resp = client.post("/api/simulator/start", headers=admin_headers)
        assert resp.status_code == 200
        assert resp.get_json()["message"] == "Simulator zaten calisiyor"

    def test_interval_is_clamped(self, client, admin_headers, monkeypatch):
        monkeypatch.setattr(sensor_simulator, "_simulation_loop", lambda: None)
        resp = client.post(
            "/api/simulator/start",
            json={"interval_seconds": 999},
            headers=admin_headers,
        )
        assert resp.get_json()["interval_seconds"] == 60
        client.post("/api/simulator/stop", headers=admin_headers)

    def test_trigger_alert(self, client, admin_headers, monkeypatch, mongodb):
        sent = {}
        monkeypatch.setattr(
            sensor_simulator,
            "broadcast_alert",
            lambda device_id, payload: sent.update(payload),
        )
        resp = client.post(
            "/api/simulator/trigger-alert",
            json={"device_id": "dev-y", "severity": "critical"},
            headers=admin_headers,
        )
        assert resp.status_code == 201
        assert resp.get_json()["alert"]["device_id"] == "dev-y"
        assert sent["severity"] == "critical"
        assert mongodb.critical_events.count_documents({}) == 1

    def test_trigger_alert_db_error_is_swallowed(
        self, client, admin_headers, monkeypatch
    ):
        monkeypatch.setattr(
            sensor_simulator, "broadcast_alert", lambda device_id, payload: None
        )
        monkeypatch.setattr(
            sensor_simulator,
            "db",
            SimpleNamespace(critical_events=_RaisingCollection()),
        )
        resp = client.post(
            "/api/simulator/trigger-alert", json={}, headers=admin_headers
        )
        assert resp.status_code == 201
        assert resp.get_json()["message"] == "Test alarmi tetiklendi"

    def test_stop_joins_live_thread(self, client, admin_headers):
        sensor_simulator._simulator_state.update(
            running=True,
            thread=SimpleNamespace(
                is_alive=lambda: True, join=lambda timeout=None: None
            ),
        )
        resp = client.post("/api/simulator/stop", headers=admin_headers)
        assert resp.status_code == 200
        assert resp.get_json()["message"] == "Simulator durduruldu"

    def test_generate_reading_anomaly_branches(self, monkeypatch):
        monkeypatch.setattr(
            sensor_simulator.random, "uniform", lambda low, high: (low + high) / 2
        )
        monkeypatch.setattr(sensor_simulator.random, "random", lambda: 0.05)
        anomalies = ["moisture", "temperature", "ph"]
        monkeypatch.setattr(
            sensor_simulator.random, "choice", lambda seq: anomalies.pop(0)
        )
        moisture = sensor_simulator._generate_reading()
        assert 5 <= moisture["soil_moisture"] <= 25
        temperature = sensor_simulator._generate_reading()
        assert 35 <= temperature["temperature"] <= 45
        ph = sensor_simulator._generate_reading()
        assert 4.0 <= ph["ph"] <= 5.0

    def test_simulation_loop_single_iteration(self, monkeypatch):
        inserted = []

        class _Collection:
            def insert_one(self, doc):
                inserted.append(doc)

        monkeypatch.setattr(
            sensor_simulator,
            "db",
            SimpleNamespace(
                sensor_readings=_Collection(), critical_events=_Collection()
            ),
        )
        monkeypatch.setattr(
            sensor_simulator, "broadcast_sensor_data", lambda **kwargs: None
        )
        monkeypatch.setattr(
            sensor_simulator, "broadcast_alert", lambda device_id, payload: None
        )
        monkeypatch.setattr(sensor_simulator.random, "random", lambda: 0.01)
        monkeypatch.setattr(
            sensor_simulator,
            "time",
            SimpleNamespace(
                sleep=lambda seconds: sensor_simulator._simulator_state.update(
                    running=False
                )
            ),
        )
        sensor_simulator._simulator_state.update(
            running=True, readings_sent=0, alerts_sent=0
        )
        sensor_simulator._simulation_loop()
        assert sensor_simulator._simulator_state["readings_sent"] == 1
        assert sensor_simulator._simulator_state["alerts_sent"] == 1
        assert len(inserted) == 2

    def test_simulation_loop_db_errors_are_swallowed(self, monkeypatch):
        monkeypatch.setattr(
            sensor_simulator,
            "db",
            SimpleNamespace(
                sensor_readings=_RaisingCollection(),
                critical_events=_RaisingCollection(),
            ),
        )
        monkeypatch.setattr(
            sensor_simulator, "broadcast_sensor_data", lambda **kwargs: None
        )
        monkeypatch.setattr(
            sensor_simulator, "broadcast_alert", lambda device_id, payload: None
        )
        monkeypatch.setattr(sensor_simulator.random, "random", lambda: 0.01)
        monkeypatch.setattr(
            sensor_simulator,
            "time",
            SimpleNamespace(
                sleep=lambda seconds: sensor_simulator._simulator_state.update(
                    running=False
                )
            ),
        )
        sensor_simulator._simulator_state.update(
            running=True, readings_sent=0, alerts_sent=0
        )
        sensor_simulator._simulation_loop()
        assert sensor_simulator._simulator_state["readings_sent"] == 1
        assert sensor_simulator._simulator_state["alerts_sent"] == 1

    def test_production_disabled(self, app, client, admin_headers, monkeypatch):
        monkeypatch.setitem(app.config, "FLASK_ENV", "production")
        resp = client.post("/api/simulator/start", headers=admin_headers)
        assert resp.status_code == 403
