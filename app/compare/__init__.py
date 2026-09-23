"""Iki cihazin sensor verilerini karsilastiran modul."""

from datetime import UTC
from datetime import datetime
from datetime import timedelta

from bson import ObjectId
from flask import Blueprint
from flask import jsonify
from flask import request

from app.core.security import user_auth_required
from app.database import db

compare_bp = Blueprint("compare", __name__, url_prefix="/api/compare")


def _get_device(device_id, user_id):
    """Kullanicinin cihazini getir."""
    from bson.errors import InvalidId

    try:
        oid = ObjectId(device_id)
    except (TypeError, ValueError, InvalidId):
        return None
    return db.devices.find_one({"_id": oid, "user_id": user_id})


def _agg(values):
    """Istatistik hesapla: avg/min/max/latest."""
    if not values:
        return {"avg": None, "min": None, "max": None, "latest": None}
    return {
        "avg": round(sum(values) / len(values), 1),
        "min": min(values),
        "max": max(values),
        "latest": values[0],
    }


def _get_readings(device_id, start, end=None):
    """Belirli zaman araligindaki okumalari getir."""
    q = {"metadata.device_id": device_id, "timestamp": {"$gte": start}}
    if end:
        q["timestamp"]["$lt"] = end
    return list(db.sensor_readings.find(q).sort("timestamp", -1))


def _build_stats(device, since, prev_cutoff):
    """Cihaz icin istatistik yapisi kur."""
    device_id = str(device["_id"])
    readings = _get_readings(device_id, since)
    prev = _get_readings(device_id, prev_cutoff, since)

    stats = {
        "device": {
            "id": device_id,
            "name": device.get("device_name", ""),
            "status": device.get("status"),
        },
        "total_readings": len(readings),
        "period_hours": 24,
    }

    for field in ("temperature", "humidity", "soil_moisture", "light"):
        stats[field] = _agg(
            [r.get(field) for r in readings if r.get(field) is not None]
        )

    prev_temps = [
        r.get("temperature") for r in prev if r.get("temperature") is not None
    ]
    stats["previous_period"] = {
        "readings": len(prev),
        "avg_temp": round(sum(prev_temps) / len(prev_temps), 1) if prev_temps else None,
    }
    return stats


@compare_bp.route("/devices", methods=["GET"])
@user_auth_required
def compare_devices():
    """Iki cihazi karsilastir."""
    device_a = request.args.get("device_a")
    device_b = request.args.get("device_b")
    hours = request.args.get("hours", 24, type=int)
    hours = min(max(hours, 1), 720)

    if not device_a or not device_b:
        return jsonify({"error": "device_a ve device_b parametreleri gerekli"}), 400
    if device_a == device_b:
        return jsonify({"error": "Farkli iki cihaz secin"}), 400

    dev_a = _get_device(device_a, request.user_id)
    dev_b = _get_device(device_b, request.user_id)
    if not dev_a or not dev_b:
        return jsonify({"error": "Cihaz bulunamadi"}), 404

    since = datetime.now(UTC).replace(tzinfo=None) - timedelta(hours=hours)
    prev_cutoff = since - timedelta(hours=hours)

    stats_a = _build_stats(dev_a, since, prev_cutoff)
    stats_b = _build_stats(dev_b, since, prev_cutoff)

    # Karsilastirma ozeti
    summary = []
    fields_cmp = [
        ("soil_moisture", "Toprak Nemi (%)", False),
        ("temperature", "Sicaklik (C)", True),
        ("humidity", "Nem (%)", False),
        ("light", "Isik", False),
    ]
    for key, label, higher_is_better in fields_cmp:
        val_a = stats_a[key]["avg"]
        val_b = stats_b[key]["avg"]
        if val_a is None or val_b is None:
            continue
        if val_a == val_b:
            winner = "Esit"
        elif (val_a > val_b) == higher_is_better:
            winner = "A"
        else:
            winner = "B"
        summary.append(
            {"metric": label, "device_a": val_a, "device_b": val_b, "better": winner}
        )

    return (
        jsonify(
            {
                "hours": hours,
                "device_a": stats_a,
                "device_b": stats_b,
                "summary": summary,
            }
        ),
        200,
    )


@compare_bp.route("/devices/chart", methods=["GET"])
@user_auth_required
def compare_chart():
    """Grafik icin iki cihazin zaman serisini dondur."""
    device_a = request.args.get("device_a")
    device_b = request.args.get("device_b")
    hours = request.args.get("hours", 24, type=int)
    hours = min(max(hours, 1), 720)

    if not device_a or not device_b:
        return jsonify({"error": "device_a ve device_b parametreleri gerekli"}), 400

    dev_a = _get_device(device_a, request.user_id)
    dev_b = _get_device(device_b, request.user_id)
    if not dev_a or not dev_b:
        return jsonify({"error": "Cihaz bulunamadi"}), 404

    since = datetime.now(UTC).replace(tzinfo=None) - timedelta(hours=hours)
    id_a = str(dev_a["_id"])
    id_b = str(dev_b["_id"])

    readings_a = list(
        db.sensor_readings.find(
            {"metadata.device_id": id_a, "timestamp": {"$gte": since}}
        ).sort("timestamp", 1)
    )
    readings_b = list(
        db.sensor_readings.find(
            {"metadata.device_id": id_b, "timestamp": {"$gte": since}}
        ).sort("timestamp", 1)
    )

    def _series(readings, key):
        result = []
        for r in readings:
            if r.get(key) is None:
                continue
            ts = r.get("timestamp")
            result.append(
                {
                    "timestamp": (
                        ts.isoformat() + "Z" if isinstance(ts, datetime) else None
                    ),
                    "value": r.get(key),
                }
            )
        return result

    return (
        jsonify(
            {
                "device_a": {
                    "name": dev_a.get("device_name"),
                    "temperature": _series(readings_a, "temperature"),
                    "soil_moisture": _series(readings_a, "soil_moisture"),
                    "humidity": _series(readings_a, "humidity"),
                },
                "device_b": {
                    "name": dev_b.get("device_name"),
                    "temperature": _series(readings_b, "temperature"),
                    "soil_moisture": _series(readings_b, "soil_moisture"),
                    "humidity": _series(readings_b, "humidity"),
                },
            }
        ),
        200,
    )
