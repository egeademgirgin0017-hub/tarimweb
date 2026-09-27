"""Analitik modülü. Dashboard ve raporlama için özet/hayat verisi uçları."""

from datetime import UTC
from datetime import datetime
from datetime import timedelta

from flask import Blueprint
from flask import jsonify
from flask import request

from app.core.security import user_auth_required
from app.database import db
from app.utilities import parse_object_id

analytics_bp = Blueprint("analytics", __name__, url_prefix="/api/analytics")


@analytics_bp.route("/summary", methods=["GET"])
@user_auth_required
def summary():
    """Kullanıcının tüm kaynaklarına ait özet rakamları döndürür."""
    user_id = request.user_id

    farm_count = db.farms.count_documents({"user_id": user_id})
    devices = list(
        db.devices.find(
            {"user_id": user_id},
            {"device_name": 1, "status": 1, "last_seen": 1, "_id": 1},
        )
    )
    device_count = len(devices)
    online_count = sum(1 for d in devices if d.get("status") == "online")
    offline_count = device_count - online_count

    crop_count = db.crops.count_documents({"user_id": user_id})
    valve_count = db.irrigation.count_documents({"user_id": user_id})
    active_valves = db.irrigation.count_documents(
        {"user_id": user_id, "status": "açık"}
    )

    reading_count = db.sensor_readings.count_documents({"metadata.user_id": user_id})
    unread_notifications = db.notifications.count_documents(
        {"user_id": user_id, "read": False}
    )

    # Son okuma özeti (tüm cihazların en son okuması)
    latest = list(
        db.sensor_readings.find({"metadata.user_id": user_id})
        .sort("timestamp", -1)
        .limit(1)
    )

    last_reading = None
    if latest:
        r = latest[0]
        last_reading = {
            key: r.get(key)
            for key in ("temperature", "humidity", "soil_moisture", "light")
        }
        last_reading["timestamp"] = r["timestamp"].isoformat() + "Z"

    return (
        jsonify(
            {
                "farms": farm_count,
                "devices": {
                    "total": device_count,
                    "online": online_count,
                    "offline": offline_count,
                    "online_percent": (
                        round(online_count / device_count * 100, 1)
                        if device_count
                        else 0
                    ),
                },
                "crops": crop_count,
                "valves": {"total": valve_count, "active": active_valves},
                "sensor_readings": reading_count,
                "unread_notifications": unread_notifications,
                "last_reading": last_reading,
            }
        ),
        200,
    )


@analytics_bp.route("/readings", methods=["GET"])
@user_auth_required
def readings_trend():
    """Belirli bir cihazın zaman çizelgesi halinde okumalarını döndürür.

    Query parametreleri:
      device_id (zorunlu değil; verilmezse son 12 saatlik tüm okumalar),
      hours (varsayılan 24), limit (varsayılan 100)
    """
    device_id = request.args.get("device_id")
    try:
        hours = min(max(int(request.args.get("hours", 24)), 1), 720)
    except (TypeError, ValueError):
        hours = 24

    try:
        limit = min(max(int(request.args.get("limit", 100)), 1), 500)
    except (TypeError, ValueError):
        limit = 100

    query = {"metadata.user_id": request.user_id}
    if device_id:
        oid = parse_object_id(device_id)
        if oid is None:
            return jsonify({"error": "Geçersiz device_id"}), 400
        query["metadata.device_id"] = str(oid)

    cutoff = datetime.now(UTC).replace(tzinfo=None) - timedelta(hours=hours)
    query["timestamp"] = {"$gte": cutoff}

    readings = list(db.sensor_readings.find(query).sort("timestamp", -1).limit(limit))
    readings.reverse()

    result = []
    for r in readings:
        item = {
            "timestamp": r["timestamp"].isoformat() + "Z",
            "temperature": r.get("temperature"),
            "humidity": r.get("humidity"),
            "soil_moisture": r.get("soil_moisture"),
            "light": r.get("light"),
            "device_id": r.get("metadata", {}).get("device_id"),
        }
        result.append(item)

    # Ortalama değerler
    avg = {}
    fields = ("temperature", "humidity", "soil_moisture", "light")
    for f in fields:
        values = [r[f] for r in result if r.get(f) is not None]
        avg[f] = round(sum(values) / len(values), 2) if values else None

    return jsonify({"count": len(result), "avg": avg, "readings": result}), 200


@analytics_bp.route("/crops", methods=["GET"])
@user_auth_required
def crop_summary():
    """Ekim planlarının durum dağılımını döndürür (dashboard 'Ekim Planı')."""
    pipeline = [
        {"$match": {"user_id": request.user_id}},
        {"$group": {"_id": "$status", "count": {"$sum": 1}}},
    ]
    rows = list(db.crops.aggregate(pipeline))
    return (
        jsonify(
            {"distribution": {r["_id"] or "Belirtilmemiş": r["count"] for r in rows}}
        ),
        200,
    )


@analytics_bp.route("/activity", methods=["GET"])
@user_auth_required
def user_activity():
    """Kullanıcının denetim kayıtlarından aktivite özeti.

    `app/services/analytics.py::AnalyticsService` bu mantığı içeriyordu ama
    **hiçbir route'tan erişilemiyordu** (ölü service — `users/services.py`
    ile aynı sınıf tuzak, bkz. GUNLUK_KONTROL.md 9.18/9.20). Buraya
    bağlanarak kapatıldı.
    """
    from app.services.analytics import AnalyticsService

    try:
        days = min(max(int(request.args.get("days", 30)), 1), 365)
    except (TypeError, ValueError):
        days = 30
    return jsonify(AnalyticsService.get_user_activity(request.user_id, days)), 200


@analytics_bp.route("/farm/<farm_id>", methods=["GET"])
@user_auth_required
def farm_analytics(farm_id):
    """Tarlaya özel analitik: sensör özeti, sulama istatistiği, verim.

    Aynı ölü servisin `get_farm_analytics` metodu. `metric=all|sensors|
    irrigation|yield` ile kısıtlanabilir.
    """
    from app.services.analytics import AnalyticsService

    metric = request.args.get("metric", "all")
    if metric not in ("all", "sensors", "irrigation", "yield"):
        return jsonify({"error": "Geçersiz metric"}), 400

    # Sahiplik kontrolü: başkasının tarlasının analitiği dönmemeli
    if not db.farms.find_one(
        {"_id": parse_object_id(farm_id), "user_id": request.user_id}
    ):
        return jsonify({"error": "Tarla bulunamadı"}), 404

    return jsonify(AnalyticsService.get_farm_analytics(farm_id, metric)), 200
