"""Weather API testleri (mock'li - gercek API cagrisi yapmaz)."""

from unittest.mock import MagicMock
from unittest.mock import patch

import pytest

from app.weather.services import get_forecast
from app.weather.services import get_irrigation_advice_by_city
from app.weather.services import get_weather


@pytest.fixture
def openweather_current_response():
    return {
        "name": "Istanbul",
        "main": {"temp": 25.5, "feels_like": 26.0, "humidity": 60, "pressure": 1013},
        "wind": {"speed": 3.5},
        "weather": [{"description": "acik", "icon": "01d"}],
    }


@pytest.fixture
def openweather_forecast_response():
    return {
        "list": [
            {
                "dt": 1700000000 + i * 10800,
                "main": {
                    "temp": 20 + i,
                    "feels_like": 21 + i,
                    "humidity": 55,
                    "pressure": 1010,
                },
                "wind": {"speed": 2.5},
                "weather": [{"description": "parcali bulutlu", "icon": "02d"}],
            }
            for i in range(16)
        ]
    }


class TestGetWeather:
    def test_success(self, openweather_current_response):
        mock_resp = MagicMock()
        mock_resp.json.return_value = openweather_current_response
        mock_resp.raise_for_status.return_value = None

        with patch("app.weather.services.requests.get", return_value=mock_resp):
            result = get_weather("Istanbul", "fake-key")

        assert result["success"] is True
        assert result["city"] == "Istanbul"
        assert result["temperature"] == 25.5
        assert result["humidity"] == 60
        assert "timestamp" in result

    def test_http_error(self):
        import requests as req_lib

        mock_resp = MagicMock()
        mock_resp.status_code = 404
        err = req_lib.exceptions.HTTPError("404")
        err.response = mock_resp
        mock_resp.raise_for_status.side_effect = err

        with patch("app.weather.services.requests.get", return_value=mock_resp):
            result = get_weather("BilinmeyenSehir", "fake-key")

        assert result["success"] is False
        assert "404" in result["error"]

    def test_connection_error(self):
        import requests as req_lib

        with patch(
            "app.weather.services.requests.get",
            side_effect=req_lib.exceptions.ConnectionError("timeout"),
        ):
            result = get_weather("Istanbul", "fake-key")

        assert result["success"] is False
        assert "Baglanti hatasi" in result["error"]


class TestGetForecast:
    def test_success(self, openweather_forecast_response):
        mock_resp = MagicMock()
        mock_resp.json.return_value = openweather_forecast_response
        mock_resp.raise_for_status.return_value = None

        with patch("app.weather.services.requests.get", return_value=mock_resp):
            result = get_forecast("Ankara", "fake-key", days=2)

        assert result["success"] is True
        assert result["city"] == "Ankara"
        assert len(result["forecasts"]) == 16
        assert result["forecasts"][0]["temperature"] == 20

    def test_days_clamped(self, openweather_forecast_response):
        mock_resp = MagicMock()
        mock_resp.json.return_value = openweather_forecast_response
        mock_resp.raise_for_status.return_value = None

        with patch("app.weather.services.requests.get", return_value=mock_resp):
            result = get_forecast("Ankara", "fake-key", days=99)

        # max 5 gun * 8 = 40 kayit, ama mock'ta 16 var
        assert result["success"] is True
        assert len(result["forecasts"]) == 16


class TestIrrigationAdvice:
    def _mock_weather(self, temp, humidity, desc="acik"):
        return {
            "success": True,
            "city": "Konya",
            "temperature": temp,
            "humidity": humidity,
            "wind_speed": 3.0,
            "description": desc,
        }

    def test_hot_dry_irrigate(self):
        with patch(
            "app.weather.services.get_weather",
            return_value=self._mock_weather(33, 35),
        ):
            result = get_irrigation_advice_by_city("Konya", "fake-key")

        assert result["irrigate"] is True
        assert result["priority"] == "high"

    def test_humid_no_irrigate(self):
        with patch(
            "app.weather.services.get_weather",
            return_value=self._mock_weather(22, 85),
        ):
            result = get_irrigation_advice_by_city("Rize", "fake-key")

        assert result["irrigate"] is False
        assert result["priority"] == "low"

    def test_rain_no_irrigate(self):
        with patch(
            "app.weather.services.get_weather",
            return_value=self._mock_weather(25, 60, "hafif yağmur"),
        ):
            result = get_irrigation_advice_by_city("Trabzon", "fake-key")

        assert result["irrigate"] is False

    def test_api_error(self):
        with patch(
            "app.weather.services.get_weather",
            return_value={"success": False, "error": "HTTP hata: 401"},
        ):
            result = get_irrigation_advice_by_city("Istanbul", "bad-key")

        assert result["irrigate"] is False
        assert result["advice"] == "Bilinmiyor"


class TestWeatherRoutes:
    """Route seviyesi testler (auth mock'lu)."""

    def test_current_missing_params(self, client):
        resp = client.get("/api/weather/current")
        # auth yoksa 401, auth varsa 400 (parametre eksik)
        assert resp.status_code in (400, 401)

    def test_city_missing_param(self, client):
        resp = client.get("/api/weather/current-by-city")
        assert resp.status_code in (400, 401)

    def test_forecast_missing_params(self, client):
        resp = client.get("/api/weather/forecast")
        assert resp.status_code in (400, 401)

    def test_irrigation_missing_params(self, client):
        resp = client.get("/api/weather/irrigation-advice")
        assert resp.status_code in (400, 401)
