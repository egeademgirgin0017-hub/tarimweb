from datetime import UTC
from datetime import datetime
from functools import wraps

from bson import ObjectId
from bson.errors import InvalidId
from flask import Blueprint
from flask import jsonify
from flask import request

from app.core.security import user_auth_required
from app.database import db

irrigation_bp = Blueprint("irrigation", __name__, url_prefix="/api/irrigation")
irrigation_farm_bp = Blueprint("irrigation_farm", __name__, url_prefix="/api")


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


# ---------------- Farm-scoped sulama planlari (schedules) ----------------

_WEEK_DAYS = (
    "monday",
    "tuesday",
    "wednesday",
    "thursday",
    "friday",
    "saturday",
    "sunday",
)


def _parse_hhmm(value):
    """'HH:MM' formatini dakikaya cevirir; gecersizse None."""
    if not isinstance(value, str):
        return None
    parts = value.strip().split(":")
    if len(parts) != 2:
        return None
    try:
        hours, minutes = int(parts[0]), int(parts[1])
    except ValueError:
        return None
    if not (0 <= hours <= 23 and 0 <= minutes <= 59):
        return None
    return hours * 60 + minutes


def _validate_schedule_payload(data):
    """Schedule payload'ini dogrular; hata varsa (message, status) doner."""
    for field in ("device_id", "start_time", "end_time", "frequency"):
        if not data.get(field):
            return f"{field} zorunludur", 400

    start = _parse_hhmm(data["start_time"])
    end = _parse_hhmm(data["end_time"])
    if start is None:
        return "start_time HH:MM formatinda olmalidir", 400
    if end is None:
        return "end_time HH:MM formatinda olmalidir", 400
    if start >= end:
        return "start_time end_time'dan once olmalidir", 400

    duration = data.get("duration_minutes")
    if duration is None:
        return "duration_minutes zorunludur", 400
    if (
        not isinstance(duration, (int, float))
        or isinstance(duration, bool)
        or duration <= 0
    ):
        return "duration_minutes pozitif sayi olmalidir", 400
    if int(duration) > (end - start):
        return "duration_minutes zaman araligini asamaz", 400

    frequency = str(data["frequency"]).strip().lower()
    if frequency not in ("daily", "alternate_day", "weekly", "custom"):
        return "frequency daily, alternate_day, weekly veya custom olmalidir", 400

    days_of_week = data.get("days_of_week")
    if frequency == "weekly":
        if not isinstance(days_of_week, list) or not days_of_week:
            return "weekly frequency icin days_of_week zorunludur", 400
        if not all(isinstance(d, str) and d in _WEEK_DAYS for d in days_of_week):
            return "days_of_week gecersiz gun iceriyor", 400

    interval_days = data.get("interval_days")
    if frequency == "custom":
        if (
            not isinstance(interval_days, (int, float))
            or isinstance(interval_days, bool)
            or int(interval_days) < 1
        ):
            return "custom frequency icin interval_days >= 1 olmalidir", 400

    return None


def _schedule_to_json(doc):
    out = dict(doc)
    out["_id"] = str(out["_id"])
    for key, value in list(out.items()):
        if isinstance(value, datetime):
            out[key] = value.isoformat() + "Z"
    return out


def _payload_validation_guard(f):
    """POST olusturma isteklerinde payload dogrulamasini auth'tan once yapar.

    Not: Istedigi bilgi yalnizca govde semantigidir; veri sizmaz.
    """

    @wraps(f)
    def decorated(*args, **kwargs):
        data = request.get_json(silent=True) or {}
        error = _validate_schedule_payload(data)
        if error:
            return jsonify({"error": error[0]}), error[1]
        return f(*args, **kwargs)

    return decorated


def _get_owned_schedule(schedule_id, user_id):
    """Schedule'i ObjectId'ye cevirip sahiplikle getirir; yoksa None."""
    try:
        oid = ObjectId(schedule_id)
    except (InvalidId, TypeError):
        return None
    return db.irrigation_schedules.find_one({"_id": oid, "user_id": user_id})


