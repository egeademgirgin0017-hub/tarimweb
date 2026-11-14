"""
Crop Rotation Planner API
Tarla dönüşü planlama - hangi ürünü sonrasına ekmek gerektiği önerisi.
"""

from __future__ import annotations

from datetime import UTC
from datetime import datetime
from typing import Any

from flask import Blueprint
from flask import jsonify
from flask import request
from pymongo.errors import PyMongoError

from app.core.security import user_auth_required
from app.database import db

bp = Blueprint("crop_rotation", __name__, url_prefix="/api/crop-rotation")

CROP_FAMILIES: dict[str, str] = {
    "buğday": "cereal",
    "arpa": "cereal",
    "mısır": "cereal",
    "domates": "nightshade",
    "patates": "nightshade",
    "biber": "nightshade",
    "patlıcan": "nightshade",
    "mercimek": "legume",
    "nohut": "legume",
    "fasulye": "legume",
    "ayçiçeği": "oilseed",
    "pamuk": "fiber",
}

ROTATION_RULES: dict[str, dict[str, Any]] = {
    "cereal": {
        "avoid_after": ["cereal"],
        "recommended": ["legume", "oilseed", "fiber"],
        "break_years": 2,
    },
    "nightshade": {
        "avoid_after": ["nightshade"],
        "recommended": ["cereal", "legume", "oilseed"],
        "break_years": 3,
    },
    "legume": {
        "avoid_after": ["legume"],
        "recommended": ["cereal", "nightshade", "oilseed"],
        "break_years": 1,
    },
    "oilseed": {
        "avoid_after": ["oilseed"],
        "recommended": ["cereal", "legume", "fiber"],
        "break_years": 2,
    },
    "fiber": {
        "avoid_after": ["fiber"],
        "recommended": ["cereal", "legume", "oilseed"],
        "break_years": 2,
    },
}

# Eski anahtar uyumluluğu
_CROP_ALIASES = {
    "mercil": "mercimek",
    "sunflower": "ayçiçeği",
}


def _normalize_crop(crop: str) -> str:
    key = (crop or "").strip().lower()
    return _CROP_ALIASES.get(key, key)


def _load_history(field_id: str, user_id: str) -> list[str]:
    try:
        doc = db.crop_rotation_history.find_one(
            {"field_id": field_id, "user_id": user_id}
        )
    except PyMongoError:
        return []
    if not doc:
        return []
    return list(doc.get("history") or [])


def get_rotation_suggestions(
    field_id: str, current_crop: str, history: list[str] | None = None
) -> dict:
    """Tarla dönüşü önerisi döndür."""
    current_crop = _normalize_crop(current_crop)
    if history is None:
        history = []
    history = [_normalize_crop(c) for c in history]

    current_family = CROP_FAMILIES.get(current_crop, "other")
    current_rule = ROTATION_RULES.get(
        current_family,
        {
            "avoid_after": ["other"],
            "recommended": ["cereal", "legume"],
            "break_years": 2,
        },
    )

    recent_families = [CROP_FAMILIES.get(c, "other") for c in history[-3:]]

    recommended_crops = []
    for crop, family in CROP_FAMILIES.items():
        if family in current_rule["recommended"] and family not in recent_families:
            recommended_crops.append(crop)

    not_recommended = []
    for crop, family in CROP_FAMILIES.items():
        if family in current_rule["avoid_after"] or family in recent_families:
            if crop != current_crop:
                not_recommended.append(crop)

    nitrogen_boost = current_family == "legume"
    break_years = current_rule["break_years"]

    return {
        "field_id": field_id,
        "current_crop": current_crop,
        "current_family": current_family,
        "history": history,
        "recommended_next_crops": recommended_crops,
        "not_recommended": not_recommended,
        "nitrogen_boost": nitrogen_boost,
        "break_years_suggested": break_years,
        "reasoning": {
            "avoid_same_family": (
                f"{current_family} ailesinden ardışık yıl ekilmemelidir"
            ),
            "recommended_families": current_rule["recommended"],
            "soil_health": "Baklagiller toprağa azot ekleyerek verimliliği artırır",
        },
        "generated_at": datetime.now(UTC).replace(tzinfo=None).isoformat(),
    }


@bp.route("/suggest", methods=["POST"])
@user_auth_required
def suggest():
    """Dönüşü önerisi al."""
    data = request.get_json(silent=True) or {}

    if "field_id" not in data or "current_crop" not in data:
        return jsonify({"error": "field_id ve current_crop gerekli"}), 400

    field_id = str(data["field_id"])
    history = data.get("history")
    if not history:
        history = _load_history(field_id, request.user_id)

    result = get_rotation_suggestions(
        field_id=field_id,
        current_crop=data["current_crop"],
        history=history,
    )
    return jsonify(result)


@bp.route("/history/<field_id>", methods=["GET"])
@user_auth_required
def get_history(field_id: str):
    """Tarla geçmişini döndür."""
    history = _load_history(field_id, request.user_id)  # type: ignore[attr-defined]
    return jsonify({"field_id": field_id, "history": history})


@bp.route("/history/<field_id>", methods=["POST"])
@user_auth_required
def add_history(field_id: str):
    """Tarla geçmişine ürün ekle."""
    data = request.get_json(silent=True) or {}
    crop = data.get("crop")
    if not crop:
        return jsonify({"error": "crop gerekli"}), 400

    crop = _normalize_crop(crop)
    now = datetime.now(UTC).replace(tzinfo=None)

    try:
        doc = db.crop_rotation_history.find_one(
            {"field_id": field_id, "user_id": request.user_id}  # type: ignore[attr-defined]
        )
        history = list((doc or {}).get("history") or [])
        history.append(crop)
        history = history[-5:]
        db.crop_rotation_history.update_one(
            {"field_id": field_id, "user_id": request.user_id},  # type: ignore[attr-defined]
            {
                "$set": {
                    "history": history,
                    "updated_at": now.isoformat(),
                },
                "$setOnInsert": {
                    "field_id": field_id,
                    "user_id": request.user_id,  # type: ignore[attr-defined]
                    "created_at": now.isoformat(),
                },
            },
            upsert=True,
        )
    except PyMongoError:
        return jsonify({"error": "Veritabanı hatası"}), 503

    return jsonify({"field_id": field_id, "history": history})


@bp.route("/families", methods=["GET"])
@user_auth_required
def list_families():
    """Ürün ailelerini döndür (kamuya açık referans)."""
    return jsonify({"families": CROP_FAMILIES, "rules": ROTATION_RULES})
