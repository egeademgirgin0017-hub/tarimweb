"""
AI Dashboard API
================
Dashboard için AI önerileri ve istatistikler.
"""

from flask import Blueprint, jsonify, request

from ai.data.collector import DataCollector
from ai.services.anomaly_detector import AnomalyDetector
from ai.services.crop_recommender import CropRecommender
from ai.services.irrigation_predictor import IrrigationPredictor

dashboard_bp = Blueprint("ai_dashboard", __name__, url_prefix="/api/ai/dashboard")

predictor = IrrigationPredictor()
recommender = CropRecommender()
detector = AnomalyDetector()
collector = DataCollector()


@dashboard_bp.route("/overview", methods=["GET"])
def overview():
    """AI dashboard genel bakış."""
    devices = collector.get_all_devices()

    device_stats = []
    for device in devices[:5]:  # İlk 5 cihaz
        history = collector.get_sensor_history(device["device_id"], hours=1)
        if history:
            latest = history[0]
            prediction = predictor.predict(latest)
            anomalies = detector.check(latest)

            device_stats.append(
                {
                    "device_id": device["device_id"],
                    "name": device.get("name", "Bilinmeyen"),
                    "latest_reading": latest,
                    "prediction": prediction,
                    "anomalies": anomalies,
                }
            )

    return jsonify({"device_count": len(devices), "devices": device_stats})


@dashboard_bp.route("/recommendations", methods=["GET"])
def recommendations():
    """AI önerileri."""
    # Son sensör verilerini al
    devices = collector.get_all_devices()

    all_recommendations = []
    for device in devices[:3]:
        history = collector.get_sensor_history(device["device_id"], hours=1)
        if history:
            latest = history[0]
            prediction = predictor.predict(latest)

            if prediction["needs_irrigation"]:
                all_recommendations.append(
                    {
                        "device_id": device["device_id"],
                        "name": device.get("name", "Bilinmeyen"),
                        "action": "irrigate",
                        "duration": prediction["duration_minutes"],
                        "confidence": prediction["confidence"],
                        "reason": prediction["reason"],
                    }
                )

    return jsonify({"recommendations": all_recommendations, "count": len(all_recommendations)})


@dashboard_bp.route("/crops", methods=["POST"])
def crop_suggestions():
    """Mahsul önerileri."""
    data = request.get_json()
    if not data:
        return jsonify({"error": "Veri gerekli"}), 400

    suggestions = recommender.recommend(data, top_n=5)
    return jsonify({"suggestions": suggestions})
