"""
AI API Rotaları
===============
Yapay zeka servislerine REST API erişimi.
"""

from flask import Blueprint
from flask import jsonify
from flask import request

from ai.services.anomaly_detector import AnomalyDetector
from ai.services.crop_recommender import CropRecommender
from ai.services.irrigation_predictor import IrrigationPredictor

ai_bp = Blueprint("ai", __name__, url_prefix="/api/ai")

# Servis örnekleri
irrigation = IrrigationPredictor()
crops = CropRecommender()
anomaly = AnomalyDetector()


@ai_bp.route("/irrigation/predict", methods=["POST"])
def predict_irrigation():
    """Sulama tahmini yap."""
    data = request.get_json()
    if not data:
        return jsonify({"error": "Veri gerekli"}), 400

    result = irrigation.predict(data)
    return jsonify(result)


@ai_bp.route("/crops/recommend", methods=["POST"])
def recommend_crops():
    """Mahsul önerisi yap."""
    data = request.get_json()
    if not data:
        return jsonify({"error": "Veri gerekli"}), 400

    top_n = data.pop("top_n", 3)
    recommendations = crops.recommend(data, top_n)
    return jsonify({"recommendations": recommendations})


@ai_bp.route("/anomaly/check", methods=["POST"])
def check_anomaly():
    """Anomali kontrolü yap."""
    data = request.get_json()
    if not data:
        return jsonify({"error": "Veri gerekli"}), 400

    anomalies = anomaly.check(data)
    return jsonify(
        {
            "anomalies": anomalies,
            "count": len(anomalies),
            "status": (
                "critical"
                if any(a["severity"] == "critical" for a in anomalies)
                else "ok"
            ),
        }
    )


@ai_bp.route("/health", methods=["GET"])
def health():
    """AI servis durumu."""
    return jsonify(
        {
            "status": "healthy",
            "services": {
                "irrigation": "active",
                "crops": "active",
                "anomaly": "active",
            },
        }
    )
