"""Global arama modulu.

Cihaz, tarla, parsel, ekim plani ve sulama vanalari uzerinde
arama yapar.
"""

from datetime import UTC
from datetime import datetime

from flask import Blueprint
from flask import jsonify
from flask import request

from app.core.security import user_auth_required
from app.database import db

search_bp = Blueprint("search", __name__, url_prefix="/api/search")


@search_bp.route("", methods=["GET"])
@user_auth_required
def global_search():
    """Tum kaynaklarda arama yap."""
    query = request.args.get("q", "").strip()
    if not query:
        return jsonify({"count": 0, "results": {}}), 200

    regex = {"$regex": query, "$options": "i"}
    user_id = request.user_id
    limit = min(max(int(request.args.get("limit", 10)), 1), 20)

    # Cihazlarda ara
    devices = list(
        db.devices.find(
            {
                "user_id": user_id,
                "$or": [{"device_name": regex}, {"location": regex}],
            }
        ).limit(limit)
    )
    device_results = []
    for d in devices:
        device_results.append(
            {
                "type": "device",
                "id": str(d["_id"]),
                "name": d.get("device_name", ""),
                "subtitle": d.get("location") or "-",
                "status": d.get("status"),
                "url": "/cihazlar",
            }
        )

    # Tarlalarda ara
    farms = list(
        db.farms.find(
            {
                "user_id": user_id,
                "$or": [{"name": regex}, {"city": regex}, {"district": regex}],
            }
        ).limit(limit)
    )
    farm_results = []
    for f in farms:
        farm_results.append(
            {
                "type": "farm",
                "id": str(f["_id"]),
                "name": f.get("name", ""),
                "subtitle": f", {f.get('city', '')} {f.get('district', '')}",
                "status": None,
                "url": "/dashboard",
            }
        )

    # Parsellerde ara
    fields = list(
        db.fields.find(
            {
                "user_id": user_id,
                "$or": [{"name": regex}, {"crop_name": regex}],
            }
        ).limit(limit)
    )
    field_results = []
    for f in fields:
        field_results.append(
            {
                "type": "field",
                "id": str(f["_id"]),
                "name": f.get("name", ""),
                "subtitle": f.get("crop_name") or "-",
                "status": None,
                "url": "/dashboard",
            }
        )

    # Ekim planlarinda ara
    crops = list(
        db.crops.find(
            {
                "user_id": user_id,
                "$or": [{"crop_name": regex}, {"status": regex}],
            }
        ).limit(limit)
    )
    crop_results = []
    for c in crops:
        crop_results.append(
            {
                "type": "crop",
                "id": str(c["_id"]),
                "name": c.get("crop_name", ""),
                "subtitle": c.get("status") or "-",
                "status": None,
                "url": "/ekim-plani",
            }
        )

    # Sulama vanalarinda ara
    valves = list(
        db.irrigation.find(
            {
                "user_id": user_id,
                "$or": [{"name": regex}, {"schedule": regex}],
            }
        ).limit(limit)
    )
    valve_results = []
    for v in valves:
        valve_results.append(
            {
                "type": "valve",
                "id": str(v["_id"]),
                "name": v.get("name", ""),
                "subtitle": v.get("status") or "-",
                "status": v.get("status"),
                "url": "/sulama",
            }
        )

    results = {
        "devices": device_results,
        "farms": farm_results,
        "fields": field_results,
        "crops": crop_results,
        "valves": valve_results,
    }
    total = sum(len(r) for r in results.values())

    return jsonify({"count": total, "results": results}), 200


@search_bp.route("/suggest", methods=["GET"])
@user_auth_required
def suggest():
    """Otomatik tamamlama onerileri."""
    query = request.args.get("q", "").strip()
    if not query:
        return jsonify({"suggestions": []}), 200

    regex = {"$regex": query, "$options": "i"}
    user_id = request.user_id
    suggestions = []

    # Cihaz adlari
    for d in db.devices.find({"user_id": user_id, "device_name": regex}).limit(5):
        suggestions.append({"value": d.get("device_name", ""), "type": "device"})

    # Tarla adlari
    for f in db.farms.find({"user_id": user_id, "name": regex}).limit(5):
        suggestions.append({"value": f.get("name", ""), "type": "farm"})

    # Ekim planlari
    for c in db.crops.find({"user_id": user_id, "crop_name": regex}).limit(5):
        suggestions.append({"value": c.get("crop_name", ""), "type": "crop"})

    return jsonify({"suggestions": suggestions}), 200
