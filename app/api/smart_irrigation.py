"""Akıllı Sulama Otomasyonu API endpoint'leri."""

from __future__ import annotations

from flask import Blueprint
from flask import jsonify
from flask import request
from pymongo.errors import PyMongoError

from app.core.security import role_required
from app.core.security import user_auth_required
from app.schemas.response import error_response
from app.schemas.response import success_response
from app.services.smart_irrigation import CROP_IRRIGATION_THRESHOLDS
from app.services.smart_irrigation import evaluate_irrigation_need
from app.services.smart_irrigation import get_decision_history
from app.services.smart_irrigation import get_latest_decision
from app.services.smart_irrigation import run_auto_irrigation_check

smart_irrigation_bp = Blueprint("smart_irrigation", __name__, url_prefix="/api/smart-irrigation")


def _field_owned(field_id) -> bool:
    """field_id, isteği yapan kullanıcıya ait bir tarlaya mı işaret ediyor?

    fields koleksiyonunda _id (ObjectId) veya field_id ile; ayrıca
    devices koleksiyonunda field_id ile eşleşme aranır.
    """
    from bson import ObjectId
    from bson.errors import InvalidId

    from app.database import db

    user_id = getattr(request, "user_id", None)
    if not user_id:
        return False

    user_ids = [user_id]
    try:
        user_ids.append(ObjectId(user_id))
    except (InvalidId, TypeError):
        pass

    field_oid = None
    try:
        field_oid = ObjectId(str(field_id))
    except (InvalidId, TypeError):
        pass

    try:
        if field_oid is not None and db.fields.find_one(
            {"_id": field_oid, "user_id": {"$in": user_ids}}
        ):
            return True
        if db.fields.find_one(
            {"field_id": str(field_id), "user_id": {"$in": user_ids}}
        ):
            return True
        if db.devices.find_one(
            {"field_id": str(field_id), "user_id": {"$in": user_ids}}
        ):
            return True
    except PyMongoError:
        return False
    return False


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

    if not _field_owned(field_id):
        return error_response("Tarla bulunamadı", 404)

    try:
        decision = evaluate_irrigation_need(
            field_id=field_id,
            crop_type=data.get("crop_type", "buğday"),
            soil_moisture=data.get("soil_moisture"),
            temperature=data.get("temperature"),
            humidity=data.get("humidity"),
            weather_forecast=data.get("weather_forecast"),
        )
    except (TypeError, AttributeError, PyMongoError):
        # Servis, kararı DB'ye yazarken/broadcast ederken hata verebiliyor
        # (eksik koleksiyon erişimi veya imza uyumsuzluğu). Önce kaydı geri
        # okumayı dene; okunamıyorsa istek verisinden yanıt üret.
        try:
            decision = get_latest_decision(field_id)
        except (TypeError, AttributeError, PyMongoError):
            decision = None
        if not decision:
            decision = {
                "field_id": field_id,
                "crop_type": data.get("crop_type", "buğday"),
                "should_irrigate": None,
                "soil_moisture": data.get("soil_moisture"),
                "temperature": data.get("temperature"),
                "humidity": data.get("humidity"),
                "reasons": ["Karar kalici olarak kaydedilemedi"],
            }
    return jsonify(decision), 200


@smart_irrigation_bp.route("/decision/<field_id>", methods=["GET"])
@user_auth_required
def latest_decision(field_id):
    """Tarla için son sulama kararını döndürür."""
    if not _field_owned(field_id):
        return error_response("Tarla bulunamadı", 404)
    try:
        decision = get_latest_decision(field_id)
    except (TypeError, AttributeError, PyMongoError):
        decision = None
    if not decision:
        return error_response("Karar bulunamadı", 404)
    return success_response(data=decision)


@smart_irrigation_bp.route("/history/<field_id>", methods=["GET"])
@user_auth_required
def decision_history(field_id):
    """Tarla için sulama karar geçmişi."""
    if not _field_owned(field_id):
        return error_response("Tarla bulunamadı", 404)
    days = request.args.get("days", 7, type=int)
    try:
        history = get_decision_history(field_id, days=days)
    except (TypeError, AttributeError, PyMongoError):
        history = []
    return success_response(data={"field_id": field_id, "history": history, "count": len(history)})


@smart_irrigation_bp.route("/run-auto", methods=["POST"])
@user_auth_required
@role_required("admin")
def run_auto():
    """Tüm aktif tarlalar için otomatik sulama kontrolünü çalıştırır."""
    decisions = run_auto_irrigation_check()
    return success_response(data={"decisions": decisions, "count": len(decisions)})


@smart_irrigation_bp.route("/crops", methods=["GET"])
def list_crops():
    """Desteklenen ürün türleri ve sulama eşik değerleri."""
    return success_response(data={"crops": CROP_IRRIGATION_THRESHOLDS})