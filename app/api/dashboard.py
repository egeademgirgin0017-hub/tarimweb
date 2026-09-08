"""
TOPRAK - IoT Dashboard API
========================
Gerçek zamanlı sensör verileri, Cihaz kontrol ve Otomasyon endpoint'leri.
"""

from flask import Blueprint, jsonify, request, current_app
from datetime import UTC, datetime, timedelta
from bson import ObjectId
from app.database import db
from app import limiter
from app.services.ml_predictor import (
    CropYieldPredictor,
    DiseaseDetector,
    IrrigationOptimizer,
)

dashboard_bp = Blueprint("dashboard", __name__, url_prefix="/api/dashboard")


@dashboard_bp.route("/real-time/<field_id>", methods=["GET"])
@limiter.limit("30 per minute")
def real_time_data(field_id: str):
    """Bir alan için gerçek zamanlı sensör verilerini getir.

    Returns:
        JSON: Son 1 saatlik sensör verileri (dakikalık ortalamalar)
    """
    now = datetime.now(UTC)
    one_hour_ago = now - timedelta(hours=1)

    # Son 1 saatlik veriler
    recent = list(
        db.sensors.find({"field_id": field_id, "timestamp": {"$gte": one_hour_ago}})
        .sort("timestamp", -1)
        .limit(60)
    )

    if not recent:
        # Son 24 saat içinde herhangi bir veri var mı?
        twenty_four_h_ago = now - timedelta(hours=24)
        last_data = db.sensors.find_one(
            {"field_id": field_id, "timestamp": {"$gte": twenty_four_h_ago}},
            sort=[("timestamp", -1)],
        )

        if not last_data:
            return (
                jsonify(
                    {
                        "field_id": field_id,
                        "status": "offline",
                        "message": "Son 24 saat içinde sensör verisi yok.",
                    }
                ),
                404,
            )

    # Dikalkık ortalamalar
    temps = [d.get("temperature", 0) for d in recent]
    humids = [d.get("humidity", 0) for d in recent]
    soil_moistures = [d.get("soil_moisture", 0) for d in recent]

    # Trend hesapla (son 10 veri örneği)
    recent_10 = recent[:10]
    older_10 = recent[10:20] if len(recent) >= 20 else recent[-10:]

    def calc_trend(newer, older, field_name):
        if not newer or not older:
            return "stable"
        new_avg = sum(d.get(field_name, 0) for d in newer) / len(newer)
        old_avg = sum(d.get(field_name, 0) for d in older) / len(older)
        diff = new_avg - old_avg
        if abs(diff) < 0.5:
            return "stable"
        return "rising" if diff > 0 else "falling"

    return jsonify(
        {
            "field_id": field_id,
            "status": "online",
            "last_updated": recent[0]["timestamp"].isoformat() if recent else None,
            "current": {
                "temperature": recent[0].get("temperature") if recent else None,
                "humidity": recent[0].get("humidity") if recent else None,
                "soil_moisture": recent[0].get("soil_moisture") if recent else None,
            },
            "averages_1h": {
                "temperature": round(sum(temps) / len(temps), 1) if temps else None,
                "humidity": round(sum(humids) / len(humids), 1) if humids else None,
                "soil_moisture": (
                    round(sum(soil_moistures) / len(soil_moistures), 1)
                    if soil_moistures
                    else None
                ),
            },
            "trends": {
                "temperature": calc_trend(recent_10, older_10, "temperature"),
                "humidity": calc_trend(recent_10, older_10, "humidity"),
                "soil_moisture": calc_trend(recent_10, older_10, "soil_moisture"),
            },
            "sample_count": len(recent),
        }
    )


@dashboard_bp.route("/yield-predict/<field_id>", methods=["GET"])
@limiter.limit("10 per minute")
def predict_yield(field_id: str):
    """Verim tahmini endpoint'i.

    Query params:
        crop_type: Ürün tipi (opsiyonel, yoksa alandan alınır)
    """
    crop_type = request.args.get("crop_type")

    if not crop_type:
        # Alana ait son ekimden ürün tipini al
        last_crop = db.crops.find_one(
            {"field_id": field_id}, sort=[("planting_date", -1)]
        )
        if last_crop:
            crop_type = last_crop.get("crop_type", "unknown")
        else:
            crop_type = "unknown"

    result = CropYieldPredictor.predict_yield(field_id, crop_type)
    return jsonify(result)


