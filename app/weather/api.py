"""
Hava Durumu API Servisi
========================
OpenWeatherMap entegrasyonu.
"""

from datetime import UTC, datetime

from flask import Blueprint, jsonify, request
import requests

from app.core.config import Config
from app.core.security import user_auth_required
from app.database import db

weather_api_bp = Blueprint("weather_api", __name__, url_prefix="/api/weather")


@weather_api_bp.route("/current", methods=["GET"])
@user_auth_required
def get_current_weather():
    """Mevcut hava durumu."""
    city = request.args.get("city", "Istanbul")

    if not Config.WEATHER_API_KEY:
        # Mock data
        return (
            jsonify(
                {
                    "city": city,
                    "temperature": 25,
                    "humidity": 60,
                    "description": "Güneşli",
                    "wind_speed": 5,
                    "timestamp": datetime.now(UTC).replace(tzinfo=None).isoformat(),
                }
            ),
            200,
        )

    try:
        url = f"{Config.WEATHER_API_URL}/weather"
        params = {
            "q": city,
            "appid": Config.WEATHER_API_KEY,
            "units": "metric",
            "lang": "tr",
        }

        response = requests.get(url, params=params, timeout=5)
        data = response.json()

        if response.status_code != 200:
            return jsonify({"error": "Hava durumu alınamadı"}), 400

        return (
            jsonify(
                {
                    "city": data["name"],
                    "temperature": data["main"]["temp"],
                    "humidity": data["main"]["humidity"],
                    "description": data["weather"][0]["description"],
                    "wind_speed": data["wind"]["speed"],
                    "timestamp": datetime.now(UTC).replace(tzinfo=None).isoformat(),
                }
            ),
            200,
        )
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@weather_api_bp.route("/forecast", methods=["GET"])
@user_auth_required
def get_forecast():
    """5 günlük hava durumu tahmini."""
    city = request.args.get("city", "Istanbul")

    if not Config.WEATHER_API_KEY:
        # Mock data
        forecast = []
        for i in range(5):
            forecast.append(
                {
                    "date": (
                        datetime.now(UTC).replace(tzinfo=None).replace(hour=12, minute=0)
                        + __import__("datetime").timedelta(days=i)
                    ).isoformat(),
                    "temperature": 25 + i,
                    "humidity": 60 - i * 2,
                    "description": "Parçalı bulutlu",
                }
            )
        return jsonify({"city": city, "forecast": forecast}), 200

    try:
        url = f"{Config.WEATHER_API_URL}/forecast"
        params = {
            "q": city,
            "appid": Config.WEATHER_API_KEY,
            "units": "metric",
            "lang": "tr",
        }

        response = requests.get(url, params=params, timeout=5)
        data = response.json()

        if response.status_code != 200:
            return jsonify({"error": "Tahmin alınamadı"}), 400

        forecast = []
        for item in data["list"][:5]:
            forecast.append(
                {
                    "date": item["dt_txt"],
                    "temperature": item["main"]["temp"],
                    "humidity": item["main"]["humidity"],
                    "description": item["weather"][0]["description"],
                }
            )

        return jsonify({"city": data["city"]["name"], "forecast": forecast}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@weather_api_bp.route("/history", methods=["GET"])
@user_auth_required
def get_weather_history():
    """Geçmiş hava durumu verileri."""
    city = request.args.get("city", "Istanbul")
    days = min(int(request.args.get("days", 7)), 30)

    # Veritabanından geçmiş verileri al
    from datetime import timedelta

    since = datetime.now(UTC).replace(tzinfo=None) - timedelta(days=days)

    history = list(db.weather_history.find({"city": city, "timestamp": {"$gte": since}}).sort("timestamp", -1))

    for h in history:
        h["_id"] = str(h["_id"])
        if "timestamp" in h:
            h["timestamp"] = h["timestamp"].isoformat()

    return jsonify({"city": city, "history": history, "count": len(history)}), 200
