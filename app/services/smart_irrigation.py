"""Akıllı Sulama Otomasyonu - Hava tahmini + toprak nem + ürün tipi ile otomatik karar."""

from __future__ import annotations

import logging
from datetime import UTC
from datetime import datetime
from datetime import timedelta
from typing import Any
from typing import cast

from app.database import db
from app.services.websocket import broadcast_to_user

logger = logging.getLogger(__name__)

# Ürün türlerine göre ideal sulama aralıkları (toprak nem %)
CROP_IRRIGATION_THRESHOLDS: dict[str, dict[str, float]] = {
    "buğday": {"min": 35, "max": 55, "ideal": 45},
    "mısır": {"min": 45, "max": 65, "ideal": 55},
    "domates": {"min": 55, "max": 75, "ideal": 65},
    "patates": {"min": 50, "max": 70, "ideal": 60},
    "biber": {"min": 50, "max": 70, "ideal": 60},
    "salatalık": {"min": 60, "max": 80, "ideal": 70},
}

# Yağmur ihtimali eşiği (% üzerindeyse sulama iptal)
RAIN_PROBABILITY_THRESHOLD = 40

# Rüzgar hızı eşiği (m/s üzerindeyse sulama iptal - buçaklama)
WIND_SPEED_THRESHOLD = 8.0


def get_crop_threshold(crop_type: str) -> dict[str, float]:
    """Ürün tipi için sulama eşik değerlerini döndürür."""
    return CROP_IRRIGATION_THRESHOLDS.get(
        crop_type.lower(), {"min": 40, "max": 60, "ideal": 50}
    )


def evaluate_irrigation_need(
    field_id: str,
    crop_type: str,
    soil_moisture: float | None = None,
    temperature: float | None = None,
    humidity: float | None = None,
    weather_forecast: list[dict[str, Any]] | None = None,
    user_id: str | None = None,
) -> dict[str, Any]:
    """Sulama ihtiyacını değerlendirir ve otomatik karar verir.

    Args:
        field_id: Tarla kimliği
        crop_type: Ürün tipi
        soil_moisture: Mevcut toprak nemi (%)
        temperature: Mevcut sıcaklık (°C)
        humidity: Mevcut nem (%)
        weather_forecast: Hava tahmini listesi
        user_id: Kararı üreten kullanıcı (varsa yalnız ona yayın yapılır)

    Returns:
        Sulama kararı ve detayları
    """
    threshold = get_crop_threshold(crop_type)
    now = datetime.now(UTC).replace(tzinfo=None)

    # Sensör verisi yoksa son 1 saatlik ortalamayı al
    if soil_moisture is None:
        latest = db.sensor_readings.find_one(
            {"metadata.field_id": field_id},
            sort=[("timestamp", -1)],
        )
        if latest:
            soil_moisture = latest.get("soil_moisture")
            temperature = temperature or latest.get("temperature")
            humidity = humidity or latest.get("humidity")

    soil_moisture = soil_moisture or 50.0
    temperature = temperature or 22.0
    humidity = humidity or 60.0

    # Hava tahmini kontrolü
    rain_expected = False
    rain_probability = 0.0
    max_wind_speed = 0.0

    if weather_forecast:
        for item in weather_forecast[:8]:  # Sonraki 24 saat (3 saatlik aralık)
            pop = item.get("pop", 0) or item.get("rain_probability", 0)
            rain_probability = max(rain_probability, pop)
            wind = item.get("wind_speed", 0) or 0
            max_wind_speed = max(max_wind_speed, wind)
            if pop >= RAIN_PROBABILITY_THRESHOLD / 100:
                rain_expected = True

    # Karar mantığı
    should_irrigate = False
    reasons: list[str] = []
    priority = "low"

    # 1. Yağmur bekleniyorsa sulama iptal
    if rain_expected:
        should_irrigate = False
        reasons.append(f"Yağmur bekleniyor (ihtimal: %{rain_probability * 100:.0f})")
        priority = "low"
    # 2. Rüzgar çok yüksekse sulama iptal (buçaklama riski)
    elif max_wind_speed > WIND_SPEED_THRESHOLD:
        should_irrigate = False
        reasons.append(
            f"Rüzgar hızı yüksek ({max_wind_speed:.1f} m/s), sulama erteleniyor"
        )
        priority = "medium"
    # 3. Toprak nemi minimum eşiğin altındaysa sulama gerekli
    elif soil_moisture < threshold["min"]:
        should_irrigate = True
        reasons.append(
            f"Toprak nemi düşük (%{soil_moisture:.0f} < %{threshold['min']:.0f})"
        )
        priority = "high" if soil_moisture < threshold["min"] - 10 else "medium"
    # 4. Toprak nemi ideal seviyenin üzerindeyse sulama gerekmez
    elif soil_moisture > threshold["max"]:
        should_irrigate = False
        reasons.append(
            f"Toprak nemi yeterli (%{soil_moisture:.0f} > %{threshold['max']:.0f})"
        )
        priority = "low"
    # 5. Sıcaklık çok yüksek ve nem düşükse acil sulama
    elif temperature > 32 and humidity < 40:
        should_irrigate = True
        reasons.append(
            f"Aşırı sıcaklık ({temperature:.1f}°C) ve kuru hava (%{humidity:.0f})"
        )
        priority = "high"
    else:
        should_irrigate = False
        reasons.append("Koşullar uygun, sulama gerekmiyor")
        priority = "low"

    # Sulama süresi tahmini (dakika)
    if should_irrigate:
        deficit = max(threshold["ideal"] - soil_moisture, 0)
        duration_minutes = round(deficit * 2.5)  # Her %1 için ~2.5 dakika
        duration_minutes = max(10, min(duration_minutes, 120))  # 10-120 dakika arası
    else:
        duration_minutes = 0

    decision = {
        "field_id": field_id,
        "crop_type": crop_type,
        "should_irrigate": should_irrigate,
        "priority": priority,
        "duration_minutes": duration_minutes,
        "soil_moisture": round(soil_moisture, 1),
        "temperature": round(temperature, 1),
        "humidity": round(humidity, 1),
        "rain_expected": rain_expected,
        "rain_probability": round(rain_probability * 100, 1),
        "max_wind_speed": round(max_wind_speed, 1),
        "threshold_min": threshold["min"],
        "threshold_max": threshold["max"],
        "threshold_ideal": threshold["ideal"],
        "reasons": reasons,
        "decision_made_at": now.isoformat(),
    }

    # Veritabanına kaydet
    db.irrigation_decisions.insert_one(
        {
            **decision,
            "user_id": user_id,
            "_created_at": now,
        }
    )

    # WebSocket ile yalnız kararı üreten kullanıcıya yayın yap
    if user_id:
        try:
            broadcast_to_user(
                user_id,
                "irrigation_decision",
                {"field_id": field_id, "decision": decision},
            )
        except (ConnectionError, TimeoutError) as exc:
            logger.warning("WebSocket broadcast hatası: %s", exc)

        # Yüksek öncelikliyse alert gönder
        if should_irrigate and priority == "high":
            try:
                broadcast_to_user(
                    user_id,
                    "alert",
                    {
                        "field_id": field_id,
                        "message": f"Akıllı sulama önerisi: {'; '.join(reasons)}",
                        "severity": "high",
                        "type": "irrigation",
                        "data": decision,
                    },
                )
            except (ConnectionError, TimeoutError) as exc:
                logger.warning("Alert broadcast hatası: %s", exc)

    return decision


