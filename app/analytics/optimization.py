"""
Sulama Optimizasyon Servisi
===========================
AI tabanlı sulama optimizasyonu.

9.33: `optimization_bp` **hiçbir yerde kayıtlı değildi** → `/api/optimization/*`
uçları Flask 404 döndürüyordu, yani hiç çalışmamıştı. Buna rağmen testler
"blueprint import edilebiliyor" diye yeşildi (P0-15'in sahte yeşili).

Blueprint **kaldırıldı**: aynı işi yapan ve KAYITLI olan
`app/automation/routes.py` + `app/irrigation/routes.py` uçları var; kayıt
edilseydi aynı alanda ikinci bir uç ailesi oluşurdu. Buradaki **saf**
hesaplama fonksiyonları korundu — DB'den bağımsız, test edilebilir mantık.
"""

from datetime import UTC
from datetime import datetime

from pymongo.errors import PyMongoError

from app.database import db


def get_irrigation_recommendation(field_id):
    """Tarla için sulama önerisi.

    Dönüş: öneri sözlüğü. Hata durumunda `{"error": ...}`.
    """
    try:
        from bson import ObjectId

        field = db.fields.find_one({"_id": ObjectId(field_id)})
        if not field:
            return {"error": "Tarla bulunamadı"}

        device_id = field.get("device_id")
        latest_reading = None
        if device_id:
            # KANONİK okuma şeması: metadata.device_id (iot/routes.py:206).
            # Eski hâlde `{"device_id": device_id}` aranıyordu → hiçbir kayıt
            # bulunamıyordu (9.20 sema sınıfı).
            latest_reading = db.sensor_readings.find_one(
                {"metadata.device_id": device_id}, sort=[("timestamp", -1)]
            )

        weather = get_weather_forecast(field.get("location", {}).get("city"))
        return calculate_irrigation(
            field=field, sensor_data=latest_reading, weather=weather
        )
    except (PyMongoError, TypeError, ValueError, KeyError, AttributeError) as exc:
        return {"error": str(exc)}


def schedule_irrigation(user_id, field_id, data):
    """Sulama programı oluşturur; oluşturulan programı döndürür."""
    try:
        data = data or {}
        schedule = {
            "field_id": field_id,
            "user_id": user_id,
            "start_time": data.get("start_time"),
            "duration_minutes": data.get("duration_minutes", 30),
            "zones": data.get("zones", []),
            "status": "scheduled",
            "created_at": datetime.now(UTC).replace(tzinfo=None),
        }
        result = db.irrigation_schedules.insert_one(schedule)
        schedule["_id"] = str(result.inserted_id)
        return schedule
    except (PyMongoError, TypeError, ValueError, KeyError, AttributeError) as exc:
        return {"error": str(exc)}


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
    """Sulama önerisi hesapla.

    Dönüş sözleşmesi (tests/test_coverage_extra.py::
    TestAnalyticsOptimizationHelpers tarafından kilitli):
      needs_irrigation, recommended_duration_minutes, water_saved_liters,
      soil_moisture, temperature, field_id (str)
    """
    weather = weather or {}
    soil_moisture = sensor_data.get("soil_moisture", 50) if sensor_data else 50
    temperature = sensor_data.get("temperature", 25) if sensor_data else 25

    # Sulama gerekli mi?
    needs_irrigation = soil_moisture < 40 or temperature > 30

    # Süre hesapla
    duration = 0
    water_saved = 0
    if needs_irrigation:
        duration = max(15, min(60, int((50 - soil_moisture) * 1.5)))
        # Yağmur yüksekse yarıya indir, tasarrufu litre olarak raporla
        if weather.get("rain_probability", 0) > 60:
            water_saved = duration * 0.5
            duration = int(duration * 0.5)

    return {
        "field_id": str(field.get("_id")) if field.get("_id") is not None else None,
        "needs_irrigation": needs_irrigation,
        "recommended_duration_minutes": duration,
        "water_saved_liters": water_saved,
        "soil_moisture": soil_moisture,
        "temperature": temperature,
        "reason": (f"Toprak nemi: {soil_moisture}%, Sıcaklık: {temperature}°C"),
    }
