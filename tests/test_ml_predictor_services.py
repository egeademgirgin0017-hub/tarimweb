"""``app/services/ml_predictor.py`` testleri.

Dashboard endpoint'lerinin (``app/api/dashboard.py``) kullandığı canlı servis
katmanı: verim tahmini, hastalık riski ve sulama optimizasyonu.

Gerçek Mongo (``tarim_web_test``) üzerinden akışlar + saf hesaplama dalları.
"""

from datetime import UTC
from datetime import datetime
from datetime import timedelta

from app.database import db
from app.services import ml_predictor
from app.services.ml_predictor import CropYieldPredictor
from app.services.ml_predictor import DiseaseDetector
from app.services.ml_predictor import IrrigationOptimizer
from app.services.ml_predictor import _find_field


def _now():
    return datetime.now(UTC).replace(tzinfo=None)


def _add_harvest(
    field_id,
    crop_type="misir",
    year=2024,
    yield_per_hectare=900,
    temperature_avg=22,
    rainfall=60,
):
    db.harvests.insert_one(
        {
            "field_id": field_id,
            "crop_type": crop_type,
            "year": year,
            "yield_per_hectare": yield_per_hectare,
            "temperature_avg": temperature_avg,
            "rainfall": rainfall,
        }
    )


def _add_sensor(field_id, **values):
    doc = {"field_id": field_id, "timestamp": _now()}
    doc.update(values)
    db.sensors.insert_one(doc)
    return doc


def _add_field(name="Test Alan", field_id=None):
    doc = {"name": name, "size_hectares": 12.5}
    if field_id is not None:
        doc["_id"] = field_id
    db.fields.insert_one(doc)
    return doc["_id"]


def _add_weather(field_id, temp_avg=24.0, rainfall=4.0, days_ago=1):
    db.weather_data.insert_one(
        {
            "field_id": field_id,
            "temp_avg": temp_avg,
            "rainfall": rainfall,
            "date": datetime.now(UTC) - timedelta(days=days_ago),
        }
    )


# ---------------------------------------------------------------------------
# _find_field (ObjectId / string toleransı)
# ---------------------------------------------------------------------------
class TestFindField:
    def test_string_id_is_found(self, app):
        _add_field(field_id="field-str-1")
        assert _find_field("field-str-1")["_id"] == "field-str-1"

    def test_object_id_is_found(self, app):
        from bson import ObjectId

        oid = ObjectId()
        _add_field(field_id=oid)
        assert _find_field(str(oid))["_id"] == oid

    def test_missing_field_returns_none(self, app):
        assert _find_field("yok-boyle-alan") is None

    def test_invalid_object_id_string_does_not_raise(self, app):
        assert _find_field("!!!") is None


# ---------------------------------------------------------------------------
# CropYieldPredictor
# ---------------------------------------------------------------------------
class TestPredictYield:
    def test_no_history_returns_empty_prediction(self, app):
        result = CropYieldPredictor.predict_yield("bos-alan", "misir")
        assert result["predicted_yield"] is None
        assert result["confidence"] == 0
        assert "Yeterli geçmiş veri yok" in result["recommendations"][0]

    def test_two_years_uses_heuristic(self, app):
        _add_harvest("alan-2", year=2023, yield_per_hectare=800)
        _add_harvest("alan-2", year=2024, yield_per_hectare=1000)

        result = CropYieldPredictor.predict_yield("alan-2", "misir")

        assert result["field_id"] == "alan-2"
        assert result["crop_type"] == "misir"
        assert result["unit"] == "kg/da"
        assert result["historical_avg"] == 900.0
        assert result["confidence"] == 0.4  # len(historical) < 3

    def test_three_years_uses_sklearn_path(self, app):
        for year, yield_per_hectare in ((2022, 700), (2023, 850), (2024, 990)):
            _add_harvest("alan-3", year=year, yield_per_hectare=yield_per_hectare)

        result = CropYieldPredictor.predict_yield("alan-3", "misir")

        assert result["predicted_yield"] is not None
        assert result["predicted_yield"] >= 0
        assert 0.5 <= result["confidence"] <= 1.0
        assert result["generated_at"]

    def test_sensor_data_drives_recommendations(self, app):
        _add_harvest("alan-4", year=2024, yield_per_hectare=1000)
        _add_sensor("alan-4", soil_moisture=10, temperature=20, humidity=40)

        result = CropYieldPredictor.predict_yield("alan-4", "misir")

        assert any("Toprak nem düşük" in r for r in result["recommendations"])


