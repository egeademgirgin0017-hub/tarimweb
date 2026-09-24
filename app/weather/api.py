"""
Hava Durumu API Servisi
========================
OpenWeatherMap entegrasyonu + Circuit Breaker koruması.
"""

from datetime import UTC
from datetime import datetime
from datetime import timedelta

import requests
from flask import Blueprint
from flask import jsonify
from flask import request
from requests import RequestException

from app.core.config import Config
from app.core.security import user_auth_required
from app.database import db
from app.services.circuit_breaker import CircuitBreaker
from app.services.circuit_breaker import CircuitBreakerOpen

weather_api_bp = Blueprint("weather_api", __name__, url_prefix="/api/weather")

# Circuit Breaker instance'ları
_weather_circuit = CircuitBreaker(
    name="weather_current",
    failure_threshold=3,
    recovery_timeout=30.0,
    expected_exceptions=(requests.RequestException,),
)
_forecast_circuit = CircuitBreaker(
    name="weather_forecast",
    failure_threshold=3,
    recovery_timeout=30.0,
    expected_exceptions=(requests.RequestException,),
)


class WeatherAPIError(Exception):
    """OpenWeatherMap servisinin hata döndürmesi durumu (4xx/5xx)."""

    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def _check_response(response, label: str) -> None:
    """HTTP durum kodunu doğrula; hata varsa WeatherAPIError fırlat.

    4xx → 400 (istemci kaynaklı hata: geçersiz/eksik şehir vb.)
    5xx → 502 (upstream servis geçici olarak kullanılamıyor)
    """
    status = getattr(response, "status_code", 200)
    if status < 400:
        return

    detail = ""
    try:
        payload = response.json()
        if isinstance(payload, dict):
            detail = payload.get("message", "") or ""
    except (
        ValueError,
        TypeError,
        AttributeError,
    ):  # pragma: no cover - JSON olmayan hata gövdesi
        detail = ""

    suffix = f": {detail}" if detail else ""
    if status >= 500:
        raise WeatherAPIError(
            f"{label} servisi gecici olarak kullanilamiyor ({status}){suffix}",
            status_code=502,
        )
    raise WeatherAPIError(
        f"{label} istegi basarisiz ({status}){suffix}", status_code=400
    )


def _fetch_weather(url, params, timeout=5):
    """OpenWeatherMap API'ine request gönder (circuit breaker ile)."""
    response = _weather_circuit.call(requests.get, url, params=params, timeout=timeout)
    _check_response(response, "Hava durumu")
    return response.json()


def _fetch_forecast(url, params, timeout=5):
    """OpenWeatherMap forecast API'ine request gönder (circuit breaker ile)."""
    response = _forecast_circuit.call(requests.get, url, params=params, timeout=timeout)
    _check_response(response, "Tahmin")
    return response.json()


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

        data = _fetch_weather(url, params)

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
    except WeatherAPIError as e:
        return jsonify({"error": e.message}), e.status_code
    except (
        RequestException,
        CircuitBreakerOpen,
        KeyError,
        IndexError,
        TypeError,
        ValueError,
        AttributeError,
    ) as e:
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
                        datetime.now(UTC)
                        .replace(tzinfo=None)
                        .replace(hour=12, minute=0)
                        + timedelta(days=i)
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

        data = _fetch_forecast(url, params)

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
    except WeatherAPIError as e:
        return jsonify({"error": e.message}), e.status_code
    except (
        RequestException,
        CircuitBreakerOpen,
        KeyError,
        IndexError,
        TypeError,
        ValueError,
        AttributeError,
    ) as e:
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

    history = list(
        db.weather_history.find({"city": city, "timestamp": {"$gte": since}}).sort(
            "timestamp", -1
        )
    )

    for h in history:
        h["_id"] = str(h["_id"])
        if "timestamp" in h:
            h["timestamp"] = h["timestamp"].isoformat()

    return jsonify({"city": city, "history": history, "count": len(history)}), 200
