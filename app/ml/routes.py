"""
ML (Machine Learning) API Endpoint'leri

Verim tahmini, anomali tespiti ve sulama optimizasyonu.

Katmanlar:
- ``app.ml.predictor.CropPredictor``          — kural tabanlı verim/hastalık/sulama
- ``app.iot.anomaly_detector.AnomalyDetector``— eşik + z-skoru anomali tespiti
- ``app.services.ml_service.IrrigationOptimizer`` — tarla bazlı sulama tavsiyesi
"""

from flask import Blueprint
from flask import jsonify
from flask import request

from app.database import db
from app.iot.anomaly_detector import AnomalyDetector
from app.ml.predictor import CropPredictor
from app.schemas import ApiResponse
from app.services.ml_service import IrrigationOptimizer

ml_bp = Blueprint("ml", __name__, url_prefix="/api/ml")


def _json_body() -> dict:
    """İstek gövdesini her zaman sözlük olarak döndür (bozuk/boş gövdede {})."""
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else {}


@ml_bp.route("/anomaly/check", methods=["POST"])
def check_anomaly():
    """Sensör verisinde anomali kontrolü"""
    data = _json_body()
    device_id = data.get("device_id")
    sensor_type = data.get("sensor_type")
    value = data.get("value")

    if not device_id or not sensor_type or value is None:
        return (
            jsonify(
                ApiResponse(
                    success=False, error="device_id, sensor_type ve value gerekli"
                ).__dict__
            ),
            400,
        )

    try:
        numeric_value = float(value)
    except (TypeError, ValueError):
        return (
            jsonify(ApiResponse(success=False, error="value sayısal olmalı").__dict__),
            400,
        )

    result = AnomalyDetector.check_reading(device_id, sensor_type, numeric_value)

    # Anomali durumunda kalıcı kayıt (kritikse push bildirimi de tetiklenir)
    if result["anomaly"]:
        AnomalyDetector.record_anomaly(
            device_id,
            sensor_type,
            numeric_value,
            result["severity"],
            result.get("reason") or "Anomali tespit edildi",
        )

    return jsonify(ApiResponse(success=True, data=result).__dict__)


@ml_bp.route("/anomaly/history", methods=["GET"])
def anomaly_history():
    """Anomali geçmişi"""
    device_id = request.args.get("device_id")

    try:
        limit = min(int(request.args.get("limit", 50)), 200)
    except (TypeError, ValueError):
        limit = 50

    query = {}
    if device_id:
        query["device_id"] = device_id

    anomalies = list(db.anomalies.find(query).sort("timestamp", -1).limit(limit))

    for a in anomalies:
        a["_id"] = str(a["_id"])
        if hasattr(a.get("timestamp"), "isoformat"):
            a["timestamp"] = a["timestamp"].isoformat()

    return jsonify(
        ApiResponse(
            success=True, data={"anomalies": anomalies, "count": len(anomalies)}
        ).__dict__
    )


@ml_bp.route("/predict/yield", methods=["POST"])
def predict_yield():
    """Ürün verim tahmini"""
    data = _json_body()

    crop_name = data.get("crop_name") or data.get("crop_type")
    weather_data = data.get("weather_data") or {}
    soil_data = data.get("soil_data") or {}

    if not crop_name:
        return (
            jsonify(ApiResponse(success=False, error="crop_name gerekli").__dict__),
            400,
        )

    if not isinstance(weather_data, dict) or not isinstance(soil_data, dict):
        return (
            jsonify(
                ApiResponse(
                    success=False, error="weather_data ve soil_data nesne (dict) olmalı"
                ).__dict__
            ),
            400,
        )

    # CropPredictor tek bir sensor_data dict'i bekler; hava + toprak verisini birlestir.
    sensor_data = {**weather_data, **soil_data}
    prediction = CropPredictor.predict_yield(crop_name, sensor_data)

    if prediction.get("error"):
        return (
            jsonify(ApiResponse(success=False, error=prediction["error"]).__dict__),
            404,
        )

    return jsonify(ApiResponse(success=True, data=prediction).__dict__)


@ml_bp.route("/optimize/irrigation", methods=["POST"])
def optimize_irrigation():
    """Sulama optimizasyonu (tarla bazlı)"""
    data = _json_body()

    field_id = data.get("field_id")
    crop_name = data.get("crop_name") or data.get("crop_type")

    if not field_id or not crop_name:
        return (
            jsonify(
                ApiResponse(
                    success=False, error="field_id ve crop_name gerekli"
                ).__dict__
            ),
            400,
        )

    result = IrrigationOptimizer.get_irrigation_advice(field_id, crop_name)

    if result.get("error"):
        return (
            jsonify(ApiResponse(success=False, error=result["error"]).__dict__),
            404,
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
                    "tracked_sensor_types": sorted(AnomalyDetector.THRESHOLDS.keys()),
                    "threshold_count": len(AnomalyDetector.THRESHOLDS),
                },
                "supported_crops": sorted(CropPredictor.CROP_CONDITIONS.keys()),
            },
        ).__dict__
    )