class TestWeatherForecast:
    def test_field_missing_returns_empty(self, app):
        assert CropYieldPredictor._get_weather_forecast("olmayan-alan") == {}

    def test_field_without_weather_returns_empty(self, app):
        _add_field(field_id="alan-h1")
        assert CropYieldPredictor._get_weather_forecast("alan-h1") == {}

    def test_weather_averages_are_computed(self, app):
        _add_field(field_id="alan-h2")
        _add_weather("alan-h2", temp_avg=20.0, rainfall=3.0, days_ago=1)
        _add_weather("alan-h2", temp_avg=30.0, rainfall=5.0, days_ago=2)

        forecast = CropYieldPredictor._get_weather_forecast("alan-h2")

        assert forecast["avg_temp"] == 25.0
        assert forecast["total_rainfall"] == 8.0
        assert forecast["forecast_days"] == 2

    def test_old_weather_is_ignored(self, app):
        _add_field(field_id="alan-h3")
        _add_weather("alan-h3", days_ago=30)
        assert CropYieldPredictor._get_weather_forecast("alan-h3") == {}


class TestHeuristicPredict:
    def test_without_weather_uses_raw_average(self, app):
        result = CropYieldPredictor._heuristic_predict(
            [{"yield_per_hectare": 1000}], None, {}
        )
        assert result["yield"] == 1000
        assert result["confidence"] == 0.4

    def test_low_rainfall_penalised(self, app):
        result = CropYieldPredictor._heuristic_predict(
            [{"yield_per_hectare": 1000}] * 3,
            None,
            {"avg_temp": 22, "total_rainfall": 10},
        )
        assert result["yield"] == 800.0  # 0.8 yağış faktörü
        assert result["confidence"] == 0.6

    def test_excess_rainfall_penalised(self, app):
        result = CropYieldPredictor._heuristic_predict(
            [{"yield_per_hectare": 1000}] * 3,
            None,
            {"avg_temp": 22, "total_rainfall": 150},
        )
        assert result["yield"] == 900.0  # 0.9 yağış faktörü

    def test_optimal_rainfall_no_penalty(self, app):
        result = CropYieldPredictor._heuristic_predict(
            [{"yield_per_hectare": 1000}], None, {"avg_temp": 22, "total_rainfall": 50}
        )
        assert result["yield"] == 1000.0

    def test_temperature_factor_is_capped(self, app):
        result = CropYieldPredictor._heuristic_predict(
            [{"yield_per_hectare": 1000}], None, {"avg_temp": 60, "total_rainfall": 50}
        )
        assert result["yield"] == 700.0  # max(0.7, ...) tabanı

    def test_empty_history_returns_zero(self, app):
        result = CropYieldPredictor._heuristic_predict([], None, {})
        assert result["yield"] == 0


class TestMlPredict:
    def test_single_sample_uses_flat_confidence(self, app):
        result = CropYieldPredictor._ml_predict([{"yield_per_hectare": 500}], None, {})
        assert result["confidence"] == 0.5
        assert result["unit"] == "kg/da"

    def test_multiple_samples_compute_confidence(self, app):
        historical = [
            {"yield_per_hectare": 800, "temperature_avg": 20, "rainfall": 40},
            {"yield_per_hectare": 900, "temperature_avg": 22, "rainfall": 55},
            {"yield_per_hectare": 1000, "temperature_avg": 24, "rainfall": 60},
        ]
        result = CropYieldPredictor._ml_predict(
            historical, None, {"avg_temp": 23, "total_rainfall": 50}
        )
        assert result["yield"] >= 0
        assert 0.5 <= result["confidence"] <= 1.0
        assert result["historical_avg"] == 900.0


