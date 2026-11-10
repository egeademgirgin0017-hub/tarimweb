"""
Fertilizer Recommendation API
Toprak analizi ve ürün tipine göre akıllı gübre öneri sistemi.
"""

from __future__ import annotations

from datetime import UTC
from datetime import datetime

from flask import Blueprint
# from flask import jsonify  # replaced by response helpers
from flask import request
from pymongo.errors import PyMongoError

from app.core.security import user_auth_required
from app.database import db
from app.schemas.response import error_response
from app.schemas.response import success_response

bp = Blueprint("fertilizer_recommendation", __name__, url_prefix="/api/fertilizer")

# Güncel gübre fiyatları (TL/kg) — dış API yoksa varsayılan
FERTILIZER_PRICES = {
    "azot": 12.50,
    "fosfor": 18.30,
    "potas": 14.20,
    "organik": 22.00,
    "mikro": 35.00,
}

# Ürün bazlı optimum ihtiyaç (N-P-K kg/da)
CROP_NUTRIENT_NEEDS = {
    "buğday": {"N": 12, "P": 8, "K": 6},
    "arpa": {"N": 10, "P": 7, "K": 5},
    "mısır": {"N": 18, "P": 10, "K": 12},
    "domates": {"N": 20, "P": 12, "K": 18},
    "patates": {"N": 16, "P": 14, "K": 16},
    "ayçiçeği": {"N": 14, "P": 9, "K": 10},
    "mercimek": {"N": 8, "P": 9, "K": 7},
}

_CROP_ALIASES = {
    "sunflower": "ayçiçeği",
    "mercil": "mercimek",
    "yengeç": "arpa",
}

PH_CORRECTION = {
    (4.0, 5.0): {"lime": 400, "note": "Çok asidik - kireç önerilir"},
    (5.0, 5.5): {"lime": 300, "note": "Asidik - kireç önerilir"},
    (5.5, 6.5): {"lime": 0, "note": "Optimal pH aralığı"},
    (6.5, 7.5): {"lime": 0, "note": "Optimal pH aralığı"},
    (7.5, 8.5): {"sulfur": 100, "note": "Hafif bazik - elementer kükürt önerilir"},
    (8.5, 10.0): {"sulfur": 200, "note": "Çok bazik - elementer kükürt önerilir"},
}


def _normalize_crop(crop_type: str) -> str:
    key = (crop_type or "").strip().lower()
    return _CROP_ALIASES.get(key, key)


def get_ph_correction(ph_value: float) -> dict:
    """pH değerine göre düzeltme önerisi döndürür."""
    for (low, high), correction in PH_CORRECTION.items():
        if low <= ph_value < high:
            return correction
    return {"lime": 0, "sulfur": 0, "note": "pH değeri tanımlanamadı"}