@dashboard_bp.route("/disease-check/<field_id>", methods=["GET"])
@limiter.limit("10 per minute")
def check_disease(field_id: str):
    """Hastalık riski kontrolü endpoint'i."""
    result = DiseaseDetector.check_disease_risk(field_id)
    return jsonify(result)


@dashboard_bp.route("/irrigation-optimize/<field_id>", methods=["GET"])
@limiter.limit("10 per minute")
def optimize_irrigation(field_id: str):
    """Sulama optimizasyonu endpoint'i."""
    result = IrrigationOptimizer.optimize_schedule(field_id)
    return jsonify(result)


@dashboard_bp.route("/field-summary/<field_id>", methods=["GET"])
@limiter.limit("20 per minute")
def field_summary(field_id: str):
    """Bir alan için özet dashboard verileri.

    Tek seferde tüm önemli verileri döndürür.
    """
    # Alan bilgisi
    field = db.fields.find_one({"_id": ObjectId(field_id)})
    if not field:
        return jsonify({"error": "Alan bulunamadı"}), 404

    now = datetime.now(UTC)
    one_hour_ago = now - timedelta(hours=1)

    # Son sensör verisi
    latest_sensor = db.sensors.find_one(
        {"field_id": field_id}, sort=[("timestamp", -1)]
    )

    # Aktif cihazlar
    active_devices = db.devices.count_documents(
        {"field_id": field_id, "status": "active"}
    )

    # Son 24 saat istatistikleri
    twenty_four_h_ago = now - timedelta(hours=24)
    daily_stats = list(
        db.sensors.aggregate(
            [
                {
                    "$match": {
                        "field_id": field_id,
                        "timestamp": {"$gte": twenty_four_h_ago},
                    }
                },
                {
                    "$group": {
                        "_id": None,
                        "avg_temp": {"$avg": "$temperature"},
                        "min_temp": {"$min": "$temperature"},
                        "max_temp": {"$max": "$temperature"},
                        "avg_humidity": {"$avg": "$humidity"},
                        "avg_soil_moisture": {"$avg": "$soil_moisture"},
                        "reading_count": {"$sum": 1},
                    }
                },
            ]
        )
    )

    # Aktif sulama
    active_irrigation = db.irrigation.find_one(
        {"field_id": field_id, "status": "active"}
    )

    # Son uyarılar
    recent_alerts = list(
        db.alerts.find({"field_id": field_id, "timestamp": {"$gte": twenty_four_h_ago}})
        .sort("timestamp", -1)
        .limit(5)
    )

    summary = {
        "field_id": field_id,
        "field_name": field.get("name", "Bilinmeyen Alan"),
        "field_size": field.get("size_hectares"),
        "status": "active" if latest_sensor else "offline",
        "last_reading": (
            latest_sensor["timestamp"].isoformat() if latest_sensor else None
        ),
        "active_devices": active_devices,
        "current_conditions": {
            "temperature": latest_sensor.get("temperature") if latest_sensor else None,
            "humidity": latest_sensor.get("humidity") if latest_sensor else None,
            "soil_moisture": (
                latest_sensor.get("soil_moisture") if latest_sensor else None
            ),
        },
        "daily_stats": (
            {
                "avg_temp": (
                    round(daily_stats[0]["avg_temp"], 1) if daily_stats else None
                ),
                "min_temp": daily_stats[0]["min_temp"] if daily_stats else None,
                "max_temp": daily_stats[0]["max_temp"] if daily_stats else None,
                "avg_humidity": (
                    round(daily_stats[0]["avg_humidity"], 1) if daily_stats else None
                ),
                "avg_soil_moisture": (
                    round(daily_stats[0]["avg_soil_moisture"], 1)
                    if daily_stats
                    else None
                ),
                "reading_count": daily_stats[0]["reading_count"] if daily_stats else 0,
            }
            if daily_stats
            else None
        ),
        "active_irrigation": {
            "is_active": active_irrigation is not None,
            "duration_remaining": (
                active_irrigation.get("remaining_minutes")
                if active_irrigation
                else None
            ),
            "started_at": (
                active_irrigation.get("started_at").isoformat()
                if active_irrigation and active_irrigation.get("started_at")
                else None
            ),
        },
        "recent_alerts": [
            {
                "type": alert.get("type"),
                "message": alert.get("message"),
                "timestamp": alert["timestamp"].isoformat(),
                "severity": alert.get("severity", "info"),
            }
            for alert in recent_alerts
        ],
    }

    return jsonify(summary)


