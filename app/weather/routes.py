"""Hava durumu API route'lari.

Koordinat bazli endpoint'ler `app.services.weather` kullanir.
Sehir bazli endpoint'ler `app.weather.services` kullanir.
"""

from flask import Blueprint
from flask import current_app
from flask import jsonify
from flask import request

from app.core.security import user_auth_required
from app.services.weather import get_forecast_by_coords
from app.services.weather import get_irrigation_advice
from app.services.weather import get_weather_by_coords
from app.weather.services import get_forecast as get_forecast_by_city
from app.weather.services import get_irrigation_advice_by_city
from app.weather.services import get_weather as get_weather_by_city

weather_bp = Blueprint("weather", __name__, url_prefix="/api/weather")


@weather_bp.route("/current", methods=["GET"])
@user_auth_required
def current_weather():
    """Guncel hava durumu (koordinat bazli).
    ---
    tags:
      - Hava Durumu
    parameters:
      - name: lat
        in: query
        type: number
        required: true
      - name: lon
        in: query
        type: number
        required: true
    responses:
      200:
        description: Hava durumu verisi
      400:
        description: Eksik parametre veya API hatasi
    """
    lat = request.args.get("lat", type=float)
    lon = request.args.get("lon", type=float)

    if lat is None or lon is None:
        return jsonify({"error": "lat ve lon parametreleri gerekli"}), 400

    result = get_weather_by_coords(lat, lon)
    if result.get("success"):
        return jsonify(result), 200
    return jsonify(result), 400


@weather_bp.route("/current-by-city", methods=["GET"])
@user_auth_required
def current_weather_by_city():
    """Guncel hava durumu (sehir bazli).
    ---
    tags:
      - Hava Durumu
    parameters:
      - name: city
        in: query
        type: string
        required: true
    responses:
      200:
        description: Hava durumu verisi
      400:
        description: Eksik parametre veya API hatasi
    """
    city = request.args.get("city", type=str)
    if not city:
        return jsonify({"error": "city parametresi gerekli"}), 400

    api_key = current_app.config.get("WEATHER_API_KEY", "")
    result = get_weather_by_city(city, api_key)
    if result.get("success"):
        return jsonify(result), 200
    return jsonify(result), 400


@weather_bp.route("/forecast", methods=["GET"])
@user_auth_required
def forecast():
    """5 gunluk hava tahmini (koordinat bazli).
    ---
    tags:
      - Hava Durumu
    parameters:
      - name: lat
        in: query
        type: number
        required: true
      - name: lon
        in: query
        type: number
        required: true
      - name: days
        in: query
        type: integer
        required: false
        default: 5
    responses:
      200:
        description: Tahmin verisi
      400:
        description: Eksik parametre veya API hatasi
    """
    lat = request.args.get("lat", type=float)
    lon = request.args.get("lon", type=float)
    days = request.args.get("days", 5, type=int)

    if lat is None or lon is None:
        return jsonify({"error": "lat ve lon parametreleri gerekli"}), 400

    result = get_forecast_by_coords(lat, lon, days)
    if result.get("success"):
        return jsonify(result), 200
    return jsonify(result), 400


@weather_bp.route("/forecast-by-city", methods=["GET"])
@user_auth_required
def forecast_by_city():
    """5 gunluk tahmin (sehir bazli).
    ---
    tags:
      - Hava Durumu
    parameters:
      - name: city
        in: query
        type: string
        required: true
      - name: days
        in: query
        type: integer
        required: false
        default: 5
    responses:
      200:
        description: Tahmin verisi
      400:
        description: Eksik parametre veya API hatasi
    """
    city = request.args.get("city", type=str)
    days = request.args.get("days", 5, type=int)
    if not city:
        return jsonify({"error": "city parametresi gerekli"}), 400

    api_key = current_app.config.get("WEATHER_API_KEY", "")
    result = get_forecast_by_city(city, api_key, days)
    if result.get("success"):
        return jsonify(result), 200
    return jsonify(result), 400


@weather_bp.route("/irrigation-advice", methods=["GET"])
@user_auth_required
def irrigation_advice():
    """Sulama onerisi (koordinat + toprak nemi).
    ---
    tags:
      - Hava Durumu
    parameters:
      - name: lat
        in: query
        type: number
        required: true
      - name: lon
        in: query
        type: number
        required: true
      - name: soil_moisture
        in: query
        type: number
        required: false
    responses:
      200:
        description: Hava durumu + sulama onerisi
      400:
        description: Eksik parametre
    """
    lat = request.args.get("lat", type=float)
    lon = request.args.get("lon", type=float)
    soil_moisture = request.args.get("soil_moisture", type=float)

    if lat is None or lon is None:
        return jsonify({"error": "lat ve lon parametreleri gerekli"}), 400

    weather = get_weather_by_coords(lat, lon)
    advice = get_irrigation_advice(weather, soil_moisture)

    return jsonify({"weather": weather, "irrigation": advice}), 200


@weather_bp.route("/irrigation-advice-by-city", methods=["GET"])
@user_auth_required
def irrigation_advice_by_city():
    """Sulama onerisi (sehir bazli).
    ---
    tags:
      - Hava Durumu
    parameters:
      - name: city
        in: query
        type: string
        required: true
    responses:
      200:
        description: Sulama onerisi
      400:
        description: Eksik parametre
    """
    city = request.args.get("city", type=str)
    if not city:
        return jsonify({"error": "city parametresi gerekli"}), 400

    api_key = current_app.config.get("WEATHER_API_KEY", "")
    advice = get_irrigation_advice_by_city(city, api_key)

    return jsonify(advice), 200
