"""
Toprak Analizi API
Toprak test sonuçlarını kaydetme, analiz etme ve öneri sağlama.
"""

from __future__ import annotations

from datetime import UTC
from datetime import datetime

from bson import ObjectId
from bson.errors import InvalidId
from flask import Blueprint
from flask import jsonify
from flask import request
from pymongo.errors import PyMongoError

from app.core.security import user_auth_required
from app.database import db

soil_bp = Blueprint("soil", __name__, url_prefix="/api/soil")


def _serialize_test(doc: dict) -> dict:
    """Mongo belgesini API yanıtına çevir."""
    return {
        "id": str(doc["_id"]),
        "field_id": doc.get("field_id"),
        "ph": doc.get("ph"),
        "nitrogen": doc.get("nitrogen"),
        "phosphorus": doc.get("phosphorus"),
        "potassium": doc.get("potassium"),
        "organic_matter": doc.get("organic_matter"),
        "salinity": doc.get("salinity", 0),
        "test_date": doc.get("test_date"),
        "created_at": doc.get("created_at"),
        "user_id": doc.get("user_id"),
    }


def _user_filter() -> dict:
    return {"user_id": request.user_id}


@soil_bp.route("/tests", methods=["GET"])
@user_auth_required
def get_soil_tests():
    """Kullanıcının toprak testlerini listeler."""
    try:
        field_id = request.args.get("field_id")
        query = _user_filter()
        if field_id:
            query["field_id"] = field_id
        docs = list(db.soil_tests.find(query).sort("created_at", -1).limit(200))
        tests = [_serialize_test(d) for d in docs]
        return jsonify({"success": True, "tests": tests, "count": len(tests)})
    except PyMongoError:
        return jsonify({"success": False, "error": "Veritabanı hatası"}), 503


@soil_bp.route("/tests", methods=["POST"])
@user_auth_required
def add_soil_test():
    """Yeni toprak test sonucu ekler."""
    data = request.get_json(silent=True) or {}

    required_fields = [
        "field_id",
        "ph",
        "nitrogen",
        "phosphorus",
        "potassium",
        "organic_matter",
    ]
    missing = [f for f in required_fields if f not in data]
    if missing:
        return (
            jsonify(
                {
                    "success": False,
                    "error": f"Eksik alanlar: {', '.join(missing)}",
                }
            ),
            400,
        )

    now = datetime.now(UTC).replace(tzinfo=None).isoformat()
    try:
        test = {
            "user_id": request.user_id,
            "field_id": str(data["field_id"]),
            "ph": float(data["ph"]),
            "nitrogen": float(data["nitrogen"]),
            "phosphorus": float(data["phosphorus"]),
            "potassium": float(data["potassium"]),
            "organic_matter": float(data["organic_matter"]),
            "salinity": float(data.get("salinity", 0)),
            "test_date": data.get("test_date", now),
            "created_at": now,
        }
        result = db.soil_tests.insert_one(test)
        test["_id"] = result.inserted_id
        return (
            jsonify(
                {
                    "success": True,
                    "test": _serialize_test(test),
                    "message": "Toprak testi başarıyla kaydedildi",
                }
            ),
            201,
        )
    except (TypeError, ValueError) as exc:
        return jsonify({"success": False, "error": str(exc)}), 400
    except PyMongoError:
        return jsonify({"success": False, "error": "Veritabanı hatası"}), 503


@soil_bp.route("/tests/<test_id>", methods=["GET"])
@user_auth_required
def get_soil_test(test_id):
    """Belirli bir toprak testini getirir."""
    try:
        oid = ObjectId(test_id)
    except (InvalidId, TypeError):
        return jsonify({"success": False, "error": "Geçersiz test ID"}), 400

    try:
        doc = db.soil_tests.find_one({"_id": oid, **_user_filter()})
    except PyMongoError:
        return jsonify({"success": False, "error": "Veritabanı hatası"}), 503

    if not doc:
        return jsonify({"success": False, "error": "Test bulunamadı"}), 404
    return jsonify({"success": True, "test": _serialize_test(doc)})


