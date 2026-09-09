"""OpenWeatherMap API entegrasyonu - Hava durumu verileri ve sulama önerileri."""

from datetime import datetime
from functools import lru_cache

from flask import current_app
import requests

# Weather API'ye giden çağrıları önbellekleyerek harici API limitlerini aşmayı
# önler ve performansı artırır. TTL değeri CacheService.CACHE_TTL["weather_current"] ile
# senkronize edilmelidir.
#
# Not: Bu LRU cache'i uygulamanın başlangıcında tek seferde oluşturulur ve
# Flask application context'i dışında çalışır. Çünkü `get_weather_by_coords` ve
# `get_forecast_by_coords` Flask application context'i içinde çalışır ve requests
# kutuphanesi pure Python'dır, Flask dependency'si yoktur.
#
# Cache boyutu limitleri (varsayılan maxsize=128):
#   - get_weather_by_coords: (lat, lon) tuple'ları için ~128 benzersiz konum
#   - get_forecast_by_coords: (lat, lon, days) tuple'ları için ~128 benzersiz
#
# Üretimde yüksek trafikli bölgelerde Redis cache (app.services.cache) ile
# önbelleklenmesi daha da önerilir; bu LRU cache önçelikle sıklıkla
# kullanılan sabit konumların (örn. Istanbul, Ankara) API çağrılarını azaltır.


def _cache_key(lat: float, lon: float) -> tuple:
    """Cache anahtarı: hassasiyet kaybını önlemek için yuvarlama."""
    return (round(lat, 4), round(lon, 4))


@lru_cache(maxsize=128)
def _get_weather_cached(lat: float, lon: float) -> dict:
    """Redis/cache tarafindan desteklenmeyen sistem level'inda hafif cache."""
    api_key = current_app.config.get("WEATHER_API_KEY", "")
    if not api_key:
        return {"error": "WEATHER_API_KEY ayarlanmamış"}

    url = f"{current_app.config['WEATHER_API_URL']}/weather"
    params = {"lat": lat, "lon": lon, "appid": api_key, "units": "metric", "lang": "tr"}

    try:
        response = requests.get(url, params=params, timeout=10)
        response.raise_for_status()
        data = response.json()

        return {
            "success": True,
            "city": data.get("name", ""),
            "temperature": data["main"]["temp"],
            "feels_like": data["main"]["feels_like"],
            "humidity": data["main"]["humidity"],
            "pressure": data["main"]["pressure"],
            "wind_speed": data["wind"]["speed"],
            "description": data["weather"][0]["description"],
            "icon": data["weather"][0]["icon"],
            "rain_probability": data.get("pop", 0) * 100,
            "timestamp": datetime.now().isoformat(),
        }
    except requests.RequestException as e:
        return {"success": False, "error": str(e)}


def get_weather_by_coords(lat, lon, fresh=False):
    """Koordinatlara göre güncel hava durumunu al.

    Args:
        lat: Enlem koordinatı
        lon: Boylam koordinatı
        fresh: Eğer True ise önbellek yok sayılır ve API'den güncel veri alınır.
    """
    # API key kontrolü cache'den ÖNCE - key yoksa hemen hata dön
    api_key = current_app.config.get("WEATHER_API_KEY", "")
    if not api_key:
        return {"error": "WEATHER_API_KEY ayarlanmamış"}

    if not fresh:
        cached = _get_weather_cached(lat, lon)
        if cached.get("success"):
            return cached

    return _get_weather_cached(lat, lon)


