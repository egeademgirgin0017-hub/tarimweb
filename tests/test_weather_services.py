"""
Weather services testleri — app/weather/services.py

Kapsam hedefi: %80+ (get_weather, get_forecast, get_irrigation_advice_by_city)
requests.get mock'lanir, gercek API cagrisi yok.
"""

from unittest.mock import MagicMock
from unittest.mock import patch

import requests

from app.weather.services import get_forecast
from app.weather.services import get_irrigation_advice_by_city
from app.weather.services import get_weather


class TestGetWeather:
    """get_weather() metodu testleri."""

    def test_successful_response(self):
        mock_resp = MagicMock()
        mock_resp.raise_for_status = MagicMock()
        mock_resp.json.return_value = {
            "name": "Konya",
            "main": {
                "temp": 22.5,
                "feels_like": 21.0,
                "humidity": 55,
                "pressure": 1015,
            },
            "wind": {"speed": 3.5},
            "weather": [{"description": "az bulutlu", "icon": "02d"}],
        }
        with patch("app.weather.services.requests.get", return_value=mock_resp):
            result = get_weather("Konya", "test-api-key")

        assert result["success"] is True
        assert result["city"] == "Konya"
        assert result["temperature"] == 22.5
        assert result["humidity"] == 55
        assert result["description"] == "az bulutlu"
        assert "timestamp" in result

    def test_http_error(self):
        mock_resp = MagicMock()
        mock_resp.status_code = 404
        mock_resp.raise_for_status.side_effect = requests.exceptions.HTTPError(
            "404 Client Error", response=mock_resp
        )
        with patch("app.weather.services.requests.get", return_value=mock_resp):
            result = get_weather("BilinmeyenSehir", "test-api-key")

        assert result["success"] is False
        assert result["city"] == "BilinmeyenSehir"
        assert "HTTP hata: 404" in result["error"]

    def test_connection_error(self):
        with patch(
            "app.weather.services.requests.get",
            side_effect=requests.exceptions.ConnectionError("baglanti hatasi"),
        ):
            result = get_weather("Konya", "test-api-key")

        assert result["success"] is False
        assert result["city"] == "Konya"
        assert "Baglanti hatasi" in result["error"]

    def test_request_params(self):
        mock_resp = MagicMock()
        mock_resp.raise_for_status = MagicMock()
        mock_resp.json.return_value = {
            "name": "Konya",
            "main": {"temp": 20, "feels_like": 19, "humidity": 60, "pressure": 1010},
            "wind": {"speed": 2.0},
            "weather": [{"description": "gunesli", "icon": "01d"}],
        }
        with patch(
            "app.weather.services.requests.get", return_value=mock_resp
        ) as mock_get:
            get_weather("Konya", "my-secret-key")

        mock_get.assert_called_once()
        args, kwargs = mock_get.call_args
        assert "weather" in args[0]
        assert kwargs["params"]["q"] == "Konya"
        assert kwargs["params"]["appid"] == "my-secret-key"
        assert kwargs["params"]["units"] == "metric"
        assert kwargs["params"]["lang"] == "tr"
        assert kwargs["timeout"] == 10


class TestGetForecast:
    """get_forecast() metodu testleri."""

    def _mock_forecast_resp(self):
        mock_resp = MagicMock()
        mock_resp.raise_for_status = MagicMock()
        mock_resp.json.return_value = {
            "name": "Konya",
            "list": [
                {
                    "dt": 1234567890,
                    "main": {
                        "temp": 22.0,
                        "feels_like": 21.0,
                        "humidity": 60,
                        "pressure": 1010,
                    },
                    "wind": {"speed": 2.0},
                    "weather": [{"description": "az bulutlu", "icon": "02d"}],
                }
            ],
        }
        return mock_resp

    def test_successful_forecast(self):
        with patch(
            "app.weather.services.requests.get",
            return_value=self._mock_forecast_resp(),
        ):
            result = get_forecast("Konya", "test-key", days=3)

        assert result["success"] is True
        assert result["city"] == "Konya"
        assert len(result["forecasts"]) >= 1

    def test_forecast_request_exception(self):
        with patch(
            "app.weather.services.requests.get",
            side_effect=requests.exceptions.RequestException("ag hatasi"),
        ):
            result = get_forecast("Konya", "test-key")

        assert result["success"] is False
        assert result["city"] == "Konya"
        assert "error" in result


class TestGetIrrigationAdviceByCity:
    """get_irrigation_advice_by_city() metodu testleri."""

    def test_rain_no_irrigation(self):
        with patch(
            "app.weather.services.get_weather",
            return_value={
                "success": True,
                "city": "Konya",
                "temperature": 20,
                "humidity": 70,
                "description": "yagmurlu",
                "wind_speed": 2.0,
            },
        ):
            result = get_irrigation_advice_by_city("Konya", "test-key")

        assert result["irrigate"] is False
        assert "Yagmur" in result["reason"]

    def test_hot_and_dry_irrigation(self):
        with patch(
            "app.weather.services.get_weather",
            return_value={
                "success": True,
                "city": "Konya",
                "temperature": 35,
                "humidity": 30,
                "description": "gunesli",
                "wind_speed": 5.0,
            },
        ):
            result = get_irrigation_advice_by_city("Konya", "test-key")

        assert result["irrigate"] is True
        assert result["priority"] == "high"
        assert result["advice"] == "Sulama yapilmali"

    def test_high_humidity_no_irrigation(self):
        with patch(
            "app.weather.services.get_weather",
            return_value={
                "success": True,
                "city": "Konya",
                "temperature": 28,
                "humidity": 85,
                "description": "bulutlu",
                "wind_speed": 1.0,
            },
        ):
            result = get_irrigation_advice_by_city("Konya", "test-key")

        assert result["irrigate"] is False
        assert "Yuksek nem" in result["reason"]

    def test_weather_failure_returns_unknown(self):
        with patch(
            "app.weather.services.get_weather",
            return_value={
                "success": False,
                "city": "Konya",
            },
        ):
            result = get_irrigation_advice_by_city("Konya", "test-key")

        assert result["irrigate"] is False
        assert result["advice"] == "Bilinmiyor"
        assert "Hava durumu verisi alinamadi" in result["reason"]

    def test_warm_moderate_irrigation(self):
        with patch(
            "app.weather.services.get_weather",
            return_value={
                "success": True,
                "city": "Konya",
                "temperature": 27,
                "humidity": 35,
                "description": "acik",
                "wind_speed": 2.0,
            },
        ):
            result = get_irrigation_advice_by_city("Konya", "test-key")

        assert result["irrigate"] is True
        assert result["priority"] == "medium"