def get_latest_decision(
    field_id: str, user_id: str | None = None
) -> dict[str, Any] | None:
    """Tarla için son sulama kararını döndürür (user_id verilirse onunkini)."""
    query: dict[str, Any] = {"field_id": field_id}
    if user_id is not None:
        query["user_id"] = user_id
    doc = db.irrigation_decisions.find_one(
        query,
        sort=[("_created_at", -1)],
    )
    if doc:
        doc["_id"] = str(doc["_id"])
        if "_created_at" in doc:
            doc["_created_at"] = doc["_created_at"].isoformat()
    return cast(dict[str, Any] | None, doc)


def get_decision_history(
    field_id: str, days: int = 7, user_id: str | None = None
) -> list[dict[str, Any]]:
    """Tarla için son N günlük sulama karar geçmişi (user_id verilirse onunkini)."""
    since = datetime.now(UTC).replace(tzinfo=None) - timedelta(days=days)
    query: dict[str, Any] = {
        "field_id": field_id,
        "_created_at": {"$gte": since},
    }
    if user_id is not None:
        query["user_id"] = user_id
    cursor = db.irrigation_decisions.find(query).sort("_created_at", -1)
    results = []
    for doc in cursor:
        doc["_id"] = str(doc["_id"])
        if "_created_at" in doc:
            doc["_created_at"] = doc["_created_at"].isoformat()
        results.append(doc)
    return results


def run_auto_irrigation_check() -> list[dict[str, Any]]:
    """Tüm aktif tarla için otomatik sulama kontrolünü çalıştırır.

    Bu fonksiyon APScheduler ile periyodik olarak çağrılabilir.
    """
    decisions = []

    # Aktif cihazlara sahip tarlaları ve sahiplerini bul
    devices = list(db.devices.find({"status": "active"}))
    field_user_ids: dict[str, str] = {}
    for device in devices:
        device_field_id = device.get("field_id")
        device_user_id = device.get("user_id")
        if device_field_id and device_user_id:
            field_user_ids[str(device_field_id)] = str(device_user_id)
    field_ids = list(field_user_ids)

    for field_id in field_ids:
        # Tarla için ürün tipini bul (cihaz kayıtından veya varsayılan)
        crop_type = "buğday"  # varsayılan
        latest_reading = db.sensor_readings.find_one(
            {"metadata.field_id": field_id},
            sort=[("timestamp", -1)],
        )
        if latest_reading:
            crop_type = latest_reading.get("metadata", {}).get("crop_type", crop_type)

        # Hava tahmini al (şehir bazlı, burada basit bir mock)
        # Gerçek implementasyonda app.weather.services.get_forecast_by_city kullanılabilir
        weather_forecast = None

        decision = evaluate_irrigation_need(
            field_id=field_id,
            crop_type=crop_type,
            weather_forecast=weather_forecast,
            user_id=field_user_ids.get(field_id),
        )
        decisions.append(decision)

    logger.info("Otomatik sulama kontrolü tamamlandı: %d karar", len(decisions))
    return decisions
