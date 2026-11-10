"""Hava durumu API route'lari.

Koordinat bazli endpoint'ler `app.services.weather` kullanir.
Sehir bazli endpoint'ler `app.weather.services` kullanir.
"""

from flask import Blueprint
from flask import current_app
from flask import jsonify
from flask import request

from app import limiter
from app.core.security import user_auth_required
from app.services.weather import get_forecast_by_coords
from app.services.weather import get_irrigation_advice
from app.services.weather import get_weather_by_coords
from app.services.weather_collector import collect_weather_for_all_cities
from app.services.weather_collector import collect_weather_for_city
from app.services.weather_collector import export_weather_to_jsonl
from app.services.weather_collector import get_weather_history_from_db
from app.weather.services import get_forecast as get_forecast_by_city
from app.weather.services import get_irrigation_advice_by_city
from app.weather.services import get_weather as get_weather_by_city
from app.weather.turkish_cities import get_all_cities
from app.weather.turkish_cities import get_city_coords

weather_bp = Blueprint("weather", __name__, url_prefix="/api/weather")

# /collect endpointleri 1 çağrı/dakika ile kullanıcı bazlı sınırlı (Flask-Limiter, Redis storage).


# _collect_rate_limit ve COLLECT_MIN_INTERVAL global dict kaldırıldı;
# rate limit artık Flask-Limiter (@limiter.limit) ile yönetiliyor.


# _collect_limit_decorator kaldırıldı; @limiter.limit("1 per minute") kullanılıyor.










def _validate_lat_lon(lat, lon) -> tuple[bool, str | None]:
    """Koordinat aralığını doğrular. (gecerli, hata_mesaji) döner."""
    if lat is None or lon is None:
        return False, "lat ve lon parametreleri gerekli"
    if not (-90.0 <= lat <= 90.0):
        return False, "lat -90 ile 90 arasında olmalı"
    if not (-180.0 <= lon <= 180.0):
        return False, "lon -180 ile 180 arasında olmalı"
    return True, None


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

    gecerli, hata = _validate_lat_lon(lat, lon)
    if not gecerli:
        return jsonify({"error": hata}), 400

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

    gecerli, hata = _validate_lat_lon(lat, lon)
    if not gecerli:
        return jsonify({"error": hata}), 400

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

    gecerli, hata = _validate_lat_lon(lat, lon)
    if not gecerli:
        return jsonify({"error": hata}), 400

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


@weather_bp.route("/cities", methods=["GET"])
@user_auth_required
def list_turkish_cities():
    """Turkiye'deki tum illerin koordinatlarini dondur."""
    cities = get_all_cities()
    return jsonify({"cities": cities, "count": len(cities)}), 200


@weather_bp.route("/collect", methods=["POST"])
@user_auth_required
@limiter.limit("1 per minute")
def collect_all_weather():
    """Tum Turk iller icin hava durumunu toplayip kaydet (manuel tetikleme)."""
    fresh = request.args.get("fresh", "true").lower() == "true"
    result = collect_weather_for_all_cities(fresh=fresh)
    status_code = 200 if result.get("success") else 400
    return jsonify(result), status_code


@weather_bp.route("/collect/<city_key>", methods=["POST"])
@user_auth_required
@limiter.limit("1 per minute")
def collect_city_weather(city_key):
    """Belirli bir il icin hava durumunu toplayip kaydet."""
    fresh = request.args.get("fresh", "true").lower() == "true"
    city_info = get_city_coords(city_key)
    if not city_info:
        return jsonify({"error": f"Il bulunamadi: {city_key}"}), 404

    result = collect_weather_for_city(city_key, fresh=fresh)
    status_code = 200 if result.get("success") else 400
    return jsonify(result), status_code


@weather_bp.route("/export", methods=["POST"])
@user_auth_required
def export_weather():
    """Hava verilerini JSONL dosyasina aktar (AI/sistem icin)."""
    try:
        days = int(request.args.get("days", 30))
    except (TypeError, ValueError):
        return jsonify({"error": "days sayisal olmali"}), 400
    if days < 1:
        return jsonify({"error": "days en az 1 olmali"}), 400
    days = min(days, 365)

    output_path = export_weather_to_jsonl(days=days)
    return jsonify(
        {
            "success": True,
            "output_path": output_path,
            "days": days,
        }
    ), 200


@weather_bp.route("/history", methods=["GET"])
@user_auth_required
def weather_history():
    """Veritabanindan gecmis hava durumu verilerini dondur (AI/sistem icin)."""
    city_key = request.args.get("city_key", type=str)
    city_name = request.args.get("city", type=str)
    try:
        days = int(request.args.get("days", 7))
    except (TypeError, ValueError):
        return jsonify({"error": "days sayisal olmali"}), 400
    if days < 1:
        return jsonify({"error": "days en az 1 olmali"}), 400
    days = min(days, 30)

    history = get_weather_history_from_db(
        city_key=city_key, city_name=city_name, days=days
    )
    return jsonify(
        {
            "count": len(history),
            "days": days,
            "history": history,
        }
    ), 200