class TestGenerateRecommendations:
    @staticmethod
    def _prediction(yield_value=1000, historical_avg=1000, confidence=0.9):
        return {
            "yield": yield_value,
            "historical_avg": historical_avg,
            "confidence": confidence,
        }

    def test_low_yield_warning(self, app):
        recs = CropYieldPredictor._generate_recommendations(
            self._prediction(500, 1000), None, {}
        )
        assert any("geçmiş ortalamadan düşük" in r for r in recs)

    def test_dry_soil_recommends_irrigation(self, app):
        recs = CropYieldPredictor._generate_recommendations(
            self._prediction(), {"soil_moisture": 10}, {}
        )
        assert any("Sulama önerilir" in r for r in recs)

    def test_wet_soil_warns_about_rot(self, app):
        recs = CropYieldPredictor._generate_recommendations(
            self._prediction(), {"soil_moisture": 95}, {}
        )
        assert any("kök çürümesi" in r for r in recs)

    def test_low_rainfall_warning(self, app):
        recs = CropYieldPredictor._generate_recommendations(
            self._prediction(), None, {"total_rainfall": 2}
        )
        assert any("Yağış düşük" in r for r in recs)

    def test_low_confidence_note(self, app):
        recs = CropYieldPredictor._generate_recommendations(
            self._prediction(confidence=0.2), None, {}
        )
        assert any("Güven düzeyi düşük" in r for r in recs)

    def test_all_good_returns_positive_default(self, app):
        recs = CropYieldPredictor._generate_recommendations(
            self._prediction(), {"soil_moisture": 50}, {"total_rainfall": 40}
        )
        assert recs == ["✅ Koşullar normal. Mevcut planınızı sürdürebilirsiniz."]


# ---------------------------------------------------------------------------
# DiseaseDetector
# ---------------------------------------------------------------------------
class TestDiseaseRisk:
    def test_without_sensor_data(self, app):
        result = DiseaseDetector.check_disease_risk("sensörsüz-alan")
        assert result["risk_level"] == "unknown"
        assert result["diseases"] == []
        assert "bulunamadı" in result["message"]

    def test_extreme_conditions_are_critical(self, app):
        _add_sensor("hastalik-alan", temperature=35, humidity=95, soil_moisture=75)

        result = DiseaseDetector.check_disease_risk("hastalik-alan")

        assert result["risk_level"] == "critical"
        assert result["diseases"]
        assert result["conditions"]["temperature"] == 35
        assert any("Toprak nem yüksek" in p for p in result["precautions"])
        assert result["checked_at"]

    def test_calm_conditions_are_low(self, app):
        _add_sensor("sakin-alan", temperature=10, humidity=30, soil_moisture=40)

        result = DiseaseDetector.check_disease_risk("sakin-alan")

        assert result["risk_level"] == "low"
        assert result["diseases"] == []
        assert result["precautions"] == [
            "✅ Hastalık riski düşük. Mevcut bakımınızı sürdürün."
        ]

    def test_latest_reading_wins(self, app):
        db.sensors.insert_one(
            {
                "field_id": "coklu-alan",
                "timestamp": _now() - timedelta(hours=5),
                "temperature": 10,
                "humidity": 20,
            }
        )
        _add_sensor("coklu-alan", temperature=35, humidity=95)

        result = DiseaseDetector.check_disease_risk("coklu-alan")

        assert result["conditions"]["temperature"] == 35

    def test_missing_sensor_fields_use_defaults(self, app):
        _add_sensor("varsayilan-alan")

        result = DiseaseDetector.check_disease_risk("varsayilan-alan")

        assert result["conditions"]["temperature"] == 25
        assert result["conditions"]["humidity"] == 60
        assert result["conditions"]["soil_moisture"] == 50


class TestPrecautions:
    def test_empty_disease_list(self, app):
        assert DiseaseDetector._get_precautions([], 50) == [
            "✅ Hastalık riski düşük. Mevcut bakımınızı sürdürün."
        ]

    def test_fungal_disease_precautions(self, app):
        precautions = DiseaseDetector._get_precautions(
            [{"name": "Yaprak yanığı (Early Blight)"}], 50
        )
        assert any("Mantar hastalığı" in p for p in precautions)
        assert any("fungisit" in p for p in precautions)

    def test_fusarium_precaution(self, app):
        precautions = DiseaseDetector._get_precautions(
            [{"name": "Fusarium solgunluğu"}], 50
        )
        assert any("Fusarium" in p for p in precautions)

    def test_high_soil_moisture_precaution(self, app):
        precautions = DiseaseDetector._get_precautions(
            [{"name": "Kuruluğa dayanıklı stres"}], 90
        )
        assert any("Toprak nem yüksek" in p for p in precautions)
        assert any("Düzenli bitki kontrolü" in p for p in precautions)


# ---------------------------------------------------------------------------
# IrrigationOptimizer
# ---------------------------------------------------------------------------
class _FixedDatetime(datetime):
    """``datetime.now`` saatini sabitleyerek optimal_time dallarını test eder."""

    _hour = 6

    @classmethod
    def now(cls, tz=None):
        return cls(2026, 6, 1, cls._hour, 30, tzinfo=tz)


