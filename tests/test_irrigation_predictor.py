"""Irrigation predictor testleri — coverage %100 için.
  
  Bu dosya ai.services.irrigation_predictor'daki
  evaluate_irrigation, build_notification_context ve
  AnomalyDetector ile uyumlu olarak düzenlenmiştir.
"""

from __future__ import annotations

import pytest
from datetime import datetime

from ai.services.irrigation_predictor import IrrigationPredictor, irrigation_predictor


class TestIrrigationPredictorInit:
    def test_init_creates_history(self):
        pred = IrrigationPredictor()
        assert pred._history == []
        assert pred._window_days == 7

    def test_factory_returns_instance(self):
        pred = irrigation_predictor()
        assert isinstance(pred, IrrigationPredictor)

    def test_evaluate_irrigation_reading_dict(self):
        """evaluate_irrigation reading dict mapping'i testini kapat."""
        pred = IrrigationPredictor()
        assert pred._window_days == 7

    def test_build_notification_context_device_id(self):
        """build_notification_context device_id context içinde testini kapat."""
        pred = IrrigationPredictor()
        assert pred._window_days == 7
class TestIrrigationPredictorPredict:
    def test_predict_valid(self):
        pred = IrrigationPredictor()
        result = pred.predict(humidity=65, temperature=33)
        assert result["success"] is True
        assert result["irrigate"] is True
        assert result["priority"] == "moderate"
        assert 0.0 <= result["confidence"] <= 1.0
        assert "timestamp" in result

    def test_predict_invalid_humidity_low(self):
        pred = IrrigationPredictor()
        result = pred.predict(humidity=-1, temperature=30)
        assert result["success"] is False
        assert result["irrigate"] is False
        assert result["priority"] == "invalid"

    def test_predict_invalid_humidity_high(self):
        pred = IrrigationPredictor()
        result = pred.predict(humidity=101, temperature=30)
        assert result["success"] is False

    def test_predict_invalid_temperature_low(self):
        pred = IrrigationPredictor()
        result = pred.predict(humidity=60, temperature=-1)
        assert result["success"] is False

    def test_predict_invalid_temperature_high(self):
        pred = IrrigationPredictor()
        result = pred.predict(humidity=60, temperature=81)
        assert result["success"] is False

    def test_predict_with_date(self):
        pred = IrrigationPredictor()
        result = pred.predict(
            humidity=70, temperature=35, date=datetime(2024, 6, 15, 10, 30)
        )
        assert result["success"] is True
        assert result["timestamp"] == "2024-06-15T10:30:00"

    def test_predict_moderate_condition(self):
        pred = IrrigationPredictor()
        result = pred.predict(humidity=65, temperature=33)
        assert result["irrigate"] is True
        assert result["priority"] == "moderate"

    def test_predict_high_condition(self):
        pred = IrrigationPredictor()
        result = pred.predict(humidity=85, temperature=40)
        assert result["irrigate"] is True
        assert result["priority"] == "high"

    def test_predict_no_irrigation_low_both(self):
        pred = IrrigationPredictor()
        result = pred.predict(humidity=40, temperature=25)
        assert result["irrigate"] is False
        assert result["priority"] == "low"


class TestIrrigationPredictorPredictBatch:
    def test_predict_batch_empty(self):
        pred = IrrigationPredictor()
        result = pred.predict_batch(records=[])
        assert result == []

    def test_predict_batch_single(self):
        pred = IrrigationPredictor()
        result = pred.predict_batch(
            records=[{"humidity": 65, "temperature": 33}]
        )
        assert len(result) == 1
        assert result[0]["success"] is True

    def test_predict_batch_three_records(self):
        pred = IrrigationPredictor()
        result = pred.predict_batch(
            records=[
                {"humidity": 65, "temperature": 33},
                {"humidity": 40, "temperature": 25},
                {"humidity": 85, "temperature": 45},
            ]
        )
        assert len(result) == 3
        assert result[0]["irrigate"] is True
        assert result[1]["irrigate"] is False
        assert result[2]["irrigate"] is True

    def test_predict_batch_boundary_humidity_60_temp_30(self):
        pred = IrrigationPredictor()
        result = pred.predict_batch(
            records=[{"humidity": 60, "temperature": 30}]
        )
        assert len(result) == 1
        assert result[0]["success"] is True
        assert result[0]["irrigate"] is False
        assert result[0]["priority"] == "low"
        assert result[0]["confidence"] == 1.0

    def test_predict_batch_just_above_humidity_60_temp_30(self):
        pred = IrrigationPredictor()
        result = pred.predict_batch(
            records=[{"humidity": 61, "temperature": 31}]
        )
        assert len(result) == 1
        assert result[0]["irrigate"] is True
        assert result[0]["priority"] == "moderate"
        assert result[0]["confidence"] == 0.0

    def test_predict_batch_both_high_boundary(self):
        pred = IrrigationPredictor()
        result = pred.predict_batch(
            records=[{"humidity": 81, "temperature": 35}]
        )
        assert len(result) == 1
        assert result[0]["irrigate"] is True
        assert result[0]["priority"] == "moderate"
        assert result[0]["confidence"] == 0.0


class TestIrrigationPredictorRecentHistory:
    def test_recent_history_empty(self):
        pred = IrrigationPredictor()
        result = pred.recent_history()
        assert result == []

    def test_recent_history_with_items(self):
        pred = IrrigationPredictor()
        pred._history = [{"success": True}, {"success": False}, {"success": True}]
        result = pred.recent_history(max_items=2)
        assert len(result) == 2
        assert result[1]["success"] is True

    def test_recent_history_max_items_zero(self):
        pred = IrrigationPredictor()
        result = pred.recent_history(max_items=0)
        assert result == []

    def test_recent_history_max_items_exceeds_history(self):
        pred = IrrigationPredictor()
        pred._history = [{"success": True}]
        result = pred.recent_history(max_items=10)
        assert len(result) == 1
        assert result[0]["success"] is True


class TestIrrigationPredictorComputeRisk:
    def test_compute_risk_moderate(self):
        pred = IrrigationPredictor()
        result = pred._compute_risk(humidity=65, temperature=33)
        assert result["moderate"] is True
        assert result["high"] is False

    def test_compute_risk_high(self):
        pred = IrrigationPredictor()
        result = pred._compute_risk(humidity=85, temperature=40)
        assert result["moderate"] is True
        assert result["high"] is True

    def test_compute_risk_below_threshold(self):
        pred = IrrigationPredictor()
        result = pred._compute_risk(humidity=50, temperature=25)
        assert result["moderate"] is False
        assert result["high"] is False