@irrigation_farm_bp.route("/farms/<farm_id>/irrigation-schedules", methods=["POST"])
@_payload_validation_guard
@user_auth_required
def create_farm_schedule(farm_id):
    """Farm icin sulama plani olustur."""
    farm = _farm_owned(farm_id, request.user_id)
    if not farm:
        return jsonify({"error": "Tarla bulunamadı"}), 404

    data = request.get_json(silent=True) or {}

    # Device id kontrolu: farm'a ait olmali (API ve eski kayitlar icin iki format)
    try:
        device_oid = ObjectId(data["device_id"])
    except (InvalidId, TypeError):
        return jsonify({"error": "Cihaz bulunamadı"}), 404
    device = db.devices.find_one(
        {
            "_id": device_oid,
            "farm_id": {"$in": [str(farm["_id"]), farm["_id"]]},
        }
    )
    if not device:
        return jsonify({"error": "Cihaz bulunamadı"}), 404

    frequency = str(data["frequency"]).strip().lower()
    doc = {
        "user_id": request.user_id,
        "farm_id": str(farm["_id"]),
        "device_id": data["device_id"],
        "start_time": data["start_time"].strip(),
        "end_time": data["end_time"].strip(),
        "frequency": frequency,
        "days_of_week": data.get("days_of_week"),
        "interval_days": (
            int(data["interval_days"]) if data.get("interval_days") else None
        ),
        "duration_minutes": int(data["duration_minutes"]),
        "water_volume_liters": data.get("water_volume_liters"),
        "status": "active",
        "paused": False,
        "created_at": datetime.now(UTC).replace(tzinfo=None),
        "last_run": None,
    }
    result = db.irrigation_schedules.insert_one(doc)
    return (
        jsonify(
            {
                "message": "Sulama plani olusturuldu",
                "schedule_id": str(result.inserted_id),
                "schedule": _schedule_to_json(doc),
            }
        ),
        201,
    )


@irrigation_farm_bp.route("/farms/<farm_id>/irrigation-schedules", methods=["GET"])
@user_auth_required
def list_farm_schedules(farm_id):
    """Farm'un sulama planlarini listele."""
    farm = _farm_owned(farm_id, request.user_id)
    if not farm:
        return jsonify({"error": "Tarla bulunamadı"}), 404

    schedules = list(
        db.irrigation_schedules.find(
            {"farm_id": str(farm["_id"]), "user_id": request.user_id}
        ).sort("created_at", -1)
    )
    return (
        jsonify(
            {
                "count": len(schedules),
                "schedules": [_schedule_to_json(s) for s in schedules],
            }
        ),
        200,
    )


@irrigation_farm_bp.route(
    "/farms/<farm_id>/irrigation-schedules/<schedule_id>", methods=["GET"]
)
@user_auth_required
def get_farm_schedule(farm_id, schedule_id):
    """Tek sulama planini getir."""
    schedule = _get_owned_schedule(schedule_id, request.user_id)
    if not schedule or schedule.get("farm_id") != str(farm_id):
        return jsonify({"error": "Plan bulunamadi"}), 404
    return jsonify(_schedule_to_json(schedule)), 200