@dashboard_bp.route("/device-control/<device_id>", methods=["POST"])
@limiter.limit("20 per minute")
def control_device(device_id: str):
    """Cihaz kontrol endpoint'i.

    Body:
        action: "on", "off", "toggle"
        duration_minutes: Otomatik kapatma süresi (opsiyonel)
    """
    data = request.get_json(silent=True) or {}
    action = data.get("action")
    duration_minutes = data.get("duration_minutes")

    if not action or action not in ("on", "off", "toggle"):
        return jsonify({"error": "Geçersiz aksiyon. on/off/toggle kullanın."}), 400

    device = db.devices.find_one({"_id": ObjectId(device_id)})
    if not device:
        return jsonify({"error": "Cihaz bulunamadı"}), 404

    # Cihaz tipine göre aksiyon
    current_state = device.get("state", "off")

    if action == "toggle":
        new_state = "off" if current_state == "on" else "on"
    else:
        new_state = action

    # Cihazı güncelle
    update_data = {
        "state": new_state,
        "last_command_at": datetime.now(UTC),
        "last_command_by": "user",  # TODO: Auth'dan al
    }

    if new_state == "on" and duration_minutes:
        update_data["auto_off_at"] = datetime.now(UTC) + timedelta(
            minutes=duration_minutes
        )

    db.devices.update_one({"_id": ObjectId(device_id)}, {"$set": update_data})

    # IoT Manager'a komut gönder
    from app.services.iot_manager import IoTManager

    IoTManager.send_command(device_id, new_state, duration_minutes)

    return jsonify(
        {
            "device_id": device_id,
            "previous_state": current_state,
            "new_state": new_state,
            "auto_off_at": (
                update_data.get("auto_off_at").isoformat()
                if update_data.get("auto_off_at")
                else None
            ),
            "message": f"Cihaz {new_state} konumuna getirildi.",
        }
    )


@dashboard_bp.route("/automation-rules", methods=["GET", "POST"])
@limiter.limit("15 per minute")
def automation_rules():
    """Otomasyon kuralları yönetimi.

    GET: Aktif kuralları listeler
    POST: Yeni kural oluşturur
    """
    if request.method == "GET":
        rules = list(db.automation_rules.find({"is_active": True}))
        return jsonify(
            {
                "rules": [
                    {
                        "id": str(rule["_id"]),
                        "name": rule.get("name"),
                        "condition": rule.get("condition"),
                        "action": rule.get("action"),
                        "field_id": rule.get("field_id"),
                    }
                    for rule in rules
                ]
            }
        )

    # POST - Yeni kural
    data = request.get_json(silent=True) or {}

    required_fields = ["name", "condition", "action", "field_id"]
    if not all(f in data for f in required_fields):
        return jsonify({"error": f"Zorunlu alanlar: {', '.join(required_fields)}"}), 400

    rule = {
        "name": data["name"],
        "condition": data[
            "condition"
        ],  # e.g., {"sensor": "soil_moisture", "operator": "<", "value": 30}
        "action": data[
            "action"
        ],  # e.g., {"device_type": "irrigation", "command": "on", "duration": 15}
        "field_id": data["field_id"],
        "is_active": True,
        "created_at": datetime.now(UTC),
        "last_triggered": None,
    }

    result = db.automation_rules.insert_one(rule)

    return (
        jsonify(
            {
                "rule_id": str(result.inserted_id),
                "message": "Otomasyon kuralı oluşturuldu.",
            }
        ),
        201,
    )


@dashboard_bp.route("/automation-rules/<rule_id>", methods=["DELETE"])
@limiter.limit("15 per minute")
def delete_automation_rule(rule_id: str):
    """Otomasyon kuralı siler."""
    result = db.automation_rules.delete_one({"_id": ObjectId(rule_id)})

    if result.deleted_count == 0:
        return jsonify({"error": "Kural bulunamadı"}), 404

    return jsonify({"message": "Kural silindi."})
