"""
Weather API Tests - OpenWeatherMap entegrasyon testleri.
"""

from unittest.mock import MagicMock
from unittest.mock import patch


class TestWeatherService:
    """Weather servis fonksiyonlar testleri."""

    def test_get_weather_by_coords_success(self, app):
        """Basarili hava durumu sorgusu."""
        with app.app_context():
            with patch("app.services.weather.requests.get") as mock_get:
                mock_response = MagicMock()
                mock_response.status_code = 200
                mock_response.json.return_value = {
                    "name": "Istanbul",
                    "main": {
                        "temp": 25.5,
                        "feels_like": 24.0,
                        "humidity": 65,
                        "pressure": 1013,
                    },
                    "wind": {"speed": 3.5},
                    "weather": [{"description": "acik", "icon": "01d"}],
                    "pop": 0.1,
                }
                mock_response.raise_for_status = MagicMock()
                mock_get.return_value = mock_response

                from app.services.weather import get_weather_by_coords

                result = get_weather_by_coords(41.0, 29.0)

                assert result["success"] is True
                assert result["city"] == "Istanbul"
                assert result["temperature"] == 25.5

    def test_get_weather_no_api_key(self, app, monkeypatch):
        """API key yoksa hata döndürmeli."""
        monkeypatch.setitem(app.config, "WEATHER_API_KEY", "")
        with app.app_context():
            from app.services.weather import get_weather_by_coords

            result = get_weather_by_coords(41.0, 29.0)
            assert "error" in result

    def test_irrigation_advice_rain_expected(self, app):
        """Yagmur bekleniyorsa sulama onermemeli."""
        with app.app_context():
            from app.services.weather import get_irrigation_advice

            weather = {
                "success": True,
                "temperature": 25,
                "humidity": 80,
                "rain_probability": 70,
                "description": "hafif yagmur",
            }
            advice = get_irrigation_advice(weather, soil_moisture=40)
            assert advice["irrigate"] is False

    def test_irrigation_advice_dry_soil(self, app):
        """Toprak kuru ise sulama onermeli."""
        with app.app_context():
            from app.services.weather import get_irrigation_advice

            weather = {
                "success": True,
                "temperature": 35,
                "humidity": 30,
                "rain_probability": 0,
                "description": "acik",
            }
            advice = get_irrigation_advice(weather, soil_moisture=20)
            assert advice["irrigate"] is True


class TestWeatherEndpoints:
    """Weather API endpoint testleri."""

    def test_current_weather_requires_auth(self, client):
        response = client.get("/api/weather/current?lat=41.0&lon=29.0")
        assert response.status_code == 401

    def test_current_weather_missing_params(self, client, auth_headers_fixture):
        response = client.get("/api/weather/current", headers=auth_headers_fixture)
        assert response.status_code == 400

    def test_forecast_requires_auth(self, client):
        response = client.get("/api/weather/forecast?lat=41.0&lon=29.0")
        assert response.status_code == 401
