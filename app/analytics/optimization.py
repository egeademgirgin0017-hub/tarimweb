"""
Sulama Optimizasyon Servisi
============================
AI tabanlı sulama optimizasyonu.
"""

from datetime import UTC
from datetime import datetime

from bson.errors import InvalidId
from flask import Blueprint
from flask import jsonify
from flask import request
from pymongo.errors import PyMongoError

from app.core.security import user_auth_required
from app.database import db

optimization_bp = Blueprint("optimization", __name__, url_prefix="/api/optimization")


@optimization_bp.route("/irrigation/<field_id>", methods=["GET"])
@user_auth_required
def get_irrigation_recommendation(field_id):
    """Tarla için sulama önerisi."""
    try:
        # Tarla bilgilerini al
        from bson import ObjectId

        field = db.fields.find_one({"_id": ObjectId(field_id)})
        if not field:
            return jsonify({"error": "Tarla bulunamadı"}), 404

        # Son sensör verilerini al
        device_id = field.get("device_id")
        latest_reading = None
        if device_id:
            latest_reading = db.sensor_readings.find_one(
                {"device_id": device_id}, sort=[("timestamp", -1)]
            )

        # Hava durumu tahmini
        weather = get_weather_forecast(field.get("location", {}).get("city"))

        # Optimizasyon hesapla
        recommendation = calculate_irrigation(
            field=field, sensor_data=latest_reading, weather=weather
        )

        return jsonify(recommendation), 200
    except (
        InvalidId,
        PyMongoError,
        TypeError,
        ValueError,
        KeyError,
        AttributeError,
    ) as e:
        return jsonify({"error": str(e)}), 500


@optimization_bp.route("/schedule/<field_id>", methods=["POST"])
@user_auth_required
def schedule_irrigation(field_id):
    """Sulama programı oluştur."""
    try:
        data = request.get_json()

        schedule = {
            "field_id": field_id,
            "user_id": request.user_id,
            "start_time": data.get("start_time"),
            "duration_minutes": data.get("duration_minutes", 30),
            "zones": data.get("zones", []),
            "status": "scheduled",
            "created_at": datetime.now(UTC).replace(tzinfo=None),
        }

        result = db.irrigation_schedules.insert_one(schedule)
        schedule["_id"] = str(result.inserted_id)

        return (
            jsonify({"message": "Sulama programı oluşturuldu", "schedule": schedule}),
            201,
        )
    except (
        InvalidId,
        PyMongoError,
        TypeError,
        ValueError,
        KeyError,
        AttributeError,
    ) as e:
        return jsonify({"error": str(e)}), 500


def get_weather_forecast(city):
    """Hava durumu tahmini al."""
    if not city:
        return {"temperature": 25, "humidity": 50, "rain_probability": 0}

    # Basit tahmin (gerçek API entegrasyonu için genişletilebilir)
    return {
        "temperature": 28,
        "humidity": 45,
        "rain_probability": 20,
        "forecast": "Güneşli",
    }


def calculate_irrigation(field, sensor_data, weather):
    """Sulama önerisi hesapla."""
    # Toprak nem kontrolü
    soil_moisture = sensor_data.get("soil_moisture", 50) if sensor_data else 50
    temperature = sensor_data.get("temperature", 25) if sensor_data else 25

    # Sulama gerekli mi?
    needs_irrigation = soil_moisture < 40 or temperature > 30

    # Süre hesapla
    duration = 0
    if needs_irrigation:
        duration = max(15, min(60, int((50 - soil_moisture) * 1.5)))

    # Su tasarrufu
    water_saved = 0
    if weather.get("rain_probability", 0) > 50:
        water_saved = duration * 0.5
        duration = int(duration * 0.5)

    return {
        "field_id": str(field["_id"]),
        "field_name": field.get("name", "Bilinmeyen"),
        "needs_irrigation": needs_irrigation,
        "recommended_duration_minutes": duration,
        "soil_moisture": soil_moisture,
        "temperature": temperature,
        "weather": weather,
        "water_saved_liters": water_saved,
        "timestamp": datetime.now(UTC).replace(tzinfo=None).isoformat(),
    }
