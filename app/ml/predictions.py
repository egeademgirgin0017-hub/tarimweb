"""
ML Tahmin Servisi
=================
Makine öğrenmesi tahminleri.
"""

from datetime import UTC
from datetime import datetime

from flask import Blueprint
from flask import jsonify
from flask import request
from pymongo.errors import PyMongoError
from werkzeug.exceptions import BadRequest

from app.core.security import user_auth_required
from app.database import db

ml_predictions_bp = Blueprint("ml_predictions", __name__, url_prefix="/api/ml")


@ml_predictions_bp.route("/irrigation", methods=["POST"])
@user_auth_required
def predict_irrigation():
    """Sulama tahmini yap."""
    try:
        data = request.get_json()

        # Sensör verileri
        soil_moisture = data.get("soil_moisture", 50)
        temperature = data.get("temperature", 25)
        humidity = data.get("humidity", 50)

        # Basit tahmin (gerçek model entegrasyonu için genişletilebilir)
        needs_irrigation = soil_moisture < 40 or temperature > 30
        duration = (
            max(15, min(60, int((50 - soil_moisture) * 1.5))) if needs_irrigation else 0
        )

        prediction = {
            "needs_irrigation": needs_irrigation,
            "recommended_duration_minutes": duration,
            "confidence": 0.85,
            "input_data": {
                "soil_moisture": soil_moisture,
                "temperature": temperature,
                "humidity": humidity,
            },
            "timestamp": datetime.now(UTC).replace(tzinfo=None).isoformat(),
        }

        # Tahmin kaydet
        db.ml_predictions.insert_one(
            {
                "user_id": request.user_id,
                "type": "irrigation",
                "prediction": prediction,
                "timestamp": datetime.now(UTC).replace(tzinfo=None),
            }
        )

        return jsonify(prediction), 200
    except (
        BadRequest,
        PyMongoError,
        TypeError,
        ValueError,
        KeyError,
        AttributeError,
    ) as e:
        return jsonify({"error": str(e)}), 500


@ml_predictions_bp.route("/crop-yield", methods=["POST"])
@user_auth_required
def predict_crop_yield():
    """Mahsul verim tahmini."""
    try:
        data = request.get_json()

        # Tahmin parametreleri
        crop_type = data.get("crop_type", "wheat")
        area_hectares = data.get("area_hectares", 1)
        _soil_type = data.get("soil_type", "loam")

        # Basit tahmin
        base_yield = {"wheat": 4, "corn": 6, "barley": 3, "sunflower": 2}.get(
            crop_type, 3
        )
        estimated_yield = base_yield * area_hectares

        prediction = {
            "crop_type": crop_type,
            "estimated_yield_tons": estimated_yield,
            "confidence": 0.75,
            "unit": "tons",
            "soil_type": _soil_type,
            "timestamp": datetime.now(UTC).replace(tzinfo=None).isoformat(),
        }

        return jsonify(prediction), 200
    except (
        BadRequest,
        PyMongoError,
        TypeError,
        ValueError,
        KeyError,
        IndexError,
        AttributeError,
    ) as e:
        return jsonify({"error": str(e)}), 500


@ml_predictions_bp.route("/history", methods=["GET"])
@user_auth_required
def get_prediction_history():
    """Tahmin geçmişi."""
    try:
        limit = min(int(request.args.get("limit", 50)), 100)

        predictions = list(
            db.ml_predictions.find({"user_id": request.user_id})
            .sort("timestamp", -1)
            .limit(limit)
        )

        for p in predictions:
            p["_id"] = str(p["_id"])
            if "timestamp" in p:
                p["timestamp"] = p["timestamp"].isoformat()

        return jsonify({"predictions": predictions, "count": len(predictions)}), 200
    except (
        BadRequest,
        PyMongoError,
        TypeError,
        ValueError,
        KeyError,
        IndexError,
        AttributeError,
    ) as e:
        return jsonify({"error": str(e)}), 500
