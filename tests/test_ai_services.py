"""
AI Servisleri Testleri
=====================
Yapay zeka modüllerinin testleri.
"""

import pytest
from ai.services.irrigation_predictor import IrrigationPredictor
from ai.services.crop_recommender import CropRecommender
from ai.services.anomaly_detector import AnomalyDetector


class TestIrrigationPredictor:
    """Sulama tahmin testleri."""
    
    def setup_method(self):
        self.predictor = IrrigationPredictor()
    
    def test_no_irrigation_needed(self):
        """Normal koşullarda sulama gerekmez."""
        result = self.predictor.predict({
            "soil_moisture": 60,
            "temperature": 22,
            "humidity": 55
        })
        assert result["needs_irrigation"] is False
        assert result["confidence"] < 0.5
    
    def test_irrigation_needed_dry_soil(self):
        """Kuru toprakta sulama gerekir."""
        result = self.predictor.predict({
            "soil_moisture": 20,
            "temperature": 35,
            "humidity": 30
        })
        assert result["needs_irrigation"] is True
        assert result["confidence"] > 0.5
        assert result["duration_minutes"] > 0
    
    def test_duration_range(self):
        """Süre 10-60 dakika arası olmalı."""
        result = self.predictor.predict({
            "soil_moisture": 10,
            "temperature": 40,
            "humidity": 20
        })
        assert 10 <= result["duration_minutes"] <= 60


class TestCropRecommender:
    """Mahsul öneri testleri."""
    
    def setup_method(self):
        self.recommender = CropRecommender()
    
    def test_recommend_returns_results(self):
        """Öneri dönmeli."""
        results = self.recommender.recommend({
            "temperature": 25,
            "soil_moisture": 60,
            "humidity": 55
        })
        assert len(results) > 0
        assert all("name" in r for r in results)
        assert all("score" in r for r in results)
    
    def test_recommend_respects_top_n(self):
        """top_n parametresi çalışmalı."""
        results = self.recommender.recommend({
            "temperature": 20,
            "soil_moisture": 50,
            "humidity": 50
        }, top_n=2)
        assert len(results) == 2
    
    def test_sorted_by_score(self):
        """Sonuçlar skora göre sıralı olmalı."""
        results = self.recommender.recommend({
            "temperature": 25,
            "soil_moisture": 70,
            "humidity": 60
        })
        scores = [r["score"] for r in results]
        assert scores == sorted(scores, reverse=True)


class TestAnomalyDetector:
    """Anomali tespit testleri."""
    
    def setup_method(self):
        self.detector = AnomalyDetector()
    
    def test_normal_values_no_anomaly(self):
        """Normal değerlerde anomali yok."""
        anomalies = self.detector.check({
            "soil_moisture": 50,
            "temperature": 25,
            "humidity": 55
        })
        assert len(anomalies) == 0
    
    def test_critical_high_temperature(self):
        """Aşırı yüksek sıcaklık kritik."""
        anomalies = self.detector.check({
            "soil_moisture": 50,
            "temperature": 60,
            "humidity": 55
        })
        assert len(anomalies) > 0
        assert any(a["severity"] == "critical" for a in anomalies)
    
    def test_sensor_failure_detection(self):
        """Sensör arızası tespit edilmeli."""
        result = self.detector.detect_sensor_failure([0, 0, 0, 0, 0, 0, 0, 0, 0, 1])
        assert result["status"] == "failure"
    
    def test_stuck_sensor_detection(self):
        """Takılı sensör tespit edilmeli."""
        result = self.detector.detect_sensor_failure([25, 25, 25, 25, 25])
        assert result["status"] == "stuck"
