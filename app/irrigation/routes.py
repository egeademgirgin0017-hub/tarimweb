from datetime import UTC, datetime

from bson import ObjectId
from bson.errors import InvalidId
from flask import Blueprint, jsonify, request

from app.core.security import user_auth_required
from app.database import db

irrigation_bp = Blueprint("irrigation", __name__, url_prefix="/api/irrigation")


def _as_json(doc):
    out = dict(doc)
    out["_id"] = str(out["_id"])
    for key, value in list(out.items()):
        if isinstance(value, datetime):
            out[key] = value.isoformat() + "Z"
    return out


def _farm_owned(farm_id, user_id):
    try:
        oid = ObjectId(farm_id)
    except (InvalidId, TypeError):
        return None
    return db.farms.find_one({"_id": oid, "user_id": user_id})


@irrigation_bp.route("", methods=["POST"])
@user_auth_required
def create_valve():
    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip()
    farm_id = data.get("farm_id")
    schedule = (data.get("schedule") or "").strip() or None
    status = (data.get("status") or "kapalı").strip().lower()

    if not name:
        return jsonify({"error": "name zorunludur"}), 400
    if status not in ("açık", "acik", "kapalı", "kapali", "bekliyor"):
        status = "kapalı"
    if status == "acik":
        status = "açık"
    if status == "kapali":
        status = "kapalı"

    farm_name = None
    if farm_id:
        farm = _farm_owned(farm_id, request.user_id)
        if not farm:
            return jsonify({"error": "Tarla bulunamadı"}), 404
        farm_name = farm.get("name")

    doc = {
        "user_id": request.user_id,
        "farm_id": farm_id,
        "farm_name": farm_name,
        "name": name,
        "schedule": schedule,
        "status": status,
        "last_run": None,
        "created_at": datetime.now(UTC).replace(tzinfo=None),
    }
    result = db.irrigation.insert_one(doc)
    return (
        jsonify({"message": "Vana kaydedildi", "valve_id": str(result.inserted_id)}),
        201,
    )


@irrigation_bp.route("", methods=["GET"])
@user_auth_required
def list_valves():
    valves = list(
        db.irrigation.find({"user_id": request.user_id}).sort("created_at", -1)
    )
    return jsonify({"count": len(valves), "valves": [_as_json(v) for v in valves]}), 200


@irrigation_bp.route("/<valve_id>", methods=["GET"])
@user_auth_required
def get_valve(valve_id):
    try:
        oid = ObjectId(valve_id)
    except (InvalidId, TypeError):
        return jsonify({"error": "Vana bulunamadı"}), 404

    valve = db.irrigation.find_one({"_id": oid, "user_id": request.user_id})
    if not valve:
        return jsonify({"error": "Vana bulunamadı"}), 404
    return jsonify(_as_json(valve)), 200


@irrigation_bp.route("/<valve_id>", methods=["PATCH"])
@user_auth_required
def update_valve(valve_id):
    try:
        oid = ObjectId(valve_id)
    except (InvalidId, TypeError):
        return jsonify({"error": "Vana bulunamadı"}), 404

    valve = db.irrigation.find_one({"_id": oid, "user_id": request.user_id})
    if not valve:
        return jsonify({"error": "Vana bulunamadı"}), 404

    data = request.get_json(silent=True) or {}
    updates = {}
    if "status" in data:
        status = str(data["status"]).strip().lower()
        if status in ("acik", "açık"):
            status = "açık"
            updates["last_run"] = datetime.now(UTC).replace(tzinfo=None)
        elif status in ("kapali", "kapalı"):
            status = "kapalı"
        elif status == "bekliyor":
            status = "bekliyor"
        else:
            return jsonify({"error": "Geçersiz status"}), 400
        updates["status"] = status
    if "schedule" in data:
        updates["schedule"] = str(data["schedule"]).strip() or None
    if "name" in data:
        updates["name"] = str(data["name"]).strip()

    if updates:
        db.irrigation.update_one({"_id": oid}, {"$set": updates})
        valve.update(updates)

    # Vana durumu değişimini bildirim servisine bildir
    if "status" in updates and updates["status"] in ("açık", "kapalı"):
        from app.services.notifications import record_irrigation_event

        record_irrigation_event(request.user_id, valve, updates["status"])

    valve["_id"] = str(valve["_id"])
    for key, value in list(valve.items()):
        if isinstance(value, datetime):
            valve[key] = value.isoformat() + "Z"
    return jsonify(valve), 200


@irrigation_bp.route("/<valve_id>", methods=["DELETE"])
@user_auth_required
def delete_valve(valve_id):
    try:
        oid = ObjectId(valve_id)
    except (InvalidId, TypeError):
        return jsonify({"error": "Vana bulunamadı"}), 404

    result = db.irrigation.delete_one({"_id": oid, "user_id": request.user_id})
    if result.deleted_count == 0:
        return jsonify({"error": "Vana bulunamadı"}), 404
    return jsonify({"message": "Vana silindi"}), 200


