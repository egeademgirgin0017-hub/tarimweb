"""
TOPRAK AI Modülü
================
Yapay zeka destekli tarım asistanı.
Sulama optimizasyonu, mahsul önerisi, anomali tespiti.
"""

__version__ = "1.0.0"

from ai.services.anomaly_detector import AnomalyDetector
from ai.services.crop_recommender import CropRecommender
from ai.services.irrigation_predictor import IrrigationPredictor
from ai.services.notification_center import NotificationCenter
from ai.services.notification_center import notification_center
from ai.services.yield_predictor import YieldPredictor

__all__ = [
    "IrrigationPredictor",
    "CropRecommender",
    "AnomalyDetector",
    "YieldPredictor",
    "NotificationCenter",
    "notification_center",
]