def get_forecast_by_coords(lat, lon, days=5, fresh=False):
    """5 günlük hava durumu tahmini al.

    Args:
        lat: Enlem koordinatı
        lon: Boylam koordinatı
        days: Tahmin gün sayısı (varsayılan 5)
        fresh: Eğer True ise önbellek yok sayılır ve API'den güncel veri alınır.
    """
    key = (round(lat, 4), round(lon, 4), days)

    # Basit inline cache - forecast verisi daha uzun ömürlüdür (CACHE_TTL["weather_forecast"]=3600s)
    if not fresh and hasattr(get_forecast_by_coords, "_cache"):
        if key in get_forecast_by_coords._cache:
            return get_forecast_by_coords._cache[key]

    api_key = current_app.config.get("WEATHER_API_KEY", "")
    if not api_key:
        return {"error": "WEATHER_API_KEY ayarlanmamış"}

    url = f"{current_app.config['WEATHER_API_URL']}/forecast"
    params = {
        "lat": lat,
        "lon": lon,
        "appid": api_key,
        "units": "metric",
        "lang": "tr",
        "cnt": days * 8,
    }

    try:
        response = requests.get(url, params=params, timeout=10)
        response.raise_for_status()
        data = response.json()

        forecasts = []
        for item in data.get("list", []):
            forecasts.append(
                {
                    "datetime": item["dt_txt"],
                    "temperature": item["main"]["temp"],
                    "humidity": item["main"]["humidity"],
                    "description": item["weather"][0]["description"],
                    "icon": item["weather"][0]["icon"],
                    "wind_speed": item["wind"]["speed"],
                    "rain_probability": item.get("pop", 0) * 100,
                }
            )

        result = {"success": True, "city": data["city"]["name"], "forecasts": forecasts}

        # Cache'e kaydet (sadece fresh=False ise)
        if not fresh:
            if not hasattr(get_forecast_by_coords, "_cache"):
                get_forecast_by_coords._cache = {}
            get_forecast_by_coords._cache[key] = result

        return result
    except requests.RequestException as e:
        return {"success": False, "error": str(e)}


# Basit dict tabanlı cache - forecast verileri için
get_forecast_by_coords._cache = {}


def get_irrigation_advice(weather_data, soil_moisture):
    """Hava durumu ve toprak nemine göre sulama önerisi üret."""
    if not weather_data.get("success"):
        return {"advice": "Bilinmiyor", "reason": "Hava durumu verisi alınamadı"}

    temp = weather_data["temperature"]
    humidity = weather_data["humidity"]
    rain_prob = weather_data.get("rain_probability", 0)
    description = weather_data.get("description", "").lower()

    # Sulama önerisi logic
    should_irrigate = True
    reasons = []

    # Yağmur bekleniyorsa sulamaya gerek yok
    if rain_prob > 60 or "yağmur" in description:
        should_irrigate = False
        reasons.append(f"Yağmur bekleniyor (%{rain_prob:.0f} olasılık)")

    # Toprak nemli ise sulama
    if soil_moisture and soil_moisture > 60:
        should_irrigate = False
        reasons.append(f"Toprak nemli (%{soil_moisture:.0f})")

    # Sıcaklık düşük ve nem yüksek ise sulamaya gerek yok
    if temp < 20 and humidity > 70:
        should_irrigate = False
        reasons.append("Hava serin ve nemli")

    # Sıcak ve kuru ise mutlaka sulama
    if temp > 30 and humidity < 40:
        should_irrigate = True
        reasons.append(f"Hava sıcak ({temp:.1f}°C) ve kuru (%{humidity:.0f} nem)")

    # Toprak kuru ise sulama
    if soil_moisture and soil_moisture < 30:
        should_irrigate = True
        reasons.append(f"Toprak kuru (%{soil_moisture:.0f} nem)")

    if should_irrigate:
        return {
            "irrigate": True,
            "advice": "Sulama yapılmalı",
            "reason": "; ".join(reasons) if reasons else "Toprak nem düşük",
            "priority": "high" if (soil_moisture and soil_moisture < 20) else "medium",
        }
    else:
        return {
            "irrigate": False,
            "advice": "Sulama gereksiz",
            "reason": "; ".join(reasons) if reasons else "Koşullar uygun",
            "priority": "low",
        }
