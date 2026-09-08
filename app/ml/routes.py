"""
ML (Machine Learning) API Endpoint'leri

Verim tahmini, anomali tespiti ve sulama optimizasyonu.
"""

from flask import Blueprint, request, jsonify
from bson import ObjectId
from app.database import db
from app.ml.predictor import anomaly_detector, crop_predictor, irrigation_optimizer
from app.schemas import ApiResponse

ml_bp = Blueprint("ml", __name__, url_prefix="/api/ml")


@ml_bp.route("/anomaly/check", methods=["POST"])
def check_anomaly():
    """Sensör verisinde anomali kontrolü"""
    data = request.get_json()
    device_id = data.get("device_id")
    sensor_type = data.get("sensor_type")
    value = data.get("value")

    if not all([device_id, sensor_type, value]):
        return (
            jsonify(
                ApiResponse(
                    success=False, error="device_id, sensor_type ve value gerekli"
                ).__dict__
            ),
            400,
        )

    is_anomaly = anomaly_detector.add_reading(device_id, sensor_type, value)

    # Anomali durumunda kaydet
    if is_anomaly:
        db.anomalies.insert_one(
            {
                "device_id": device_id,
                "sensor_type": sensor_type,
                "value": value,
                "detected_at": __import__("datetime").datetime.utcnow(),
                "status": "active",
            }
        )

    return jsonify(
        ApiResponse(
            success=True,
            data={
                "is_anomaly": is_anomaly,
                "device_id": device_id,
                "sensor_type": sensor_type,
                "value": value,
            },
        ).__dict__
    )


@ml_bp.route("/anomaly/history", methods=["GET"])
def anomaly_history():
    """Anomali geçmişi"""
    device_id = request.args.get("device_id")
    limit = min(int(request.args.get("limit", 50)), 200)

    query = {}
    if device_id:
        query["device_id"] = device_id

    anomalies = list(db.anomalies.find(query).sort("detected_at", -1).limit(limit))

    for a in anomalies:
        a["_id"] = str(a["_id"])

    return jsonify(
        ApiResponse(
            success=True, data={"anomalies": anomalies, "count": len(anomalies)}
        ).__dict__
    )


@ml_bp.route("/predict/yield", methods=["POST"])
def predict_yield():
    """Ürün verim tahmini"""
    data = request.get_json()

    crop_name = data.get("crop_name")
    weather_data = data.get("weather_data", {})
    soil_data = data.get("soil_data")

    if not crop_name:
        return (
            jsonify(ApiResponse(success=False, error="crop_name gerekli").__dict__),
            400,
        )

    prediction = crop_predictor.predict_yield(crop_name, weather_data, soil_data)

    return jsonify(ApiResponse(success=True, data=prediction).__dict__)


@ml_bp.route("/optimize/irrigation", methods=["POST"])
def optimize_irrigation():
    """Sulama optimizasyonu"""
    data = request.get_json()

    field_area = data.get("field_area")
    crop_name = data.get("crop_name")
    soil_type = data.get("soil_type", "killi")
    weather_forecast = data.get("weather_forecast", [])

    if not field_area or not crop_name:
        return (
            jsonify(
                ApiResponse(
                    success=False, error="field_area ve crop_name gerekli"
                ).__dict__
            ),
            400,
        )

    result = irrigation_optimizer.calculate_optimal_schedule(
        float(field_area), crop_name, soil_type, weather_forecast
    )

    return jsonify(ApiResponse(success=True, data=result).__dict__)


@ml_bp.route("/health", methods=["GET"])
def ml_health():
    """ML modülü sağlık durumu"""
    return jsonify(
        ApiResponse(
            success=True,
            data={
                "anomaly_detector": {
                    "tracked_devices": len(anomaly_detector.history),
                    "window_size": anomaly_detector.window_size,
                    "threshold_std": anomaly_detector.threshold_std,
                },
                "supported_crops": list(crop_predictor.CROP_PROFILES.keys()),
            },
        ).__dict__
    )
