"""app/services/ml_service.py — verim/hastalık/sulama tahmin servisi testleri.

Saf (DB'siz) etki fonksiyonları + gerçek Mongo üzerinden aggregate akışları.
"""

from datetime import UTC
from datetime import datetime

from app.database import db
from app.services.ml_service import DiseaseRiskAnalyzer
from app.services.ml_service import IrrigationOptimizer
from app.services.ml_service import YieldPredictor


def _now():
    return datetime.now(UTC).replace(tzinfo=None)


def _add_device(field_id, device_id="dev-1"):
    db.devices.insert_one(
        {
            "field_id": field_id,
            "device_id": device_id,
            "user_id": "u1",
            "device_name": "Test Sensör",
            "status": "online",
            "created_at": _now(),
        }
    )
    return device_id


def _add_reading(device_id, sensor_type, value, valid=True):
    """Üretim şemasına uygun okuma yazar (iot/routes.py:204-212).

    Ölü `sensor_data` + `sensor_type`/`value`/`valid` taklidi yerine gerçek
    geniş (wide) satır ve `metadata.device_id` kullanılıyor; aksi halde
    testler ölü şemayı doğrulayıp üretimdeki P0-8 boşluğunu gizliyordu.
    """
    doc = {
        "timestamp": _now(),
        "metadata": {"device_id": device_id, "user_id": "u1"},
        "temperature": None,
        "humidity": None,
        "soil_moisture": None,
        "light": None,
        "ph": None,
    }
    doc[sensor_type] = value
    db.sensor_readings.insert_one(doc)


# ---------------------------------------------------------------------------
# Saf etki fonksiyonları (DB gerekmez)
# ---------------------------------------------------------------------------
class TestBaseYield:
    def test_known_crop(self):
        assert YieldPredictor._get_base_yield("buğday") == 4.5
        assert YieldPredictor._get_base_yield("domates") == 60.0

    def test_case_insensitive(self):
        assert YieldPredictor._get_base_yield("BUĞDAY") == 4.5

    def test_unknown_crop_uses_default(self):
        assert YieldPredictor._get_base_yield("kaktüs") == 5.0


class TestMoistureImpact:
    def test_optimal_returns_one(self):
        assert YieldPredictor._moisture_impact(50, "buğday") == 1.0

    def test_below_optimal_penalised(self):
        assert YieldPredictor._moisture_impact(10, "buğday") < 1.0

    def test_zero_moisture_returns_minimum_formula(self):
        # 0.7 + (0/40)*0.3 = 0.7 ; 0.5 tabani yalnizca negatif nemde devreye girer
        assert YieldPredictor._moisture_impact(0, "buğday") == 0.7

    def test_above_optimal_penalised(self):
        from app.services.ml_service import YieldPredictor

        # Optimum nem 45; 200 (fiziksel olarak imkânsız) cezalandırılmalı
        # ve etki 0..1 aralığında kalmalı.
        etki = YieldPredictor._moisture_impact(200, "buğday")
        assert 0.0 <= etki <= 1.0, f"etki aralık dışı: {etki}"
        assert etki < 1.0, "aşırı nem optimum (1.0) almamalı"
        assert (
            YieldPredictor._moisture_impact(45, "buğday") == 1.0
        ), "optimum nem tam etki almalı"

    def test_unknown_crop_uses_default_range(self):
        assert YieldPredictor._moisture_impact(55, "kaktüs") == 1.0


class TestTemperatureImpact:
    def test_optimal_returns_one(self):
        assert YieldPredictor._temperature_impact(20, "buğday") == 1.0

    def test_cold_penalised(self):
        # 0.8 + (0/15)*0.2 = 0.8
        assert YieldPredictor._temperature_impact(0, "buğday") == 0.8

    def test_hot_penalised(self):
        from app.services.ml_service import YieldPredictor

        etki = YieldPredictor._temperature_impact(200, "buğday")
        assert 0.0 <= etki <= 1.0, f"etki aralık dışı: {etki}"
        assert etki < 1.0, "aşırı sıcaklık optimum almamalı"
        assert (
            YieldPredictor._temperature_impact(20, "buğday") == 1.0
        ), "optimum sıcaklık tam etki almalı"


class TestPhImpact:
    def test_optimal_returns_one(self):
        assert YieldPredictor._ph_impact(6.5, "buğday") == 1.0

    def test_acidic_penalised(self):
        assert YieldPredictor._ph_impact(1.0, "buğday") < 1.0

    def test_alkaline_penalised(self):
        assert YieldPredictor._ph_impact(14.0, "buğday") == 0.6


