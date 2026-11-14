"""
Harvest Predictor API
Ürün tipi, ekim tarihi ve hava koşullarına göre hasat tarihi tahmini.
"""

from __future__ import annotations

from datetime import UTC
from datetime import datetime
from datetime import timedelta
from typing import Any
from urllib.error import URLError

from flask import Blueprint
from flask import current_app
from flask import jsonify
from flask import request
from pymongo.errors import PyMongoError

from app.core.security import user_auth_required
from app.database import db

bp = Blueprint("harvest_predictor", __name__, url_prefix="/api/harvest")

CROP_GROWTH: dict[str, dict[str, Any]] = {
    "buğday": {
        "days": 120,
        "window": 15,
        "stage_days": {"tohum": 7, "yaprak": 30, "körük": 50, "dolgu": 33},
    },
    "arpa": {
        "days": 110,
        "window": 12,
        "stage_days": {"tohum": 7, "yaprak": 28, "körük": 45, "dolgu": 30},
    },
    "mısır": {
        "days": 100,
        "window": 10,
        "stage_days": {"tohum": 10, "yaprak": 25, "körük": 40, "dolgu": 25},
    },
    "domates": {
        "days": 90,
        "window": 30,
        "stage_days": {"tohum": 10, "yaprak": 20, "çiçek": 25, "meyve": 35},
    },
    "patates": {
        "days": 110,
        "window": 14,
        "stage_days": {"tohum": 14, "yaprak": 30, "yumru": 40, "dolgu": 26},
    },
    "biber": {
        "days": 85,
        "window": 25,
        "stage_days": {"tohum": 10, "yaprak": 20, "çiçek": 25, "meyve": 30},
    },
    "mercimek": {
        "days": 80,
        "window": 10,
        "stage_days": {"tohum": 7, "yaprak": 20, "çiçek": 25, "bakla": 28},
    },
}

_CROP_ALIASES = {"mercil": "mercimek"}

WEATHER_IMPACT: dict[str, int] = {
    "cold": -10,
    "normal": 0,
    "hot": 5,
    "extreme_hot": 10,
}


def _normalize_crop(crop_type: str) -> str:
    key = (crop_type or "").strip().lower()
    return _CROP_ALIASES.get(key, key)


def _infer_weather_from_api(city: str = "Istanbul") -> str | None:
    """OpenWeatherMap varsa sıcaklığa göre koşul tahmini."""
    weather_key = current_app.config.get("WEATHER_API_KEY", "")
    if not weather_key:
        return None
    try:
        import json
        import urllib.request

        url = (
            "https://api.openweathermap.org/data/2.5/weather"
            f"?q={city}&appid={weather_key}&units=metric"
        )
        req = urllib.request.Request(url, method="GET")
        with urllib.request.urlopen(req, timeout=5) as resp:  # nosec B310
            payload = json.loads(resp.read().decode("utf-8"))
        temp = float(payload.get("main", {}).get("temp", 20))
        if temp < 10:
            return "cold"
        if temp >= 35:
            return "extreme_hot"
        if temp >= 28:
            return "hot"
        return "normal"
    except (URLError, OSError, TimeoutError, ValueError, TypeError, KeyError):
        return None


