"""``app/ml/predictor.py`` + ``app/ml/routes.py`` testleri.

``CropPredictor`` kural tabanli verim/hastalik/sulama tahmincisi;``/api/ml/*``
endpoint'leri bu sinifi kullanir. Birlestirilmis hava+toprak verisi sozlesmesi
burada dogrulanir.
"""

from app.ml.predictor import CropPredictor


# ---------------------------------------------------------------------------
# predict_yield
# ---------------------------------------------------------------------------
class TestPredictYield:
    def test_unknown_crop_returns_error(self, app):
        result = CropPredictor.predict_yield(
            "kaktüs", {"temperature": 20, "humidity": 50, "soil_moisture": 50}
        )
        assert result == {"error": "Bilinmeyen urun: kaktüs"}

    def test_crop_name_is_normalised(self, app):
        normal = CropPredictor.predict_yield(
            "Mısır", {"temperature": 20, "humidity": 60, "soil_moisture": 50}
        )
        assert "error" not in normal
        assert normal["crop"] == "Mısır"

    def test_normalise_crop_handles_turkish_characters(self, app):
        assert CropPredictor.normalise_crop("Mısır") == "misir"
        assert CropPredictor.normalise_crop("MISIR") == "misir"
        assert CropPredictor.normalise_crop("Sarımsak Uzumu") == "sarimsak_uzumu"
        assert CropPredictor.normalise_crop("ÇİLEK") == "cilek"
        assert CropPredictor.normalise_crop(None) == ""

    def test_optimal_conditions_score_100(self, app):
        result = CropPredictor.predict_yield(
            "misir", {"temperature": 25, "humidity": 65, "soil_moisture": 60}
        )

        assert result["health_score"] == 100
        assert result["status"] == "iyi"
        assert result["issues"] == []
        assert "optimal" in result["recommendation"].lower()
        assert result["current_conditions"] == {
            "temperature": 25,
            "humidity": 65,
            "soil_moisture": 60,
        }
        assert result["optimal_conditions"]["temp_min"] == 15

    def test_missing_sensor_data_defaults_to_zero(self, app):
        result = CropPredictor.predict_yield("misir", {})

        assert result["health_score"] == 40  # 100 - 20 sicaklik - 15 nem - 25 toprak
        assert result["status"] == "zayif"
        assert len(result["issues"]) == 3

    def test_high_temperature_penalised(self, app):
        result = CropPredictor.predict_yield(
            "misir", {"temperature": 40, "humidity": 65, "soil_moisture": 60}
        )
        assert any("cok yuksek" in issue for issue in result["issues"])
        assert result["health_score"] == 80

    def test_low_humidity_penalised(self, app):
        result = CropPredictor.predict_yield(
            "misir", {"temperature": 25, "humidity": 10, "soil_moisture": 60}
        )
        assert any("Nem cok dusuk" in issue for issue in result["issues"])
        assert result["health_score"] == 85

    def test_high_humidity_penalised(self, app):
        result = CropPredictor.predict_yield(
            "bugday", {"temperature": 20, "humidity": 90, "soil_moisture": 60}
        )
        assert any("Nem cok yuksek" in issue for issue in result["issues"])
        assert result["health_score"] == 85

    def test_low_soil_moisture_penalised(self, app):
        result = CropPredictor.predict_yield(
            "misir", {"temperature": 25, "humidity": 65, "soil_moisture": 5}
        )
        assert any("Toprak nemi cok dusuk" in issue for issue in result["issues"])
        assert result["health_score"] == 75

    def test_medium_band_is_orta(self, app):
        # 100 - 15 (nem) - 25 (toprak) = 60 -> "orta"
        result = CropPredictor.predict_yield(
            "misir", {"temperature": 25, "humidity": 10, "soil_moisture": 10}
        )
        assert result["health_score"] == 60
        assert result["status"] == "orta"
        assert "iyilestirmeler" in result["recommendation"]

    def test_critical_band(self, app):
        result = CropPredictor.predict_yield(
            "misir", {"temperature": 45, "humidity": 5, "soil_moisture": 0}
        )
        assert result["health_score"] == 40
        assert result["status"] == "zayif"

    def test_score_never_negative(self, app):
        result = CropPredictor.predict_yield("misir", {})
        assert result["health_score"] >= 0


