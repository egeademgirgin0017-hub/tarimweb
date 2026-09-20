"""Weather service - sehir bazli OpenWeatherMap entegrasyonu.

Koordinat bazli fonksiyonlar icin `app.services.weather` modulu kullanilir.
Bu modul sehir ismiyle sorgu yapan yardimci fonksiyonlari icerir.
"""

import logging
from datetime import datetime

import requests

logger = logging.getLogger(__name__)

OPENWEATHERMAP_BASE = "https://api.openweathermap.org/data/2.5"


def get_weather(city: str, api_key: str) -> dict:
    """Belirli bir sehir icin anlik hava durumu.

    Args:
        city: Sehir ismi (TR).
        api_key: OpenWeatherMap API anahtari.

    Returns:
        Hava durumu verileri (dict). Basariliysa "success": True icerir.
    """
    url = f"{OPENWEATHERMAP_BASE}/weather"
    params = {"q": city, "appid": api_key, "units": "metric", "lang": "tr"}

    try:
        resp = requests.get(url, params=params, timeout=10)
        resp.raise_for_status()
        data = resp.json()
        return {
            "success": True,
            "city": data.get("name"),
            "temperature": data["main"]["temp"],
            "feels_like": data["main"]["feels_like"],
            "humidity": data["main"]["humidity"],
            "pressure": data["main"]["pressure"],
            "wind_speed": data["wind"]["speed"],
            "description": data["weather"][0]["description"],
            "icon": data["weather"][0]["icon"],
            "timestamp": datetime.now().isoformat(),
        }
    except requests.exceptions.HTTPError as exc:
        logger.warning("OpenWeatherMap HTTP error for %s: %s", city, exc)
        code = exc.response.status_code if exc.response is not None else "?"
        return {"success": False, "error": f"HTTP hata: {code}", "city": city}
    except requests.exceptions.RequestException as exc:
        logger.warning("OpenWeatherMap baglanti hatasi for %s: %s", city, exc)
        return {"success": False, "error": f"Baglanti hatasi: {exc}", "city": city}


def get_forecast(city: str, api_key: str, days: int = 5) -> dict:
    """Belirtilen gun sayisi icin hava durumu tahmini.

    Args:
        city: Sehir ismi.
        api_key: OpenWeatherMap API anahtari.
        days: Tahmin gun sayisi (1-5, API 3 saatlik aralik verir).

    Returns:
        {"success": True, "city": ..., "forecasts": [...]} veya hata dict'i.
    """
    days = max(1, min(5, days))
    url = f"{OPENWEATHERMAP_BASE}/forecast"
    params = {"q": city, "appid": api_key, "units": "metric", "lang": "tr"}

    try:
        resp = requests.get(url, params=params, timeout=10)
        resp.raise_for_status()
        data = resp.json()["list"]

        results = []
        for item in data[: days * 8]:  # 3 saatlik araliklar
            results.append(
                {
                    "dt": item["dt"],
                    "datetime": datetime.fromtimestamp(item["dt"]).isoformat(),
                    "temperature": item["main"]["temp"],
                    "feels_like": item["main"]["feels_like"],
                    "humidity": item["main"]["humidity"],
                    "pressure": item["main"]["pressure"],
                    "wind_speed": item["wind"]["speed"],
                    "description": item["weather"][0]["description"],
                    "icon": item["weather"][0]["icon"],
                }
            )
        return {"success": True, "city": city, "forecasts": results}
    except requests.exceptions.RequestException as exc:
        logger.warning("OpenWeatherMap forecast hatasi for %s: %s", city, exc)
        return {"success": False, "error": str(exc), "city": city}


def get_irrigation_advice_by_city(city: str, api_key: str) -> dict:
    """Sehir bazli hava durumuna gore sulama onerisi.

    Args:
        city: Sehir ismi.
        api_key: OpenWeatherMap API anahtari.

    Returns:
        Sulama onerisi (dict).
    """
    weather = get_weather(city, api_key)
    if not weather.get("success"):
        return {
            "irrigate": False,
            "advice": "Bilinmiyor",
            "reason": weather.get("error", "Hava durumu verisi alinamadi"),
        }

    temp = weather["temperature"]
    humidity = weather["humidity"]
    desc = weather["description"].lower()

    should_irrigate = True
    reasons = []

    if "yağmur" in desc or "yagmur" in desc:
        should_irrigate = False
        reasons.append("Yagmur bekleniyor/yağıyor")

    if temp > 30 and humidity < 50:
        should_irrigate = True
        reasons.append(f"Hava sicak ({temp:.1f}C) ve kuru (%{humidity:.0f} nem)")
    elif temp > 25 and humidity < 40:
        should_irrigate = True
        reasons.append("Sicak hava, sabah sulamasi onerilir")
    elif humidity > 80:
        should_irrigate = False
        reasons.append(f"Yuksek nem (%{humidity:.0f}), sulama gerekmez")

    if should_irrigate:
        return {
            "city": weather["city"],
            "irrigate": True,
            "advice": "Sulama yapilmali",
            "reason": (
                "; ".join(reasons) if reasons else "Normal kosullar, planli sulama"
            ),
            "priority": "high" if temp > 32 else "medium",
            "details": {
                "temperature": temp,
                "humidity": humidity,
                "wind_speed": weather["wind_speed"],
                "conditions": desc,
            },
        }
    return {
        "city": weather["city"],
        "irrigate": False,
        "advice": "Sulama gereksiz",
        "reason": "; ".join(reasons) if reasons else "Kosullar uygun",
        "priority": "low",
        "details": {
            "temperature": temp,
            "humidity": humidity,
            "wind_speed": weather["wind_speed"],
            "conditions": desc,
        },
    }
