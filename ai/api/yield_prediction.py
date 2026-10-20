"""
Çiftlik Verim Tahmini API
=========================

AI destekli verim tahmini uçları.
"""

import logging

from flask import Blueprint
from flask import jsonify
from flask import request

from ai.services.yield_predictor import YieldPredictor
from app import limiter
from app.core.auth import token_required

logger = logging.getLogger(__name__)

yield_prediction_bp = Blueprint(
    "ai_yield_prediction", __name__, url_prefix="/api/ai/yield"
)

predictor = YieldPredictor()


@yield_prediction_bp.route("/predict", methods=["POST"])
@token_required
@limiter.limit("30 per minute")
def predict_yield():
    """
    Tek bir çiftlik için verim tahmini yapar.

    Gövde örneği:
        {
            "crop_type": "buğday",
            "soil_moisture": 55,
            "temperature": 22,
            "humidity": 65,
            "ph": 6.8,
            "nitrogen": 100,
            "phosphorus": 70,
            "potassium": 120,
            "rainfall": 500,
            "field_area_da": 10
        }
    """
    data = request.get_json(silent=True) or {}

    if not data:
        return jsonify({"error": "Gövde boş olamaz"}), 400

    try:
        result = predictor.predict(data)
    except (TypeError, ValueError, KeyError) as exc:
        logger.exception("Verim tahmini hatasi: %s", exc)
        return jsonify({"error": str(exc)}), 400

    return jsonify({"status": "ok", "prediction": result}), 200


@yield_prediction_bp.route("/predict-batch", methods=["POST"])
@token_required
@limiter.limit("10 per minute")
def predict_yield_batch():
    """
    Birden fazla çiftlik için toplu verim tahmini yapar.

    Gövde örneği:
        {
            "farms": [
                {"crop_type": "buğday", "soil_moisture": 55, ...},
                {"crop_type": "mısır", "soil_moisture": 60, ...}
            ]
        }
    """
    data = request.get_json(silent=True) or {}

    farms = data.get("farms")
    if not isinstance(farms, list) or not farms:
        return jsonify({"error": "'farms' listesi gereklidir"}), 400

    results = []
    for idx, farm in enumerate(farms):
        try:
            result = predictor.predict(farm)
            result["farm_index"] = idx
            results.append(result)
        except (TypeError, ValueError, KeyError) as exc:
            results.append(
                {
                    "farm_index": idx,
                    "error": str(exc),
                }
            )

    return jsonify({"status": "ok", "count": len(results), "results": results}), 200


@yield_prediction_bp.route("/crops", methods=["GET"])
@token_required
@limiter.limit("60 per minute")
def list_crops():
    """Desteklenen ürün tiplerini ve ideal aralıklarını döner."""
    crops = []
    for crop_id, profile in YieldPredictor.CROP_PROFILES.items():
        crops.append(
            {
                "id": crop_id,
                "base_yield_kg_da": profile["base_yield"],
                "ideal_ph": profile["ideal_ph"],
                "ideal_nitrogen": profile["ideal_nitrogen"],
                "ideal_phosphorus": profile["ideal_phosphorus"],
                "ideal_potassium": profile["ideal_potassium"],
                "ideal_temp": profile["ideal_temp"],
                "ideal_humidity": profile["ideal_humidity"],
                "ideal_rainfall": profile["ideal_rainfall"],
            }
        )
    return jsonify({"status": "ok", "crops": crops}), 200
