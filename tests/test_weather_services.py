"""
Weather services testleri — app/weather/services.py

Kapsam hedefi: %80+ (get_weather, get_forecast, get_irrigation_advice_by_city)
requests.get mock'lanir, gercek API cagrisi yok.
"""

from app.weather.services import get_forecast
from app.weather.services import get_irrigation_advice_by_city
from app.weather.services import get_weather


class TestGetWeather:
    """get_weather() metodu testleri."""

    def test_successful_response(self, mocker):
        mock_resp = mocker.Mock()
        mock_resp.raise_for_status = mocker.Mock()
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
        mocker.patch("app.weather.services.requests.get", return_value=mock_resp)

        result = get_weather("Konya", "test-api-key")

        assert result["success"] is True
        assert result["city"] == "Konya"
        assert result["temperature"] == 22.5
        assert result["humidity"] == 55
        assert result["description"] == "az bulutlu"
        assert "timestamp" in result

    def test_http_error(self, mocker):
        import requests

        mock_resp = mocker.Mock()
        mock_resp.status_code = 404
        mock_resp.raise_for_status.side_effect = requests.exceptions.HTTPError(
            "404 Client Error", response=mock_resp
        )
        mocker.patch("app.weather.services.requests.get", return_value=mock_resp)

        result = get_weather("BilinmeyenSehir", "test-api-key")

        assert result["success"] is False
        assert result["city"] == "BilinmeyenSehir"
        assert "HTTP hata: 404" in result["error"]

    def test_connection_error(self, mocker):
        import requests

        mocker.patch(
            "app.weather.services.requests.get",
            side_effect=requests.exceptions.ConnectionError("bağlantı hatası"),
        )

        result = get_weather("Konya", "test-api-key")

        assert result["success"] is False
        assert result["city"] == "Konya"
        assert "Baglanti hatasi" in result["error"]

    def test_request_params(self, mocker):
        mock_resp = mocker.Mock()
        mock_resp.raise_for_status = mocker.Mock()
        mock_resp.json.return_value = {
            "name": "Konya",
            "main": {"temp": 20, "feels_like": 19, "humidity": 60, "pressure": 1010},
            "wind": {"speed": 2.0},
            "weather": [{"description": "güneşli", "icon": "01d"}],
        }
        mock_get = mocker.patch(
            "app.weather.services.requests.get", return_value=mock_resp
        )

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

    def test_successful_forecast(self, mocker):
        mock_resp = mocker.Mock()
        mock_resp.raise_for_status = mocker.Mock()
        mock_resp.json.return_value = {
            "list": [
                {
                    "dt": 1700000000,
                    "main": {
                        "temp": 20,
                        "feels_like": 19,
                        "humidity": 60,
                        "pressure": 1010,
                    },
                    "wind": {"speed": 2.5},
                    "weather": [{"description": "güneşli", "icon": "01d"}],
                },
                {
                    "dt": 1700003600,
                    "main": {
                        "temp": 21,
                        "feels_like": 20,
                        "humidity": 58,
                        "pressure": 1011,
                    },
                    "wind": {"speed": 3.0},
                    "weather": [{"description": "az bulutlu", "icon": "02d"}],
                },
            ]
        }
        mocker.patch("app.weather.services.requests.get", return_value=mock_resp)

        result = get_forecast("Konya", "test-key", days=1)

        assert result["success"] is True
        assert result["city"] == "Konya"
        assert len(result["forecasts"]) <= 8  # 1 gün = 8 aralık (3 saatlik)

    def test_forecast_days_clamped(self, mocker):
        mock_resp = mocker.Mock()
        mock_resp.raise_for_status = mocker.Mock()
        mock_resp.json.return_value = {"list": []}
        mock_get = mocker.patch(
            "app.weather.services.requests.get", return_value=mock_resp
        )

        get_forecast("Konya", "test-key", days=10)

        _, kwargs = mock_get.call_args
        assert kwargs["params"]["q"] == "Konya"

    def test_forecast_request_exception(self, mocker):
        import requests

        mocker.patch(
            "app.weather.services.requests.get",
            side_effect=requests.exceptions.RequestException("ağ hatası"),
        )

        result = get_forecast("Konya", "test-key")

        assert result["success"] is False
        assert result["city"] == "Konya"
        assert "error" in result


class TestGetIrrigationAdviceByCity:
    """get_irrigation_advice_by_city() metodu testleri."""

    def test_rain_no_irrigation(self, mocker):
        mocker.patch(
            "app.weather.services.get_weather",
            return_value={
                "success": True,
                "city": "Konya",
                "temperature": 20,
                "humidity": 70,
                "description": "yağmurlu",
                "wind_speed": 2.0,
            },
        )

        result = get_irrigation_advice_by_city("Konya", "test-key")

        assert result["irrigate"] is False
        assert "yagmur" in result["reason"].lower()

    def test_hot_and_dry_irrigation(self, mocker):
        mocker.patch(
            "app.weather.services.get_weather",
            return_value={
                "success": True,
                "city": "Konya",
                "temperature": 35,
                "humidity": 30,
                "description": "güneşli",
                "wind_speed": 5.0,
            },
        )

        result = get_irrigation_advice_by_city("Konya", "test-key")

        assert result["irrigate"] is True
        assert result["priority"] == "high"
        assert result["advice"] == "Sulama yapilmali"

    def test_high_humidity_no_irrigation(self, mocker):
        mocker.patch(
            "app.weather.services.get_weather",
            return_value={
                "success": True,
                "city": "Konya",
                "temperature": 28,
                "humidity": 85,
                "description": "bulutlu",
                "wind_speed": 1.0,
            },
        )

        result = get_irrigation_advice_by_city("Konya", "test-key")

        assert result["irrigate"] is False
        assert "Yuksek nem" in result["reason"]

    def test_weather_failure_returns_unknown(self, mocker):
        mocker.patch(
            "app.weather.services.get_weather",
            return_value={
                "success": False,
                "city": "Konya",
            },
        )

        result = get_irrigation_advice_by_city("Konya", "test-key")

        assert result["irrigate"] is False
        assert result["advice"] == "Bilinmiyor"
        assert "Hava durumu verisi alinamadi" in result["reason"]

    def test_warm_moderate_irrigation(self, mocker):
        mocker.patch(
            "app.weather.services.get_weather",
            return_value={
                "success": True,
                "city": "Konya",
                "temperature": 27,
                "humidity": 35,
                "description": "açık",
                "wind_speed": 2.0,
            },
        )

        result = get_irrigation_advice_by_city("Konya", "test-key")

        assert result["irrigate"] is True
        assert result["priority"] == "medium"