def calculate_fertilizer(
    crop_type: str,
    soil_n: float,
    soil_p: float,
    soil_k: float,
    ph: float,
    field_size_da: float,
) -> dict:
    """Gübre ihtiyacını hesapla."""
    crop_key = _normalize_crop(crop_type)
    needs = CROP_NUTRIENT_NEEDS.get(crop_key, {"N": 12, "P": 8, "K": 6})

    # ppm -> kg/da yaklaşımı (kural tabanlı varsayılan)
    n_deficit = max(0, needs["N"] - soil_n / 10)
    p_deficit = max(0, needs["P"] - soil_p / 10)
    k_deficit = max(0, needs["K"] - soil_k / 10)

    n_fertilizer = round(n_deficit * 2.5, 1)
    p_fertilizer = round(p_deficit * 3.2, 1)
    k_fertilizer = round(k_deficit * 2.8, 1)

    total_n = round(n_fertilizer * field_size_da, 1)
    total_p = round(p_fertilizer * field_size_da, 1)
    total_k = round(k_fertilizer * field_size_da, 1)

    cost_n = round(total_n * FERTILIZER_PRICES["azot"], 2)
    cost_p = round(total_p * FERTILIZER_PRICES["fosfor"], 2)
    cost_k = round(total_k * FERTILIZER_PRICES["potas"], 2)
    total_cost = round(cost_n + cost_p + cost_k, 2)

    ph_correction = get_ph_correction(ph)

    recommendations = []
    if n_deficit > 0:
        recommendations.append(
            f"Azot (N) eksikliği: {n_fertilizer} kg/da azotlu gübre önerilir"
        )
    if p_deficit > 0:
        recommendations.append(
            f"Fosfor (P) eksikliği: {p_fertilizer} kg/da fosforlu gübre önerilir"
        )
    if k_deficit > 0:
        recommendations.append(
            f"Potas (K) eksikliği: {k_fertilizer} kg/da potaslı gübre önerilir"
        )
    if not recommendations:
        recommendations.append(
            "Toprak besin düzeyleri yeterli, ek gübre gerekmeyebilir."
        )

    if ph < 5.5:
        recommendations.append(
            f"pH düşük ({ph}): {ph_correction.get('lime', 0)} kg/da kireç önerilir"
        )
    elif ph > 7.5:
        recommendations.append(
            f"pH yüksek ({ph}): {ph_correction.get('sulfur', 0)} kg/da "
            "elementer kükürt önerilir"
        )

    return {
        "crop_type": crop_key,
        "field_size_da": field_size_da,
        "soil_analysis": {
            "nitrogen_ppm": soil_n,
            "phosphorus_ppm": soil_p,
            "potassium_ppm": soil_k,
            "ph": ph,
        },
        "fertilizer_needs_kg_per_da": {
            "nitrogen": n_fertilizer,
            "phosphorus": p_fertilizer,
            "potassium": k_fertilizer,
        },
        "total_fertilizer_kg": {
            "nitrogen": total_n,
            "phosphorus": total_p,
            "potassium": total_k,
        },
        "estimated_cost_tl": total_cost,
        "cost_breakdown_tl": {
            "nitrogen": cost_n,
            "phosphorus": cost_p,
            "potassium": cost_k,
        },
        "ph_correction": ph_correction,
        "recommendations": recommendations,
        "generated_at": datetime.now(UTC).replace(tzinfo=None).isoformat(),
    }


def _soil_from_field(field_id: str, user_id: str) -> dict | None:
    """Tarla için son toprak testini yükle."""
    try:
        doc = db.soil_tests.find_one(
            {"field_id": field_id, "user_id": user_id},
            sort=[("created_at", -1)],
        )
    except PyMongoError:
        return None
    if not doc:
        return None
    return {
        "soil_n": float(doc.get("nitrogen", 0)),
        "soil_p": float(doc.get("phosphorus", 0)),
        "soil_k": float(doc.get("potassium", 0)),
        "ph": float(doc.get("ph", 7.0)),
    }


@bp.route("/recommend", methods=["POST"])
@user_auth_required
def recommend():
    """Gübre önerisi al.

    field_id verilirse ve NPK eksikse son toprak testinden doldurulur.
    """
    data = request.get_json(silent=True) or {}
    field_id = data.get("field_id")

    if field_id and any(
        k not in data for k in ("soil_n", "soil_p", "soil_k", "ph")
    ):
        soil = _soil_from_field(str(field_id), request.user_id)
        if soil:
            data = {**soil, **data}

    required = ["crop_type", "soil_n", "soil_p", "soil_k", "ph", "field_size_da"]
    missing = [f for f in required if f not in data]
    if missing:
        return error_response(f"Eksik parametreler: {', '.join(missing)}", 400)

    try:
        result = calculate_fertilizer(
            crop_type=data["crop_type"],
            soil_n=float(data["soil_n"]),
            soil_p=float(data["soil_p"]),
            soil_k=float(data["soil_k"]),
            ph=float(data["ph"]),
            field_size_da=float(data["field_size_da"]),
        )
        if field_id:
            result["field_id"] = str(field_id)
        return success_response(data=result)
    except (ValueError, TypeError) as e:
        return success_response(data={"error": str(e)}), 400


@bp.route("/crops", methods=["GET"])
@user_auth_required
def list_crops():
    """Desteklenen ürün tiplerini döndür."""
    return success_response(data={"crops": list(CROP_NUTRIENT_NEEDS.keys())})


@bp.route("/prices", methods=["GET"])
@user_auth_required
def list_prices():
    """Gübre fiyatlarını döndür."""
    return success_response(data={"prices_tl_per_kg": FERTILIZER_PRICES})