# ---------------------------------------------------------------------------
# detect_disease_risk
# ---------------------------------------------------------------------------
class TestDetectDiseaseRisk:
    def test_no_risk_is_dusuk(self, app):
        result = CropPredictor.detect_disease_risk(
            {"temperature": 20, "humidity": 50}, "misir"
        )
        assert result["risk_score"] == 0
        assert result["risk_level"] == "dusuk"
        assert result["risks"] == []
        assert "normal bakim" in result["recommended_action"]

    def test_high_humidity_and_warm_temp_adds_fungal_risk(self, app):
        result = CropPredictor.detect_disease_risk(
            {"temperature": 25, "humidity": 90}, "misir"
        )
        assert result["risk_score"] == 40
        assert result["risk_level"] == "orta"
        assert any("Mantar hastaligi" in r for r in result["risks"])

    def test_long_leaf_wetness_adds_risk(self, app):
        result = CropPredictor.detect_disease_risk(
            {"temperature": 20, "humidity": 50, "leaf_wetness": 8}, "bugday"
        )
        assert result["risk_score"] == 30
        assert any("Yaprak islakligi" in r for r in result["risks"])

    def test_temperature_stress_adds_risk(self, app):
        cold = CropPredictor.detect_disease_risk(
            {"temperature": 2, "humidity": 50}, "bugday"
        )
        hot = CropPredictor.detect_disease_risk(
            {"temperature": 45, "humidity": 50}, "bugday"
        )
        assert cold["risk_score"] == 20
        assert hot["risk_score"] == 20
        assert any("Sicaklik stresi" in r for r in cold["risks"])

    def test_combined_risks_are_yuksek(self, app):
        result = CropPredictor.detect_disease_risk(
            {"temperature": 25, "humidity": 90, "leaf_wetness": 9}, "domates"
        )
        assert result["risk_score"] == 70
        assert result["risk_level"] == "yuksek"
        assert "Ilaclama" in result["recommended_action"]
        assert len(result["risks"]) == 2

    def test_score_is_capped_at_100(self, app):
        result = CropPredictor.detect_disease_risk(
            {"temperature": 45, "humidity": 95, "leaf_wetness": 10}, "domates"
        )
        assert result["risk_score"] == 90  # 40 + 30 + 20
        assert result["risk_score"] <= 100


# ---------------------------------------------------------------------------
# irrigation_recommendation
# ---------------------------------------------------------------------------
class TestIrrigationRecommendation:
    def test_critical_moisture_needs_30_minutes(self, app):
        # misir soil_moisture_min = 40 -> kritik esik 20
        result = CropPredictor.irrigation_recommendation(
            {"soil_moisture": 10, "temperature": 25}, "misir"
        )
        assert result["should_irrigate"] is True
        assert result["duration_minutes"] == 30
        assert result["reason"] == "Toprak nemi kritik seviyede!"
        assert result["current_soil_moisture"] == 10
        assert result["target_soil_moisture"] == 50

    def test_low_moisture_needs_15_minutes(self, app):
        result = CropPredictor.irrigation_recommendation(
            {"soil_moisture": 30, "temperature": 25}, "misir"
        )
        assert result["should_irrigate"] is True
        assert result["duration_minutes"] == 15
        assert result["reason"] == "Toprak nemi dusuk, sulama onerilir."

    def test_rain_forecast_postpones_irrigation(self, app):
        result = CropPredictor.irrigation_recommendation(
            {"soil_moisture": 45, "temperature": 25}, "misir", forecast_rain=True
        )
        assert result["should_irrigate"] is False
        assert result["duration_minutes"] == 0
        assert result["reason"] == "Yagis bekleniyor, sulama ertelenebilir."

    def test_hot_dry_conditions_need_extra_water(self, app):
        # nem 45 >= 40, yagis yok, sicaklik 36 ve nem < 48 (40*1.2)
        result = CropPredictor.irrigation_recommendation(
            {"soil_moisture": 45, "temperature": 36}, "misir"
        )
        assert result["should_irrigate"] is True
        assert result["duration_minutes"] == 10
        assert result["reason"] == "Yuksek sicaklik, ek sulama gerekli."

    def test_no_irrigation_needed(self, app):
        result = CropPredictor.irrigation_recommendation(
            {"soil_moisture": 60, "temperature": 25}, "misir"
        )
        assert result["should_irrigate"] is False
        assert result["reason"] == "Toprak nemi yeterli, sulama gerekli degil."

    def test_unknown_crop_uses_default_threshold(self, app):
        result = CropPredictor.irrigation_recommendation(
            {"soil_moisture": 30, "temperature": 25}, "kaktüs"
        )
        assert result["target_soil_moisture"] == 50  # default 40 + 10
        assert result["should_irrigate"] is True