@soil_bp.route("/tests/<test_id>", methods=["DELETE"])
@user_auth_required
def delete_soil_test(test_id):
    """Toprak testi siler."""
    try:
        oid = ObjectId(test_id)
    except (InvalidId, TypeError):
        return jsonify({"success": False, "error": "Geçersiz test ID"}), 400

    try:
        doc = db.soil_tests.find_one_and_delete({"_id": oid, **_user_filter()})
    except PyMongoError:
        return jsonify({"success": False, "error": "Veritabanı hatası"}), 503

    if not doc:
        return jsonify({"success": False, "error": "Test bulunamadı"}), 404
    return jsonify(
        {
            "success": True,
            "test": _serialize_test(doc),
            "message": "Toprak testi silindi",
        }
    )


def _build_analysis(field_id: str, latest: dict) -> dict:
    """Son testten skor ve öneri üret."""
    ph = latest["ph"]
    n = latest["nitrogen"]
    p = latest["phosphorus"]
    k = latest["potassium"]
    om = latest["organic_matter"]

    ph_status = "optimal"
    ph_advice = "pH değeri optimal aralıktadır (6.0 - 7.0)"
    if ph < 5.5:
        ph_status = "kötü"
        ph_advice = "pH çok düşük. Toprağa kireç veya dolomit ilavesi önerilir."
    elif ph < 6.0:
        ph_status = "düşük"
        ph_advice = "pH optimal sınırın altında. Hafif kireç uygulaması düşünülebilir."
    elif ph > 7.5:
        ph_status = "yüksek"
        ph_advice = "pH yüksek. Alçıtaşı veya elementer kükürt uygulaması önerilir."

    n_status = "yeterli"
    n_advice = "Azot seviyesi yeterli."
    if n < 20:
        n_status = "kritik_düşük"
        n_advice = "Azot çok düşük. Üre veya amonyum sülfat önerilir."
    elif n < 40:
        n_status = "düşük"
        n_advice = "Azot düşük. Azotlu gübre uygulaması önerilir."
    elif n > 80:
        n_status = "yüksek"
        n_advice = "Azot yüksek. Fazla azot vegetatif büyümeyi uzatabilir."

    p_status = "yeterli"
    p_advice = "Fosfor seviyesi yeterli."
    if p < 10:
        p_status = "kritik_düşük"
        p_advice = "Fosfor çok düşük. TSP veya DAP gübresi önerilir."
    elif p < 25:
        p_status = "düşük"
        p_advice = "Fosfor düşük. Fosforlu gübre uygulaması önerilir."
    elif p > 60:
        p_status = "yüksek"
        p_advice = "Fosfor yüksek. Fosforlu gübreyi azaltabilirsiniz."

    k_status = "yeterli"
    k_advice = "Potasyum seviyesi yeterli."
    if k < 80:
        k_status = "kritik_düşük"
        k_advice = "Potasyum çok düşük. Potasyum klorür önerilir."
    elif k < 150:
        k_status = "düşük"
        k_advice = "Potasyum düşük. Potasyumlu gübre önerilir."
    elif k > 300:
        k_status = "yüksek"
        k_advice = "Potasyum yüksek. Potasyumlu gübreyi azaltabilirsiniz."

    om_status = "yeterli"
    om_advice = "Organik madde seviyesi yeterli."
    if om < 1.5:
        om_status = "kritik_düşük"
        om_advice = "Organik madde çok düşük. Kompost veya ahır gübresi önerilir."
    elif om < 3.0:
        om_status = "düşük"
        om_advice = "Organik madde düşük. Organik gübre uygulaması önerilir."
    elif om > 5.0:
        om_status = "yüksek"
        om_advice = "Organik madde yüksek. İyi bir durum, devam edin."

    score_components = []
    if ph_status == "optimal":
        score_components.append(25)
    elif ph_status in ["düşük", "yüksek"]:
        score_components.append(15)
    else:
        score_components.append(5)

    if n_status == "yeterli":
        score_components.append(20)
    elif n_status == "düşük":
        score_components.append(10)
    else:
        score_components.append(5)

    if p_status == "yeterli":
        score_components.append(20)
    elif p_status == "düşük":
        score_components.append(10)
    else:
        score_components.append(5)

    if k_status == "yeterli":
        score_components.append(20)
    elif k_status == "düşük":
        score_components.append(10)
    else:
        score_components.append(5)

    if om_status == "yeterli":
        score_components.append(15)
    elif om_status == "düşük":
        score_components.append(8)
    else:
        score_components.append(3)

    total_score = sum(score_components)
    grade = (
        "A"
        if total_score >= 85
        else "B"
        if total_score >= 70
        else "C"
        if total_score >= 55
        else "D"
    )

    fertilizer_rec = []
    if n_status in ["düşük", "kritik_düşük"]:
        n_need = max(0, 40 - n)
        fertilizer_rec.append(
            {
                "nutrient": "Azot (N)",
                "need_ppm": round(n_need, 1),
                "suggested_fertilizer": "Üre (%46 N) veya Amonyum Sülfat (%21 N)",
                "approx_amount_kg_per_da": round(n_need * 2.2, 1),
            }
        )
    if p_status in ["düşük", "kritik_düşük"]:
        p_need = max(0, 25 - p)
        fertilizer_rec.append(
            {
                "nutrient": "Fosfor (P)",
                "need_ppm": round(p_need, 1),
                "suggested_fertilizer": "TSP (%46 P2O5) veya DAP (%18 N, %46 P2O5)",
                "approx_amount_kg_per_da": round(p_need * 2.5, 1),
            }
        )
    if k_status in ["düşük", "kritik_düşük"]:
        k_need = max(0, 150 - k)
        fertilizer_rec.append(
            {
                "nutrient": "Potasyum (K)",
                "need_ppm": round(k_need, 1),
                "suggested_fertilizer": "KCL (%60 K2O) veya Potasyum Sülfat (%50 K2O)",
                "approx_amount_kg_per_da": round(k_need * 1.8, 1),
            }
        )

    return {
        "success": True,
        "field_id": field_id,
        "latest_test": latest,
        "analysis": {
            "overall_score": total_score,
            "grade": grade,
            "ph": {"value": ph, "status": ph_status, "advice": ph_advice},
            "nitrogen": {"value": n, "status": n_status, "advice": n_advice},
            "phosphorus": {"value": p, "status": p_status, "advice": p_advice},
            "potassium": {"value": k, "status": k_status, "advice": k_advice},
            "organic_matter": {"value": om, "status": om_status, "advice": om_advice},
        },
        "fertilizer_recommendation": fertilizer_rec,
        "analyzed_at": datetime.now(UTC).replace(tzinfo=None).isoformat(),
    }