def predict_harvest(
    crop_type: str,
    planting_date: str,
    weather_condition: str = "normal",
    field_id: str | None = None,
) -> dict:
    """Hasat tarihi tahmini."""
    crop_key = _normalize_crop(crop_type)
    info = CROP_GROWTH.get(crop_key, {"days": 90, "window": 14, "stage_days": {}})

    base_days = info["days"]
    window = info["window"]
    weather_offset = WEATHER_IMPACT.get(weather_condition, 0)
    adjusted_days = base_days + weather_offset

    try:
        plant_date = datetime.strptime(planting_date, "%Y-%m-%d")
    except ValueError:
        plant_date = datetime.now(UTC).replace(tzinfo=None)

    estimated_harvest = plant_date + timedelta(days=adjusted_days)
    harvest_start = estimated_harvest - timedelta(days=window // 2)
    harvest_end = estimated_harvest + timedelta(days=window // 2)

    stages = []
    current = plant_date
    for stage_name, stage_duration in info.get("stage_days", {}).items():
        stage_end = current + timedelta(days=stage_duration)
        stages.append(
            {
                "stage": stage_name,
                "start_date": current.strftime("%Y-%m-%d"),
                "end_date": stage_end.strftime("%Y-%m-%d"),
                "duration_days": stage_duration,
            }
        )
        current = stage_end

    today = datetime.now(UTC).replace(tzinfo=None)
    days_passed = (today - plant_date).days
    progress = min(100, max(0, round((days_passed / max(adjusted_days, 1)) * 100, 1)))
    days_until = (estimated_harvest - today).days

    if progress < 20:
        status, status_tr = "ilk_evre", "İlk evrede"
    elif progress < 50:
        status, status_tr = "yaprak_gelisimi", "Yaprak gelişimi"
    elif progress < 80:
        status, status_tr = "dolgu_evresi", "Dolgu evresi"
    elif progress < 100:
        status, status_tr = "hasat_onune", "Hasat öncesi"
    else:
        status, status_tr = "hasat_zamani", "Hasat zamanı"

    return {
        "field_id": field_id,
        "crop_type": crop_key,
        "planting_date": planting_date,
        "weather_condition": weather_condition,
        "estimated_harvest_date": estimated_harvest.strftime("%Y-%m-%d"),
        "harvest_window_start": harvest_start.strftime("%Y-%m-%d"),
        "harvest_window_end": harvest_end.strftime("%Y-%m-%d"),
        "total_days": adjusted_days,
        "base_days": base_days,
        "weather_offset_days": weather_offset,
        "progress_percent": progress,
        "status": status,
        "status_tr": status_tr,
        "days_until_harvest": max(0, days_until),
        "growth_stages": stages,
        "recommendation": _get_harvest_recommendation(progress, days_until),
        "generated_at": datetime.now(UTC).replace(tzinfo=None).isoformat(),
    }


def _get_harvest_recommendation(progress: float, days_until: int) -> str:
    """Hasat öneri metni."""
    if days_until <= 0:
        return "Hasat zamanı geldi, olgunluk kontrolü yapın."
    if days_until <= 7:
        return "Hasata 1 hafta kala, donanım ve işçi hazırlığını yapın."
    if days_until <= 14:
        return "Hasata 2 hafta kala, olgunluk takibini artırın."
    if progress < 50:
        return "Gelişim devam ediyor, sulama ve gübre programını sürdürün."
    return "Hasat hazırlık aşamasında, planlamaya başlayın."


@bp.route("/predict", methods=["POST"])
@user_auth_required
def predict():
    """Hasat tarihi tahmin al."""
    data = request.get_json(silent=True) or {}

    required = ["crop_type", "planting_date"]
    missing = [f for f in required if f not in data]
    if missing:
        return jsonify({"error": f"Eksik parametreler: {', '.join(missing)}"}), 400

    weather = data.get("weather_condition")
    if not weather or weather == "auto":
        weather = _infer_weather_from_api(data.get("city", "Istanbul")) or "normal"

    result = predict_harvest(
        crop_type=data["crop_type"],
        planting_date=data["planting_date"],
        weather_condition=weather,
        field_id=data.get("field_id"),
    )

    # Denetim kaydı (opsiyonel kalıcılık)
    try:
        db.harvest_predictions.insert_one(
            {
                "user_id": request.user_id,
                "request": {
                    "crop_type": data["crop_type"],
                    "planting_date": data["planting_date"],
                    "field_id": data.get("field_id"),
                    "weather_condition": weather,
                },
                "result": result,
                "created_at": datetime.now(UTC).replace(tzinfo=None).isoformat(),
            }
        )
    except PyMongoError:
        current_app.logger.warning("Hasat tahmini kaydedilemedi")

    return jsonify(result)


@bp.route("/crops", methods=["GET"])
@user_auth_required
def list_crops():
    """Desteklenen ürünleri döndür."""
    return jsonify({"crops": list(CROP_GROWTH.keys())})


@bp.route("/stages/<crop_type>", methods=["GET"])
@user_auth_required
def get_stages(crop_type: str):
    """Ürün bazlı gelişim evrelerini döndür."""
    info = CROP_GROWTH.get(_normalize_crop(crop_type))
    if not info:
        return jsonify({"error": "Ürün bulunamadı"}), 404
    return jsonify({"crop_type": crop_type, "stages": info.get("stage_days", {})})