# ---------------------------------------------------------------------------
# /api/ml/* endpoint'leri
# ---------------------------------------------------------------------------
class TestMlRoutes:
    def test_health_endpoint(self, client):
        resp = client.get("/api/ml/health")
        assert resp.status_code == 200
        data = resp.get_json()["data"]
        assert "misir" in data["supported_crops"]
        assert "temperature" in data["anomaly_detector"]["tracked_sensor_types"]
        assert data["anomaly_detector"]["threshold_count"] > 0

    def test_yield_prediction_with_merged_sensor_data(self, client):
        resp = client.post(
            "/api/ml/predict/yield",
            json={
                "crop_name": "misir",
                "weather_data": {"temperature": 25, "humidity": 65},
                "soil_data": {"soil_moisture": 60},
            },
        )
        assert resp.status_code == 200
        body = resp.get_json()
        assert body["success"] is True
        assert body["data"]["health_score"] == 100
        assert body["data"]["crop"] == "misir"

    def test_yield_prediction_accepts_crop_type_alias(self, client):
        resp = client.post(
            "/api/ml/predict/yield",
            json={"crop_type": "bugday", "weather_data": {}, "soil_data": {}},
        )
        assert resp.status_code == 200
        assert resp.get_json()["data"]["crop"] == "bugday"

    def test_yield_prediction_requires_crop_name(self, client):
        resp = client.post("/api/ml/predict/yield", json={})
        assert resp.status_code == 400
        assert resp.get_json()["success"] is False

    def test_yield_prediction_rejects_non_dict_payloads(self, client):
        resp = client.post(
            "/api/ml/predict/yield",
            json={"crop_name": "misir", "weather_data": "sicak", "soil_data": {}},
        )
        assert resp.status_code == 400
        assert "nesne (dict) olmalı" in resp.get_json()["error"]

    def test_yield_prediction_unknown_crop_is_404(self, client):
        resp = client.post("/api/ml/predict/yield", json={"crop_name": "kaktüs"})
        assert resp.status_code == 404
        assert "Bilinmeyen urun" in resp.get_json()["error"]

    def test_yield_prediction_handles_empty_body(self, client):
        resp = client.post(
            "/api/ml/predict/yield", data="bozuk", content_type="application/json"
        )
        assert resp.status_code == 400

    def test_irrigation_optimization_requires_fields(self, client):
        resp = client.post("/api/ml/optimize/irrigation", json={"crop_name": "misir"})
        assert resp.status_code == 400

    def test_irrigation_optimization_without_devices_is_404(self, client):
        resp = client.post(
            "/api/ml/optimize/irrigation",
            json={"field_id": "yok-boyle-tarla", "crop_name": "misir"},
        )
        assert resp.status_code == 404
        assert resp.get_json()["success"] is False

    def test_irrigation_optimization_with_sensor_data(self, client):
        """Cihaz + sensör verisi varken tarla bazlı tavsiye üretilir."""
        from datetime import UTC
        from datetime import datetime

        from app.database import db

        now = datetime.now(UTC).replace(tzinfo=None)
        db.devices.insert_one({"device_id": "dev-1", "field_id": "field-1"})
        # Gerçek üretim şeması: geniş satır + `metadata.device_id`
        # (iot/routes.py:204-212). Ölü `sensor_data` taklidi kullanılırsa
        # uç boş veri görüp varsayılan karara düşüyordu (9.20/P0-8).
        db.sensor_readings.insert_many(
            [
                {
                    "timestamp": now,
                    "metadata": {"device_id": "dev-1", "user_id": "u1"},
                    "temperature": 30.0,
                    "humidity": None,
                    "soil_moisture": 20.0,
                    "light": None,
                }
            ]
        )

        resp = client.post(
            "/api/ml/optimize/irrigation",
            json={"field_id": "field-1", "crop_name": "misir"},
        )
        assert resp.status_code == 200
        data = resp.get_json()["data"]
        assert data["action"] == "sulama_gerekli"
        assert data["suggested_duration_minutes"] > 0
        assert data["field_id"] == "field-1"

    def test_anomaly_check_requires_fields(self, client):
        resp = client.post("/api/ml/anomaly/check", json={"device_id": "d1"})
        assert resp.status_code == 400

    def test_anomaly_check_rejects_non_numeric_value(self, client):
        resp = client.post(
            "/api/ml/anomaly/check",
            json={"device_id": "d1", "sensor_type": "temperature", "value": "sicak"},
        )
        assert resp.status_code == 400
        assert "sayısal" in resp.get_json()["error"]

    def test_anomaly_check_flags_out_of_range_value(self, client):
        resp = client.post(
            "/api/ml/anomaly/check",
            json={"device_id": "d1", "sensor_type": "temperature", "value": 999},
        )
        assert resp.status_code == 200
        data = resp.get_json()["data"]
        assert data["anomaly"] is True
        assert data["severity"] == "critical"

        from app.database import db

        assert db.anomalies.count_documents({"device_id": "d1"}) == 1

    def test_anomaly_check_normal_value_not_recorded(self, client):
        resp = client.post(
            "/api/ml/anomaly/check",
            json={"device_id": "d2", "sensor_type": "humidity", "value": 55},
        )
        assert resp.status_code == 200
        assert resp.get_json()["data"]["anomaly"] is False

        from app.database import db

        assert db.anomalies.count_documents({"device_id": "d2"}) == 0

    def test_anomaly_history_lists_and_filters(self, client):
        client.post(
            "/api/ml/anomaly/check",
            json={"device_id": "d3", "sensor_type": "ph", "value": 99},
        )

        resp = client.get("/api/ml/anomaly/history")
        assert resp.status_code == 200
        assert resp.get_json()["data"]["count"] >= 1

        filtered = client.get("/api/ml/anomaly/history?device_id=d3&limit=5")
        assert filtered.status_code == 200
        assert filtered.get_json()["data"]["count"] == 1

        bad_limit = client.get("/api/ml/anomaly/history?limit=abc")
        assert bad_limit.status_code == 200
