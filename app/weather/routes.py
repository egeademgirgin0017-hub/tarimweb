"""Hava durumu API route'ları."""
from flask import Blueprint, request, jsonify, current_app
from app.core.security import user_auth_required
from app.services.weather import get_weather_by_coords, get_forecast_by_coords, get_irrigation_advice

weather_bp = Blueprint("weather", __name__, url_prefix="/api/weather")


@weather_bp.route("/current", methods=["GET"])
@user_auth_required
def current_weather():
    """Güncel hava durumu."""
    lat = request.args.get("lat", type=float)
    lon = request.args.get("lon", type=float)
    
    if lat is None or lon is None:
        return jsonify({"error": "lat ve lon parametreleri gerekli"}), 400
    
    result = get_weather_by_coords(lat, lon)
    if result.get("success"):
        return jsonify(result), 200
    return jsonify(result), 400


@weather_bp.route("/forecast", methods=["GET"])
@user_auth_required
def forecast():
    """5 günlük hava tahmini."""
    lat = request.args.get("lat", type=float)
    lon = request.args.get("lon", type=float)
    days = request.args.get("days", 5, type=int)
    
    if lat is None or lon is None:
        return jsonify({"error": "lat ve lon parametreleri gerekli"}), 400
    
    result = get_forecast_by_coords(lat, lon, days)
    if result.get("success"):
        return jsonify(result), 200
    return jsonify(result), 400


@weather_bp.route("/irrigation-advice", methods=["GET"])
@user_auth_required
def irrigation_advice():
    """Sulama önerisi."""
    lat = request.args.get("lat", type=float)
    lon = request.args.get("lon", type=float)
    soil_moisture = request.args.get("soil_moisture", type=float)
    
    if lat is None or lon is None:
        return jsonify({"error": "lat ve lon parametreleri gerekli"}), 400
    
    weather = get_weather_by_coords(lat, lon)
    advice = get_irrigation_advice(weather, soil_moisture)
    
    return jsonify({
        "weather": weather,
        "irrigation": advice
    }), 200