# ---------------------------------------------------------------------------
# Verim tahmini
# ---------------------------------------------------------------------------
class TestPredictYield:
    def test_with_explicit_sensor_data(self, app):
        result = YieldPredictor.predict_yield(
            "field-1",
            "buğday",
            sensor_data={"soil_moisture": 50, "temperature": 20, "ph": 6.5},
        )
        assert result["crop_type"] == "buğday"
        assert result["predicted_yield_tons_per_hectare"] == 4.5
        assert result["confidence"] == 0.75
        assert result["range"]["low"] < result["range"]["high"]
        assert result["factors"]["soil_moisture"] == 1.0

    def test_without_devices_uses_defaults(self, app):
        result = YieldPredictor.predict_yield("bos-field", "mısır")
        assert result["sensor_data_used"] == {}
        assert result["predicted_yield_tons_per_hectare"] == 10.0

    def test_weekly_averages_are_used(self, app):
        device_id = _add_device("field-2")
        _add_reading(device_id, "soil_moisture", 40)
        _add_reading(device_id, "soil_moisture", 60)
        _add_reading(device_id, "temperature", 20)

        averages = YieldPredictor._get_weekly_averages("field-2")
        assert averages["soil_moisture"] == 50.0
        assert averages["temperature"] == 20.0

        result = YieldPredictor.predict_yield("field-2", "buğday")
        assert result["sensor_data_used"]["soil_moisture"] == 50.0

    def test_null_measurements_are_excluded_from_averages(self, app):
        """Geniş satırda ölçülmeyen alan null'dur; ortalamaya girmemeli.

        Eski `valid: False` bayrağı hiçbir yazıcıda üretilmediği için bu
        filtre kaldırıldı; null alanlar Mongo $avg tarafından zaten atlanır.
        """
        device_id = _add_device("field-3")
        _add_reading(device_id, "soil_moisture", None)
        assert YieldPredictor._get_weekly_averages("field-3") == {}


# ---------------------------------------------------------------------------
# Hastalık riski analizi
# ---------------------------------------------------------------------------
class TestDiseaseRiskAnalyzer:
    def test_without_devices_returns_error(self, app):
        assert DiseaseRiskAnalyzer.analyze_risk("yok", "buğday") == {
            "error": "Cihaz verisi yok"
        }

    def test_high_humidity_and_temp_yields_high_fungal_risk(self, app):
        device_id = _add_device("field-4")
        _add_reading(device_id, "humidity", 85)
        _add_reading(device_id, "temperature", 25)

        result = DiseaseRiskAnalyzer.analyze_risk("field-4", "buğday")
        assert result["risk_score"] == 100.0
        assert result["risk_level"] == "yüksek"
        assert any(
            r["disease"] == "mantar" and r["risk_level"] == "yüksek"
            for r in result["risks"]
        )

    def test_moderate_conditions_give_medium_risk(self, app):
        device_id = _add_device("field-5")
        _add_reading(device_id, "humidity", 75)
        _add_reading(device_id, "temperature", 18)

        result = DiseaseRiskAnalyzer.analyze_risk("field-5", "buğday")
        assert any(r["risk_level"] == "orta" for r in result["risks"])

    def test_ph_anomaly_and_overwatering_detected(self, app):
        device_id = _add_device("field-6")
        _add_reading(device_id, "ph", 4.0)
        _add_reading(device_id, "soil_moisture", 95)

        result = DiseaseRiskAnalyzer.analyze_risk("field-6", "buğday")
        diseases = {r["disease"] for r in result["risks"]}
        assert "besin eksikliği" in diseases
        assert "kök çürüklüğü" in diseases

    def test_healthy_conditions_have_no_risks(self, app):
        device_id = _add_device("field-7")
        _add_reading(device_id, "humidity", 50)
        _add_reading(device_id, "temperature", 22)
        _add_reading(device_id, "ph", 6.5)
        _add_reading(device_id, "soil_moisture", 55)

        result = DiseaseRiskAnalyzer.analyze_risk("field-7", "buğday")
        assert result["risks"] == []
        assert result["risk_score"] == 0
        assert result["risk_level"] == "düşük"


# ---------------------------------------------------------------------------
# Sulama optimizasyonu
# ---------------------------------------------------------------------------
class TestIrrigationOptimizer:
    def test_without_devices_returns_error(self, app):
        assert IrrigationOptimizer.get_irrigation_advice("yok", "buğday") == {
            "error": "Cihaz verisi yok"
        }

    def test_low_moisture_requests_irrigation(self, app):
        device_id = _add_device("field-8")
        _add_reading(device_id, "soil_moisture", 20)
        _add_reading(device_id, "temperature", 25)

        result = IrrigationOptimizer.get_irrigation_advice("field-8", "buğday")
        assert result["action"] == "sulama_gerekli"
        assert result["suggested_duration_minutes"] == 30
        assert result["priority"] == "yüksek"

    def test_moderately_low_moisture_is_medium_priority(self, app):
        device_id = _add_device("field-9")
        _add_reading(device_id, "soil_moisture", 30)

        result = IrrigationOptimizer.get_irrigation_advice("field-9", "buğday")
        assert result["action"] == "sulama_gerekli"
        assert result["priority"] == "orta"

    def test_excess_moisture_stops_irrigation(self, app):
        device_id = _add_device("field-10")
        _add_reading(device_id, "soil_moisture", 80)

        result = IrrigationOptimizer.get_irrigation_advice("field-10", "buğday")
        assert result["action"] == "sulama_durdur"
        assert result["suggested_duration_minutes"] == 0

    def test_optimal_moisture_no_action(self, app):
        device_id = _add_device("field-11")
        _add_reading(device_id, "soil_moisture", 45)

        result = IrrigationOptimizer.get_irrigation_advice("field-11", "buğday")
        assert result["action"] == "sulama_optimal"
        assert result["priority"] == "düşük"

    def test_unknown_crop_uses_default_thresholds(self, app):
        device_id = _add_device("field-12")
        _add_reading(device_id, "soil_moisture", 45)

        result = IrrigationOptimizer.get_irrigation_advice("field-12", "kaktüs")
        assert result["threshold"] == {"min": 40, "max": 60}