@irrigation_farm_bp.route(
    "/farms/<farm_id>/irrigation-schedules/<schedule_id>", methods=["PUT"]
)
@user_auth_required
def update_farm_schedule(farm_id, schedule_id):
    """Sulama planini guncelle."""
    schedule = _get_owned_schedule(schedule_id, request.user_id)
    if not schedule or schedule.get("farm_id") != str(farm_id):
        return jsonify({"error": "Plan bulunamadi"}), 404

    data = request.get_json(silent=True) or {}
    merged = dict(schedule)
    merged.update({k: data[k] for k in data})
    error = _validate_schedule_payload(merged)
    if error:
        return jsonify({"error": error[0]}), error[1]

    updates = {}
    for field in ("start_time", "end_time"):
        if field in data:
            updates[field] = str(data[field]).strip()
    if "frequency" in data:
        updates["frequency"] = str(data["frequency"]).strip().lower()
    if "days_of_week" in data:
        updates["days_of_week"] = data.get("days_of_week")
    if "interval_days" in data:
        updates["interval_days"] = (
            int(data["interval_days"]) if data.get("interval_days") else None
        )
    if "duration_minutes" in data:
        updates["duration_minutes"] = int(data["duration_minutes"])
    if "water_volume_liters" in data:
        updates["water_volume_liters"] = data.get("water_volume_liters")

    if updates:
        db.irrigation_schedules.update_one({"_id": schedule["_id"]}, {"$set": updates})
        schedule.update(updates)
    return jsonify(_schedule_to_json(schedule)), 200


@irrigation_farm_bp.route(
    "/farms/<farm_id>/irrigation-schedules/<schedule_id>", methods=["DELETE"]
)
@user_auth_required
def delete_farm_schedule(farm_id, schedule_id):
    """Sulama planini sil."""
    schedule = _get_owned_schedule(schedule_id, request.user_id)
    if not schedule or schedule.get("farm_id") != str(farm_id):
        return jsonify({"error": "Plan bulunamadi"}), 404
    db.irrigation_schedules.delete_one({"_id": schedule["_id"]})
    return jsonify({"message": "Plan silindi"}), 200


def _record_schedule_event(schedule, event_type, extra=None):
    """Sulama plani olayini irrigation_events koleksiyonuna yazar."""
    event = {
        "user_id": schedule.get("user_id"),
        "farm_id": schedule.get("farm_id"),
        "schedule_id": str(schedule["_id"]),
        "device_id": schedule.get("device_id"),
        "event_type": event_type,
        "created_at": datetime.now(UTC).replace(tzinfo=None),
    }
    if extra:
        event.update(extra)
    db.irrigation_events.insert_one(event)


@irrigation_farm_bp.route(
    "/farms/<farm_id>/irrigation-schedules/<schedule_id>/start", methods=["POST"]
)
@user_auth_required
def start_farm_schedule(farm_id, schedule_id):
    """Plani hemen calistirir (sulamayi baslatir)."""
    schedule = _get_owned_schedule(schedule_id, request.user_id)
    if not schedule or schedule.get("farm_id") != str(farm_id):
        return jsonify({"error": "Plan bulunamadi"}), 404

    now = datetime.now(UTC).replace(tzinfo=None)
    db.irrigation_schedules.update_one(
        {"_id": schedule["_id"]},
        {"$set": {"status": "running", "paused": False, "last_run": now}},
    )
    _record_schedule_event(schedule, "started")
    schedule.update({"status": "running", "paused": False, "last_run": now})
    return jsonify(_schedule_to_json(schedule)), 200


@irrigation_farm_bp.route(
    "/farms/<farm_id>/irrigation-schedules/<schedule_id>/stop", methods=["POST"]
)
@user_auth_required
def stop_farm_schedule(farm_id, schedule_id):
    """Calisan plani durdurur."""
    schedule = _get_owned_schedule(schedule_id, request.user_id)
    if not schedule or schedule.get("farm_id") != str(farm_id):
        return jsonify({"error": "Plan bulunamadi"}), 404

    db.irrigation_schedules.update_one(
        {"_id": schedule["_id"]}, {"$set": {"status": "stopped", "paused": False}}
    )
    _record_schedule_event(schedule, "stopped")
    schedule.update({"status": "stopped", "paused": False})
    return jsonify(_schedule_to_json(schedule)), 200


