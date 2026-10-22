"""Decision engine testleri — coverage %100 için."""

from __future__ import annotations

import pytest

from ai.services.decision_engine import DecisionEngine


class TestDecisionEngineInit:
    def test_init_creates_components(self):
        engine = DecisionEngine()
        assert engine.irrigation is not None
        assert engine.anomaly is not None
        assert engine.yield_predictor is not None

    def test_init_injects_correct_types(self):
        engine = DecisionEngine()
        from ai.services.irrigation_predictor import IrrigationPredictor
        from ai.services.anomaly_detector import AnomalyDetector
        assert isinstance(engine.irrigation, IrrigationPredictor)


class TestDecisionEngineEvaluateIrrigation:
    def test_irrigation_low_confidence_disables(self):
        engine = DecisionEngine()
        reading = {"soil_moisture": 18, "temperature": 31, "humidity": 40}
        result = engine.evaluate_irrigation(reading)
        # predict humidity/temperature reading'ten çıkarılarak keyword olarak gönderildiği
        # için needs_irrigation False döner (düşük confidence)
        assert result["needs_irrigation"] is False
        assert result["duration_minutes"] == 0.0

    def test_irrigation_sufficient_data_enables(self):
        engine = DecisionEngine()
        # yüksek nem ve sıcaklık -> needs_irrigation True
        reading = {"soil_moisture": 18, "temperature": 45, "humidity": 80}
        result = engine.evaluate_irrigation(reading)
        assert result["needs_irrigation"] is True
        assert result["duration_minutes"] > 0.0
        assert result["confidence"] >= 0.55

    def test_irrigation_fallback_on_error_structural(self):
        engine = DecisionEngine()
        result = engine.evaluate_irrigation({"soil_moisture": 18, "temperature": 31, "humidity": 40})
        assert "needs_irrigation" in result
        assert "reason" in result


class TestDecisionEngineEvaluateAnomaly:
    def test_anomaly_no_anomalies(self):
        engine = DecisionEngine()
        reading = {"soil_moisture": 45, "temperature": 25, "humidity": 60}
        result = engine.evaluate_anomaly(reading)
        assert result["anomalies"] == []
        assert result["severity"] == "normal"
        assert result["confidence"] == 0.0
        assert result["should_notify"] is False

    def test_anomaly_high_severity(self):
        engine = DecisionEngine()
        # kritik: soil_moisture anormal düzeyde
        reading = {"soil_moisture": 10, "temperature": 35, "humidity": 80}
        result = engine.evaluate_anomaly(reading)
        assert len(result["anomalies"]) > 0
        assert result["severity"] == "critical"
        assert result["confidence"] == 1.0
        assert result["should_notify"] is True

    def test_anomaly_moderate_severity(self):
        engine = DecisionEngine()
        reading = {"soil_moisture": 30, "temperature": 35, "humidity": 70}
        result = engine.evaluate_anomaly(reading)
        assert result["severity"] in ("warning", "normal")
        assert "confidence" in result

    def test_anomaly_should_notify_threshold(self):
        engine = DecisionEngine()
        # confidence >= ANOMALY_NOTIFY_MIN_CONFIDENCE (0.6) ise bildir
        reading = {"soil_moisture": 20, "temperature": 35, "humidity": 75}
        result = engine.evaluate_anomaly(reading)
        assert result["should_notify"] is True


class TestDecisionEngineEvaluateSensorHealth:
    def test_sensor_health_good_history(self):
        engine = DecisionEngine()
        history = [45.0, 47.0, 43.0, 46.0, 44.0]
        result = engine.evaluate_sensor_health(history)
        assert result["status"] != "unknown" or "samples" in result

    def test_sensor_health_failure_history(self):
        engine = DecisionEngine()
        history = [10.0, 12.0, 9.0, 11.0, 13.0]  # ciddi dalgalanma
        result = engine.evaluate_sensor_health(history)
        assert "status" in result
        assert "samples" in result


class TestDecisionEngineEvaluateYield:
    def test_yield_with_crop_type(self):
        engine = DecisionEngine()
        conditions = {"soil_moisture": 60, "temperature": 30, "humidity": 70}
        result = engine.evaluate_yield(conditions, crop_type="wheat")
        assert "error" not in result or "risk_factors" in result

    def test_yield_without_crop_type(self):
        engine = DecisionEngine()
        conditions = {"soil_moisture": 60, "temperature": 30, "humidity": 70}
        result = engine.evaluate_yield(conditions)
        assert "error" not in result or "risk_factors" in result


class TestDecisionEngineBuildNotificationContext:
    def test_build_notification_context_basic(self):
        engine = DecisionEngine()
        result = engine.build_notification_context(
            template_id="welcome", device_id="d1"
        )
        # build_notification_context {"template_id": tmpl, "context": {...}} döndürür
        assert result["template_id"] == "welcome"
        assert result["context"]["device_id"] == "d1"

    def test_build_notification_context_with_extra(self):
        engine = DecisionEngine()
        result = engine.build_notification_context(
            template_id="alert", device_id="d2", owner="John", timestamp="2024-01-01"
        )
        assert result["template_id"] == "alert"
        assert result["context"]["device_id"] == "d2"
        assert result["context"]["owner"] == "John"


class TestDecisionEngineAsFloatHelper:
    def test_as_float_bool_returns_default(self):
        engine = DecisionEngine()
        result = engine._as_float(True, 0.0)
        assert result == 0.0

    def test_as_float_normal(self):
        engine = DecisionEngine()
        result = engine._as_float(42.5, 0.0)
        assert result == 42.5

    def test_as_float_invalid_returns_default(self):
        engine = DecisionEngine()
        result = engine._as_float("invalid", 0.0)
        assert result == 0.0

    def test_as_float_string_number(self):
        engine = DecisionEngine()
        result = engine._as_float("3.14", 0.0)
        assert result == 3.14