class TestOptimizeSchedule:
    def test_unknown_field(self, app):
        assert IrrigationOptimizer.optimize_schedule("olmayan-alan") == {
            "error": "Alan bulunamadı"
        }

    def test_field_without_sensor(self, app):
        _add_field(field_id="kuru-alan")

        result = IrrigationOptimizer.optimize_schedule("kuru-alan")

        assert result["recommendation"] == "no_data"
        assert "Sensör verisi yok" in result["message"]

    def test_critical_moisture(self, app):
        _add_field(field_id="kritik-alan")
        _add_sensor("kritik-alan", soil_moisture=20, temperature=25)

        result = IrrigationOptimizer.optimize_schedule("kritik-alan")

        assert result["should_irrigate"] is True
        assert result["urgency"] == "critical"
        assert result["recommended_duration_minutes"] == 30
        assert result["reason"] == "Toprak nem kritik seviyede"

    def test_hot_and_dry(self, app):
        _add_field(field_id="sicak-alan")
        _add_sensor("sicak-alan", soil_moisture=35, temperature=35)

        result = IrrigationOptimizer.optimize_schedule("sicak-alan")

        assert result["should_irrigate"] is True
        assert result["urgency"] == "medium"
        assert result["recommended_duration_minutes"] == 20
        assert result["reason"] == "Toprak nem düşük ve sıcaklık yüksek"

    def test_dry_without_rain_expected(self, app):
        _add_field(field_id="yagissiz-alan")
        _add_sensor("yagissiz-alan", soil_moisture=45, temperature=24)

        result = IrrigationOptimizer.optimize_schedule("yagissiz-alan")

        assert result["should_irrigate"] is True
        assert result["urgency"] == "low"
        assert result["recommended_duration_minutes"] == 15
        assert result["reason"] == "Toprak nem düşük ve yağış beklenmiyor"

    def test_no_irrigation_needed(self, app):
        _add_field(field_id="nemli-alan")
        _add_sensor("nemli-alan", soil_moisture=65, temperature=22)

        result = IrrigationOptimizer.optimize_schedule("nemli-alan")

        assert result["should_irrigate"] is False
        assert result["recommended_duration_minutes"] == 0
        assert result["reason"] == "Sulama gerekli değil"
        assert result["current_conditions"]["soil_moisture"] == 65
        assert result["generated_at"]

    def test_missing_sensor_fields_use_defaults(self, app):
        _add_field(field_id="eksik-alan")
        _add_sensor("eksik-alan")  # soil_moisture/temperature yok

        result = IrrigationOptimizer.optimize_schedule("eksik-alan")

        assert result["current_conditions"]["soil_moisture"] == 50
        assert result["current_conditions"]["temperature"] == 25
        assert result["should_irrigate"] is False

    def test_rain_expected_blocks_low_urgency_irrigation(self, app):
        _add_field(field_id="yagisli-alan")
        _add_weather("yagisli-alan", rainfall=20.0)
        _add_sensor("yagisli-alan", soil_moisture=45, temperature=24)

        result = IrrigationOptimizer.optimize_schedule("yagisli-alan")

        assert result["should_irrigate"] is False
        assert result["current_conditions"]["weather_forecast_rain"] == 20.0


class TestOptimalTime:
    def _schedule_at(self, monkeypatch, hour):
        monkeypatch.setattr(ml_predictor, "datetime", _FixedDatetime)
        _FixedDatetime._hour = hour
        _add_field(field_id=f"saat-alan-{hour}")
        _add_sensor(f"saat-alan-{hour}", soil_moisture=20, temperature=25)
        return IrrigationOptimizer.optimize_schedule(f"saat-alan-{hour}")

    def test_early_morning_is_immediate(self, app, monkeypatch):
        result = self._schedule_at(monkeypatch, 6)
        assert result["optimal_time"] == "Şu an (sabak veya akşam)"

    def test_evening_is_immediate(self, app, monkeypatch):
        result = self._schedule_at(monkeypatch, 20)
        assert result["optimal_time"] == "Şu an (sabak veya akşam)"

    def test_midday_is_postponed(self, app, monkeypatch):
        result = self._schedule_at(monkeypatch, 13)
        assert "ertelenmeli" in result["optimal_time"]

    def test_night_defers_to_early_morning(self, app, monkeypatch):
        result = self._schedule_at(monkeypatch, 2)
        assert result["optimal_time"] == "Sabah erken saatler"