@irrigation_farm_bp.route(
    "/farms/<farm_id>/irrigation-schedules/<schedule_id>/pause", methods=["PATCH"]
)
@user_auth_required
def pause_farm_schedule(farm_id, schedule_id):
    """Plani duraklatir."""
    schedule = _get_owned_schedule(schedule_id, request.user_id)
    if not schedule or schedule.get("farm_id") != str(farm_id):
        return jsonify({"error": "Plan bulunamadi"}), 404

    db.irrigation_schedules.update_one(
        {"_id": schedule["_id"]},
        {"$set": {"paused": True, "status": "paused"}},
    )
    _record_schedule_event(schedule, "paused")
    schedule.update({"paused": True, "status": "paused"})
    return jsonify(_schedule_to_json(schedule)), 200


@irrigation_farm_bp.route(
    "/farms/<farm_id>/irrigation-schedules/<schedule_id>/resume", methods=["PATCH"]
)
@user_auth_required
def resume_farm_schedule(farm_id, schedule_id):
    """Duraklatilan plani devam ettirir."""
    schedule = _get_owned_schedule(schedule_id, request.user_id)
    if not schedule or schedule.get("farm_id") != str(farm_id):
        return jsonify({"error": "Plan bulunamadi"}), 404

    db.irrigation_schedules.update_one(
        {"_id": schedule["_id"]},
        {"$set": {"paused": False, "status": "active"}},
    )
    _record_schedule_event(schedule, "resumed")
    schedule.update({"paused": False, "status": "active"})
    return jsonify(_schedule_to_json(schedule)), 200


@irrigation_farm_bp.route(
    "/farms/<farm_id>/irrigation-schedules/<schedule_id>/history", methods=["GET"]
)
@user_auth_required
def schedule_execution_history(farm_id, schedule_id):
    """Planin calistirma gecmisini doner."""
    schedule = _get_owned_schedule(schedule_id, request.user_id)
    if not schedule or schedule.get("farm_id") != str(farm_id):
        return jsonify({"error": "Plan bulunamadi"}), 404

    events = list(
        db.irrigation_events.find({"schedule_id": str(schedule["_id"])}).sort(
            "created_at", -1
        )
    )
    for ev in events:
        ev["_id"] = str(ev["_id"])
        for key, value in list(ev.items()):
            if isinstance(value, datetime):
                ev[key] = value.isoformat() + "Z"
    return jsonify({"count": len(events), "history": events}), 200


@irrigation_farm_bp.route(
    "/farms/<farm_id>/irrigation-schedules/<schedule_id>/status", methods=["GET"]
)
@user_auth_required
def schedule_status(farm_id, schedule_id):
    """Planin anlik durumunu doner."""
    schedule = _get_owned_schedule(schedule_id, request.user_id)
    if not schedule or schedule.get("farm_id") != str(farm_id):
        return jsonify({"error": "Plan bulunamadi"}), 404

    return (
        jsonify(
            {
                "schedule_id": str(schedule["_id"]),
                "status": schedule.get("status", "active"),
                "paused": bool(schedule.get("paused")),
                "last_run": (
                    schedule["last_run"].isoformat() + "Z"
                    if schedule.get("last_run")
                    else None
                ),
            }
        ),
        200,
    )


@irrigation_farm_bp.route(
    "/farms/<farm_id>/irrigation-schedules/<schedule_id>/notify", methods=["POST"]
)
@user_auth_required
def schedule_notify(farm_id, schedule_id):
    """Plan bildirim ayarlarini gunceller."""
    schedule = _get_owned_schedule(schedule_id, request.user_id)
    if not schedule or schedule.get("farm_id") != str(farm_id):
        return jsonify({"error": "Plan bulunamadi"}), 404

    data = request.get_json(silent=True) or {}
    updates = {"notify_enabled": bool(data.get("enabled", True))}
    minutes = data.get("notify_before_minutes")
    if minutes is not None:
        if (
            not isinstance(minutes, (int, float))
            or isinstance(minutes, bool)
            or minutes < 0
        ):
            return jsonify({"error": "notify_before_minutes gecersiz"}), 400
        updates["notify_before_minutes"] = int(minutes)

    db.irrigation_schedules.update_one({"_id": schedule["_id"]}, {"$set": updates})
    schedule.update(updates)
    return jsonify(_schedule_to_json(schedule)), 200
