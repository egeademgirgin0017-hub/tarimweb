"""Akıllı Sulama Otomasyonu API endpoint'leri."""

from __future__ import annotations

from flask import Blueprint
from flask import request

from app.core.security import user_auth_required
from app.schemas.response import error_response
from app.schemas.response import success_response
from app.services.smart_irrigation import CROP_IRRIGATION_THRESHOLDS
from app.services.smart_irrigation import evaluate_irrigation_need
from app.services.smart_irrigation import get_decision_history
from app.services.smart_irrigation import get_latest_decision
from app.services.smart_irrigation import run_auto_irrigation_check

smart_irrigation_bp = Blueprint("smart_irrigation", __name__, url_prefix="/api/smart-irrigation")


@smart_irrigation_bp.route("/decision", methods=["POST"])
@user_auth_required
def make_decision():
    """Bir tarla için sulama kararı üretir.

    Body:
        {
            "field_id": "field-001",
            "crop_type": "buğday",
            "soil_moisture": 40,
            "temperature": 28,
            "humidity": 45,
            "weather_forecast": [...]
        }
    """
    data = request.get_json(silent=True) or {}
    field_id = data.get("field_id")
    if not field_id:
        return error_response("field_id zorunludur", 400)

    decision = evaluate_irrigation_need(
        field_id=field_id,
        crop_type=data.get("crop_type", "buğday"),
        soil_moisture=data.get("soil_moisture"),
        temperature=data.get("temperature"),
        humidity=data.get("humidity"),
        weather_forecast=data.get("weather_forecast"),
    )
    return jsonify(decision), 200


@smart_irrigation_bp.route("/decision/<field_id>", methods=["GET"])
@user_auth_required
def latest_decision(field_id):
    """Tarla için son sulama kararını döndürür."""
    decision = get_latest_decision(field_id)
    if not decision:
        return error_response("Karar bulunamadı", 404)
    return success_response(data=decision)


@smart_irrigation_bp.route("/history/<field_id>", methods=["GET"])
@user_auth_required
def decision_history(field_id):
    """Tarla için sulama karar geçmişi."""
    days = request.args.get("days", 7, type=int)
    history = get_decision_history(field_id, days=days)
    return success_response(data={"field_id": field_id, "history": history, "count": len(history)})


@smart_irrigation_bp.route("/run-auto", methods=["POST"])
@user_auth_required
def run_auto():
    """Tüm aktif tarlalar için otomatik sulama kontrolünü çalıştırır."""
    decisions = run_auto_irrigation_check()
    return success_response(data={"decisions": decisions, "count": len(decisions)})


@smart_irrigation_bp.route("/crops", methods=["GET"])
def list_crops():
    """Desteklenen ürün türleri ve sulama eşik değerleri."""
    return success_response(data={"crops": CROP_IRRIGATION_THRESHOLDS})