@irrigation_bp.route("/<valve_id>/schedule", methods=["POST"])
@user_auth_required
def schedule_irrigation(valve_id):
    """Zamanli sulama ayarla."""
    try:
        oid = ObjectId(valve_id)
    except (InvalidId, TypeError):
        return jsonify({"error": "Vana bulunamadi"}), 404

    valve = db.irrigation.find_one({"_id": oid, "user_id": request.user_id})
    if not valve:
        return jsonify({"error": "Vana bulunamadi"}), 404

    data = request.get_json(silent=True) or {}
    schedule = data.get("schedule")
    duration_minutes = data.get("duration_minutes")

    if not schedule:
        return jsonify({"error": "schedule zorunludur"}), 400

    updates = {"schedule": str(schedule).strip()}
    if duration_minutes is not None:
        try:
            updates["duration_minutes"] = int(duration_minutes)
        except (TypeError, ValueError):
            return (
                jsonify({"error": "duration_minutes gecerli bir sayi olmalidir"}),
                400,
            )

    db.irrigation.update_one({"_id": oid}, {"$set": updates})
    valve.update(updates)

    valve["_id"] = str(valve["_id"])
    for key, value in list(valve.items()):
        if isinstance(value, datetime):
            valve[key] = value.isoformat() + "Z"

    return jsonify(valve), 200


# ---------------- Otomatik sulama kurallari ----------------


@irrigation_bp.route("/rules", methods=["GET"])
@user_auth_required
def list_rules():
    rules = list(
        db.irrigation_rules.find({"user_id": request.user_id}).sort("created_at", -1)
    )
    for r in rules:
        r["_id"] = str(r["_id"])
        for key, value in list(r.items()):
            if isinstance(value, datetime):
                r[key] = value.isoformat() + "Z"
    return jsonify({"count": len(rules), "rules": rules}), 200


@irrigation_bp.route("/rules", methods=["POST"])
@user_auth_required
def create_rule():
    """Otomatik sulama kurali: toprak nemi esik altina dusince vanayi ac.

    Body: { valve_id, soil_below (0-100), enabled (opsiyonel, default true) }
    """
    data = request.get_json(silent=True) or {}
    valve_id = data.get("valve_id")
    threshold = data.get("soil_below")

    if not valve_id:
        return jsonify({"error": "valve_id zorunludur"}), 400
    if (
        not isinstance(threshold, (int, float))
        or isinstance(threshold, bool)
        or not 0 <= threshold <= 100
    ):
        return jsonify({"error": "soil_below 0-100 arasi sayisal olmalidir"}), 400

    try:
        oid = ObjectId(valve_id)
    except (InvalidId, TypeError):
        return jsonify({"error": "Vana bulunamadi"}), 404
    valve = db.irrigation.find_one({"_id": oid, "user_id": request.user_id})
    if not valve:
        return jsonify({"error": "Vana bulunamadi"}), 404

    rule = {
        "user_id": request.user_id,
        "valve_id": valve_id,
        "valve_name": valve.get("name"),
        "farm_id": valve.get("farm_id"),
        "farm_name": valve.get("farm_name"),
        "soil_below": float(threshold),
        "enabled": bool(data.get("enabled", True)),
        "created_at": datetime.now(UTC).replace(tzinfo=None),
        "last_triggered": None,
    }
    result = db.irrigation_rules.insert_one(rule)
    rule["_id"] = str(result.inserted_id)
    for key, value in list(rule.items()):
        if isinstance(value, datetime):
            rule[key] = value.isoformat() + "Z"
    return jsonify({"message": "Kural olusturuldu", "rule": rule}), 201


@irrigation_bp.route("/rules/<rule_id>", methods=["PATCH"])
@user_auth_required
def update_rule(rule_id):
    try:
        oid = ObjectId(rule_id)
    except (InvalidId, TypeError):
        return jsonify({"error": "Kural bulunamadi"}), 404
    rule = db.irrigation_rules.find_one({"_id": oid, "user_id": request.user_id})
    if not rule:
        return jsonify({"error": "Kural bulunamadi"}), 404

    data = request.get_json(silent=True) or {}
    updates = {}
    if "soil_below" in data:
        t = data["soil_below"]
        if not isinstance(t, (int, float)) or isinstance(t, bool) or not 0 <= t <= 100:
            return jsonify({"error": "soil_below 0-100 arasi sayisal olmalidir"}), 400
        updates["soil_below"] = float(t)
    if "enabled" in data:
        updates["enabled"] = bool(data["enabled"])

    if updates:
        db.irrigation_rules.update_one({"_id": oid}, {"$set": updates})
        rule.update(updates)
    rule["_id"] = str(rule["_id"])
    for key, value in list(rule.items()):
        if isinstance(value, datetime):
            rule[key] = value.isoformat() + "Z"
    return jsonify(rule), 200


@irrigation_bp.route("/rules/<rule_id>", methods=["DELETE"])
@user_auth_required
def delete_rule(rule_id):
    try:
        oid = ObjectId(rule_id)
    except (InvalidId, TypeError):
        return jsonify({"error": "Kural bulunamadi"}), 404
    result = db.irrigation_rules.delete_one({"_id": oid, "user_id": request.user_id})
    if result.deleted_count == 0:
        return jsonify({"error": "Kural bulunamadi"}), 404
    return jsonify({"message": "Kural silindi"}), 200