@soil_bp.route("/analysis/<field_id>", methods=["GET"])
@user_auth_required
def analyze_soil(field_id):
    """Belirli bir tarla için toprak analizi ve öneri."""
    try:
        docs = list(
            db.soil_tests.find({"field_id": field_id, **_user_filter()})
            .sort("created_at", -1)
            .limit(1)
        )
    except PyMongoError:
        return jsonify({"success": False, "error": "Veritabanı hatası"}), 503

    if not docs:
        return (
            jsonify(
                {
                    "success": False,
                    "error": f"'{field_id}' tarla için toprak testi bulunamadı",
                }
            ),
            404,
        )

    latest = _serialize_test(docs[0])
    return jsonify(_build_analysis(field_id, latest))


@soil_bp.route("/summary", methods=["GET"])
@user_auth_required
def soil_summary():
    """Kullanıcının tarlaları için kısa özet."""
    try:
        docs = list(db.soil_tests.find(_user_filter()).sort("created_at", -1))
    except PyMongoError:
        return jsonify({"success": False, "error": "Veritabanı hatası"}), 503

    if not docs:
        return jsonify({"success": True, "summary": [], "total_tests": 0})

    by_field: dict[str, list] = {}
    for doc in docs:
        fid = doc.get("field_id")
        by_field.setdefault(fid, []).append(doc)

    summary = []
    for field_id, field_tests in by_field.items():
        latest = field_tests[0]
        summary.append(
            {
                "field_id": field_id,
                "ph": latest["ph"],
                "nitrogen": latest["nitrogen"],
                "phosphorus": latest["phosphorus"],
                "potassium": latest["potassium"],
                "organic_matter": latest["organic_matter"],
                "last_test_date": latest.get("test_date"),
                "test_count": len(field_tests),
            }
        )

    return jsonify(
        {
            "success": True,
            "summary": summary,
            "total_tests": len(docs),
        }
    )
