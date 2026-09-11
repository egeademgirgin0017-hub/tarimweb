"""
TOPRAK AI Modülü
================
Yapay zeka destekli tarım asistanı.
Sulama optimizasyonu, mahsul önerisi, anomali tespiti.
"""

__version__ = "1.0.0"

from ai.services.irrigation_predictor import IrrigationPredictor
from ai.services.crop_recommender import CropRecommender
from ai.services.anomaly_detector import AnomalyDetector

__all__ = ["IrrigationPredictor", "CropRecommender", "AnomalyDetector"]
