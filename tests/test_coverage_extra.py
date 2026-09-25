"""Coverage artırma testleri — %0 coverage'daki modüller.

Hedef modüller:
- app/weather/api.py      (%0)
- app/map/service.py      (%0)
- app/services/session.py (%0)
- app/services/rate_limiter.py (%0)

Not: weather_api_bp ve map_service_bp blueprint'leri
app/routes.py'de KAYITLI DEĞİL (canlıda 404 verirler). Bu yüzden aşağıdaki
`client` fixture'ı bunları test app'ine ayrıca kaydeder.
"""

from unittest.mock import MagicMock
from unittest.mock import patch

import pytest
from pymongo.errors import PyMongoError
from requests import RequestException

from tests.conftest import auth_headers
from tests.conftest import login_and_token
from tests.conftest import register_user


@pytest.fixture()
def client(app):
    """conftest client fixture'ını override — coverage'ı ölçülen blueprint'leri kaydeder."""
    from app.sensors.data import sensors_data_bp
    from app.users.profile import users_service_bp
    from app.weather.api import weather_api_bp

    app.register_blueprint(weather_api_bp, url_prefix="/api/weather-api")
    # users_service_bp / sensors_data_bp uretimde baska blueprint'lerle ayni
    # prefix'i paylasiyor (/api/users, /api/sensors) -> route cakismasini onlemek
    # icin izole prefix'lerle kaydedilir (davranis ayni, sadece URL farkli).
    app.register_blueprint(users_service_bp, url_prefix="/api/users-service")
    app.register_blueprint(sensors_data_bp, url_prefix="/api/sensors-data")
    return app.test_client()


# ---------------------------------------------------------------------------
# app/weather/api.py
# ---------------------------------------------------------------------------
class TestWeatherApi:
    """app/weather/api.py endpoint'leri."""

    def test_current_requires_auth(self, client):
        resp = client.get("/api/weather-api/current")
        assert resp.status_code == 401

    def test_forecast_requires_auth(self, client):
        resp = client.get("/api/weather-api/forecast")
        assert resp.status_code == 401

    def test_history_requires_auth(self, client):
        resp = client.get("/api/weather-api/history")
        assert resp.status_code == 401

    def test_current_mock_data(self, client):
        """API key yokken mock data dönmeli."""
        register_user(client)
        token = login_and_token(client)
        headers = auth_headers(token)

        with patch("app.weather.api.Config") as fake_config:
            fake_config.WEATHER_API_KEY = ""
            resp = client.get("/api/weather-api/current?city=Konya", headers=headers)

        assert resp.status_code == 200
        body = resp.get_json()
        assert body["city"] == "Konya"
        assert body["temperature"] == 25
        assert "timestamp" in body

    def test_current_with_api_key(self, client):
        """API key varsa istek OpenWeatherMap'e gider (requests mock)."""
        register_user(client)
        token = login_and_token(client)
        headers = auth_headers(token)

        fake_response = MagicMock()
        fake_response.status_code = 200
        fake_response.json.return_value = {
            "name": "Konya",
            "main": {"temp": 18.5, "humidity": 55},
            "weather": [{"description": "Az bulutlu"}],
            "wind": {"speed": 3.2},
        }

        with (
            patch("app.weather.api.Config") as fake_config,
            patch(
                "app.weather.api.requests.get", return_value=fake_response
            ) as mock_get,
        ):
            fake_config.WEATHER_API_KEY = "test-key"
            fake_config.WEATHER_API_URL = "https://api.openweathermap.org/data/2.5"
            resp = client.get("/api/weather-api/current?city=Konya", headers=headers)

        assert resp.status_code == 200
        body = resp.get_json()
        assert body["temperature"] == 18.5
        assert mock_get.call_args.kwargs["params"]["q"] == "Konya"

    def test_current_api_error(self, client):
        """API 4xx dönerse 400 JSON dönmeli."""
        register_user(client)
        token = login_and_token(client)
        headers = auth_headers(token)

        fake_response = MagicMock()
        fake_response.status_code = 404
        fake_response.json.return_value = {"message": "city not found"}

        with (
            patch("app.weather.api.Config") as fake_config,
            patch("app.weather.api.requests.get", return_value=fake_response),
        ):
            fake_config.WEATHER_API_KEY = "test-key"
            fake_config.WEATHER_API_URL = "https://api.openweathermap.org/data/2.5"
            resp = client.get(
                "/api/weather-api/current?city=YokBoyleBirSehir", headers=headers
            )

        assert resp.status_code == 400
        assert "Hava durumu" in resp.get_json()["error"]

    def test_current_non_json_error_body(self, client):
        """JSON olmayan (HTML) hata gövdesi suffix'siz hata mesajı üretir."""
        register_user(client)
        token = login_and_token(client)
        headers = auth_headers(token)

        fake_response = MagicMock()
        fake_response.status_code = 503
        fake_response.json.side_effect = ValueError("not json")

        with (
            patch("app.weather.api.Config") as fake_config,
            patch("app.weather.api.requests.get", return_value=fake_response),
        ):
            fake_config.WEATHER_API_KEY = "test-key"
            fake_config.WEATHER_API_URL = "https://api.openweathermap.org/data/2.5"
            resp = client.get("/api/weather-api/current?city=Konya", headers=headers)

        assert resp.status_code == 502
        assert resp.get_json()["error"] == (
            "Hava durumu servisi gecici olarak kullanilamiyor (503)"
        )

    def test_current_error_body_non_dict_json(self, client):
        """JSON dict olmayan hata gövdesi detail eklenmeden işlenir."""
        register_user(client)
        token = login_and_token(client)
        headers = auth_headers(token)

        fake_response = MagicMock()
        fake_response.status_code = 400
        fake_response.json.return_value = "oops"

        with (
            patch("app.weather.api.Config") as fake_config,
            patch("app.weather.api.requests.get", return_value=fake_response),
        ):
            fake_config.WEATHER_API_KEY = "test-key"
            fake_config.WEATHER_API_URL = "https://api.openweathermap.org/data/2.5"
            resp = client.get("/api/weather-api/current?city=Konya", headers=headers)

        assert resp.status_code == 400
        assert resp.get_json()["error"] == "Hava durumu istegi basarisiz (400)"

    def test_forecast_mock_data(self, client):
        """Forecast mock data 5 elemanli olmali."""
        register_user(client)
        token = login_and_token(client)
        headers = auth_headers(token)

        with patch("app.weather.api.Config") as fake_config:
            fake_config.WEATHER_API_KEY = ""
            resp = client.get("/api/weather-api/forecast?city=Ankara", headers=headers)

        assert resp.status_code == 200
        body = resp.get_json()
        assert body["city"] == "Ankara"
        assert len(body["forecast"]) == 5

    def test_forecast_with_api_key(self, client):
        """Forecast API dalı (requests mock)."""
        register_user(client)
        token = login_and_token(client)
        headers = auth_headers(token)

        fake_response = MagicMock()
        fake_response.status_code = 200
        fake_response.json.return_value = {
            "city": {"name": "Konya"},
            "list": [
                {
                    "dt_txt": "2026-09-13 12:00:00",
                    "main": {"temp": 20, "humidity": 50},
                    "weather": [{"description": "Güneşli"}],
                }
                for _ in range(5)
            ],
        }

        with (
            patch("app.weather.api.Config") as fake_config,
            patch("app.weather.api.requests.get", return_value=fake_response),
        ):
            fake_config.WEATHER_API_KEY = "test-key"
            fake_config.WEATHER_API_URL = "https://api.openweathermap.org/data/2.5"
            resp = client.get("/api/weather-api/forecast?city=Konya", headers=headers)

        assert resp.status_code == 200
        assert len(resp.get_json()["forecast"]) == 5

    def test_history_empty(self, client):
        """Geçmiş verisi olmayan şehir için boş liste dönmeli."""
        register_user(client)
        token = login_and_token(client)
        headers = auth_headers(token)

        # db.weather_history koleksiyonu Collections whitelist'inde yok -> mock
        fake_db = MagicMock()
        fake_db.weather_history.find.return_value.sort.return_value = []

        with patch("app.weather.api.db", fake_db):
            resp = client.get(
                "/api/weather-api/history?city=Varolmayan", headers=headers
            )

        assert resp.status_code == 200
        body = resp.get_json()
        assert body["count"] == 0

    def test_current_api_exception(self, client):
        """requests.get hata verirse 500 dönmeli."""
        register_user(client)
        token = login_and_token(client)
        headers = auth_headers(token)

        with (
            patch("app.weather.api.Config") as fake_config,
            patch(
                "app.weather.api.requests.get",
                side_effect=RequestException("network down"),
            ),
        ):
            fake_config.WEATHER_API_KEY = "test-key"
            fake_config.WEATHER_API_URL = "https://api.openweathermap.org/data/2.5"
            resp = client.get("/api/weather-api/current?city=Konya", headers=headers)

        assert resp.status_code == 500
        assert "network down" in resp.get_json()["error"]

    def test_forecast_api_http_error(self, client):
        """Forecast 4xx dönerse 400 dönmeli."""
        register_user(client)
        token = login_and_token(client)
        headers = auth_headers(token)

        fake_response = MagicMock()
        fake_response.status_code = 404
        fake_response.json.return_value = {"message": "not found"}

        with (
            patch("app.weather.api.Config") as fake_config,
            patch("app.weather.api.requests.get", return_value=fake_response),
        ):
            fake_config.WEATHER_API_KEY = "test-key"
            fake_config.WEATHER_API_URL = "https://api.openweathermap.org/data/2.5"
            resp = client.get("/api/weather-api/forecast?city=Yok", headers=headers)

        assert resp.status_code == 400
        assert "Tahmin" in resp.get_json()["error"]

    def test_forecast_api_exception(self, client):
        """Forecast requests hata verirse 500 dönmeli."""
        register_user(client)
        token = login_and_token(client)
        headers = auth_headers(token)

        with (
            patch("app.weather.api.Config") as fake_config,
            patch("app.weather.api.requests.get", side_effect=RequestException("boom")),
        ):
            fake_config.WEATHER_API_KEY = "test-key"
            fake_config.WEATHER_API_URL = "https://api.openweathermap.org/data/2.5"
            resp = client.get("/api/weather-api/forecast?city=Konya", headers=headers)

        assert resp.status_code == 500

    def test_history_with_data(self, client):
        """Dolu geçmiş verisi doğru serileşmeli (_id str, timestamp ISO)."""
        from datetime import datetime

        from bson import ObjectId

        register_user(client)
        token = login_and_token(client)
        headers = auth_headers(token)

        fake_db = MagicMock()
        fake_db.weather_history.find.return_value.sort.return_value = [
            {
                "_id": ObjectId(),
                "city": "Konya",
                "temperature": 20,
                "timestamp": datetime(2026, 9, 1, 12, 0, 0),
            }
        ]

        with patch("app.weather.api.db", fake_db):
            resp = client.get("/api/weather-api/history?city=Konya", headers=headers)

        assert resp.status_code == 200
        body = resp.get_json()
        assert body["count"] == 1
        assert isinstance(body["history"][0]["_id"], str)
        assert (
            body["history"][0]["timestamp"].endswith("Z")
            or "T" in body["history"][0]["timestamp"]
        )


# ---------------------------------------------------------------------------
# app/utilities/routes.py
# ---------------------------------------------------------------------------
class TestUtilitiesRoutes:
    """app/utilities/routes.py endpoint'leri."""

    def test_health_check(self, client):
        resp = client.get("/api/utilities/health")
        assert resp.status_code == 200
        body = resp.get_json()
        assert body["status"] == "ok"
        assert "timestamp" in body

    def test_server_time(self, client):
        resp = client.get("/api/utilities/time")
        assert resp.status_code == 200
        body = resp.get_json()
        assert body["timezone"] == "UTC"
        assert "server_time" in body

    def test_version(self, client):
        resp = client.get("/api/utilities/version")
        assert resp.status_code == 200
        body = resp.get_json()
        assert body["version"] == "3.0.0"
        assert body["name"] == "TOPRAK Platform"

    def test_feedback_requires_auth(self, client):
        resp = client.post("/api/utilities/feedback", json={"message": "test"})
        assert resp.status_code == 401

    def test_submit_feedback(self, client):
        register_user(client)
        token = login_and_token(client)
        headers = auth_headers(token)

        # db.feedback koleksiyonu Collections whitelist'inde yok -> mock
        fake_db = MagicMock()

        with patch("app.utilities.routes.db", fake_db):
            resp = client.post(
                "/api/utilities/feedback",
                json={"type": "improvement", "message": "Harika platform", "rating": 5},
                headers=headers,
            )
        assert resp.status_code == 201
        assert resp.get_json()["message"] == "Geri bildirim gönderildi"
        fake_db.feedback.insert_one.assert_called_once()

    def test_clear_notifications_requires_auth(self, client):
        resp = client.post("/api/utilities/notifications/clear")
        assert resp.status_code == 401

    def test_clear_notifications(self, client):
        register_user(client)
        token = login_and_token(client)
        headers = auth_headers(token)

        resp = client.post("/api/utilities/notifications/clear", headers=headers)
        assert resp.status_code == 200
        assert resp.get_json()["message"] == "Tüm bildirimler temizlendi"

    def test_feedback_db_error(self, client):
        """DB hatası olursa 500 dönmeli (except dali)."""
        register_user(client)
        token = login_and_token(client)
        headers = auth_headers(token)

        fake_db = MagicMock()
        fake_db.feedback.insert_one.side_effect = PyMongoError("mongo down")

        with patch("app.utilities.routes.db", fake_db):
            resp = client.post(
                "/api/utilities/feedback", json={"message": "selam"}, headers=headers
            )

        assert resp.status_code == 500
        assert "mongo down" in resp.get_json()["error"]

    def test_clear_notifications_db_error(self, client):
        """DB hatası olursa 500 dönmeli (except dali)."""
        register_user(client)
        token = login_and_token(client)
        headers = auth_headers(token)

        fake_db = MagicMock()
        fake_db.notifications.delete_many.side_effect = PyMongoError("mongo down")

        with patch("app.utilities.routes.db", fake_db):
            resp = client.post("/api/utilities/notifications/clear", headers=headers)

        assert resp.status_code == 500


# ---------------------------------------------------------------------------
# app/map/service.py
# ---------------------------------------------------------------------------
class TestMapService:
    """app/map/service.py endpoint'leri."""

    def _auth_for(self, client):
        register_user(client)
        token = login_and_token(client)
        return auth_headers(token)

    def test_farms_requires_auth(self, client):
        resp = client.get("/api/map/farms")
        assert resp.status_code == 401

    def test_farms_empty(self, client):
        headers = self._auth_for(client)
        resp = client.get("/api/map/farms", headers=headers)
        assert resp.status_code == 200
        body = resp.get_json()
        assert body["count"] == 0
        assert body["locations"] == []

    def test_farms_with_location(self, client):
        headers = self._auth_for(client)
        # Konumlu bir çiftlik oluştur
        resp = client.post(
            "/api/farms",
            json={
                "name": "Map Tarlası",
                "city": "Konya",
                "district": "Selçuklu",
                "latitude": 37.9,
                "longitude": 32.5,
            },
            headers=headers,
        )
        assert resp.status_code == 201

        resp = client.get("/api/map/farms", headers=headers)
        assert resp.status_code == 200
        body = resp.get_json()
        assert body["count"] == 1
        assert body["locations"][0]["lat"] == 37.9

    def test_devices_empty(self, client):
        headers = self._auth_for(client)
        resp = client.get("/api/map/devices", headers=headers)
        assert resp.status_code == 200
        assert resp.get_json()["count"] == 0

    def test_fields_empty(self, client):
        headers = self._auth_for(client)
        resp = client.get("/api/map/fields", headers=headers)
        assert resp.status_code == 200
        assert resp.get_json()["count"] == 0

    def test_fields_with_farm_filter(self, client):
        headers = self._auth_for(client)
        resp = client.get(
            "/api/map/fields?farm_id=600000000000000000000000", headers=headers
        )
        assert resp.status_code == 200
        assert resp.get_json()["count"] == 0

    def test_search_without_query(self, client):
        headers = self._auth_for(client)
        resp = client.get("/api/map/search", headers=headers)
        assert resp.status_code == 400

    def test_search_with_query(self, client):
        headers = self._auth_for(client)
        resp = client.get("/api/map/search?q=ankara", headers=headers)
        assert resp.status_code == 200
        body = resp.get_json()
        assert len(body["results"]) == 2
        assert "ankara" in body["results"][1]["name"]

    def test_farms_with_location_dict(self, client):
        """location: {lat, lng} dict formatindaki ciftlikler de bulunmali."""
        from datetime import datetime

        from app.database import db

        headers = self._auth_for(client)
        user = db.users.find_one({"email": "test@ciftci.com"})
        db.farms.insert_one(
            {
                "user_id": str(user["_id"]),
                "name": "Dict Tarlası",
                "location": {"lat": 41.0, "lng": 29.0},
                "created_at": datetime.utcnow(),
            }
        )

        resp = client.get("/api/map/farms", headers=headers)
        assert resp.status_code == 200
        body = resp.get_json()
        assert body["count"] == 1
        assert body["locations"][0]["lat"] == 41.0

    def test_devices_with_location(self, client):
        """Konumlu cihaz root alanda latitude/longitude ile tutulabilir."""
        from datetime import datetime

        from app.database import db

        headers = self._auth_for(client)
        user = db.users.find_one({"email": "test@ciftci.com"})
        db.devices.insert_one(
            {
                "user_id": str(user["_id"]),
                "device_name": "Konumlu Cihaz",
                "latitude": 38.5,
                "longitude": 33.1,
                "status": "online",
                "created_at": datetime.utcnow(),
            }
        )

        resp = client.get("/api/map/devices", headers=headers)
        assert resp.status_code == 200
        body = resp.get_json()
        assert body["count"] == 1
        assert body["locations"][0]["lat"] == 38.5
        assert body["locations"][0]["status"] == "online"

    def test_fields_with_boundaries(self, client):
        """boundaries root alanda tutulan tarlalar bulunmali."""
        from datetime import datetime

        from app.database import db

        headers = self._auth_for(client)
        user = db.users.find_one({"email": "test@ciftci.com"})
        db.fields.insert_one(
            {
                "user_id": str(user["_id"]),
                "name": "Sınırlı Tarla",
                "boundaries": [[37.8, 32.4], [37.9, 32.5]],
                "area_hectares": 12.5,
                "created_at": datetime.utcnow(),
            }
        )

        resp = client.get("/api/map/fields", headers=headers)
        assert resp.status_code == 200
        body = resp.get_json()
        assert body["count"] == 1
        assert body["fields"][0]["area_hectares"] == 12.5


# ---------------------------------------------------------------------------
# app/services/session.py
# ---------------------------------------------------------------------------
class TestSessionService:
    """app/services/session.py — Session modeli ve SessionManager."""

    def test_session_to_dict(self):
        """Session modeli doğru to_dict üretmeli."""
        from app.services.session import Session

        session = Session(
            "507f1f77bcf86cd799439011",
            "token-123",
            {"ip_address": "1.2.3.4", "user_agent": "pytest", "device_id": "dev-1"},
        )
        data = session.to_dict()
        assert data["token"] == "token-123"
        assert data["is_active"] is True
        assert data["ip_address"] == "1.2.3.4"
        assert data["device_id"] == "dev-1"
        assert data["created_at"] == session.created_at

    def test_session_default_device_info(self):
        """Device info verilmezse boş dict olmalı."""
        from app.services.session import Session

        session = Session("507f1f77bcf86cd799439011", "t")
        assert session.device_info == {}
        assert session.to_dict()["ip_address"] == ""

    def test_create_and_validate_session(self, app):
        """Session oluştur ve doğrula."""
        from app.services.session import SessionManager

        with app.test_request_context(
            headers={"User-Agent": "pytest/1.0", "X-Device-ID": "dev-42"}
        ):
            session = SessionManager.create_session(
                "507f1f77bcf86cd799439011", "token-abc"
            )

        assert session.token == "token-abc"
        assert session.is_active is True

        # Doğrulama (request context gerekmez ama sorun değil)
        validated = SessionManager.validate_session("token-abc")
        assert validated is not None
        assert validated["is_active"] is True

    def test_validate_missing_session(self, app):
        """Bilinmeyen token None dönmeli."""
        from app.services.session import SessionManager

        assert SessionManager.validate_session("yok-boyle-token") is None

    def test_close_and_get_active_sessions(self, app):
        """Session kapatma ve aktif listeleme."""
        from app.services.session import SessionManager

        with app.test_request_context():
            SessionManager.create_session("507f1f77bcf86cd799439011", "t1")
            SessionManager.create_session("507f1f77bcf86cd799439011", "t2")

        assert len(SessionManager.get_active_sessions("507f1f77bcf86cd799439011")) == 2

        SessionManager.close_session("t1")
        active = SessionManager.get_active_sessions("507f1f77bcf86cd799439011")
        assert len(active) == 1
        assert "token" not in active[0]  # token gizlenmeli

    def test_close_all_sessions_except(self, app):
        """Biri hariç tüm oturumları kapat."""
        from app.services.session import SessionManager

        with app.test_request_context():
            SessionManager.create_session("507f1f77bcf86cd799439011", "t1")
            SessionManager.create_session("507f1f77bcf86cd799439011", "t2")

        SessionManager.close_all_sessions("507f1f77bcf86cd799439011", except_token="t2")
        # Token'lar gizlendiği için listeden değil, doğrudan doğrulamadan kontrol et
        assert SessionManager.validate_session("t2") is not None
        assert SessionManager.validate_session("t1") is None
        assert len(SessionManager.get_active_sessions("507f1f77bcf86cd799439011")) == 1

    def test_token_blacklist_add_and_check(self):
        """Token karaliste ekleme ve kontrol."""
        from datetime import datetime
        from datetime import timedelta

        from app.services.session import TokenBlacklist

        assert TokenBlacklist.is_blacklisted("black-token") is False
        TokenBlacklist.add("black-token", datetime.now() + timedelta(hours=1))
        assert TokenBlacklist.is_blacklisted("black-token") is True

    def test_device_fingerprint(self, app):
        """Device fingerprint tutarlı üretilmeli."""
        from app.services.session import DeviceFingerprint

        with app.test_request_context(
            environ_base={"REMOTE_ADDR": "127.0.0.1"},
            headers={"User-Agent": "pytest/1.0", "Accept-Language": "tr,en"},
        ):
            fp1 = DeviceFingerprint.generate_fingerprint()
            fp2 = DeviceFingerprint.generate_fingerprint()

        assert fp1 == fp2
        assert len(fp1) == 16

    def test_max_sessions_rotates_oldest(self, app):
        """Max oturum dolunca en eski oturum kapatilmali."""
        from app.services.session import SessionManager

        with app.test_request_context():
            for i in range(SessionManager.MAX_SESSIONS_PER_USER):
                SessionManager.create_session("507f1f77bcf86cd799439011", f"tok-{i}")
            SessionManager.create_session("507f1f77bcf86cd799439011", "tok-yeni")

        assert SessionManager.validate_session("tok-0") is None  # en eski kapatildi
        assert SessionManager.validate_session("tok-yeni") is not None
        assert (
            len(SessionManager.get_active_sessions("507f1f77bcf86cd799439011"))
            == SessionManager.MAX_SESSIONS_PER_USER
        )

    def test_validate_expired_session(self, app):
        """Suresi gecmis oturum None donmeli ve kapatilmali."""
        from datetime import datetime
        from datetime import timedelta

        from app.database import db
        from app.services.session import SessionManager

        with app.test_request_context():
            SessionManager.create_session("507f1f77bcf86cd799439011", "expired-token")

        old = datetime.now() - timedelta(hours=SessionManager.SESSION_TIMEOUT_HOURS + 1)
        db.sessions.update_one(
            {"token": "expired-token"}, {"$set": {"created_at": old}}
        )

        assert SessionManager.validate_session("expired-token") is None
        assert (
            SessionManager.validate_session("expired-token") is None
        )  # kapatilmis -> artik bulunamaz

    def test_cleanup_expired_sessions(self, app):
        """Suresi gecmis oturumlar temizlenmeli."""
        from datetime import datetime
        from datetime import timedelta

        from app.database import db
        from app.services.session import SessionManager

        with app.test_request_context():
            SessionManager.create_session("507f1f77bcf86cd799439011", "stale-token")

        old = datetime.now() - timedelta(hours=SessionManager.SESSION_TIMEOUT_HOURS + 2)
        db.sessions.update_one({"token": "stale-token"}, {"$set": {"created_at": old}})

        cleared = SessionManager.cleanup_expired_sessions()
        assert cleared >= 1
        assert SessionManager.validate_session("stale-token") is None

    def test_token_blacklist_cleanup(self, app):
        """Suresi gecmis karaliste kayitlari temizlenmeli."""
        from datetime import datetime
        from datetime import timedelta

        from app.services.session import TokenBlacklist

        TokenBlacklist.add("stale-black", datetime.now() - timedelta(hours=1))
        TokenBlacklist.cleanup()
        assert TokenBlacklist.is_blacklisted("stale-black") is False

        TokenBlacklist.add("active-black", datetime.now() + timedelta(hours=1))
        TokenBlacklist.cleanup()
        assert TokenBlacklist.is_blacklisted("active-black") is True

    def test_is_known_device(self, app):
        """Taninmis cihaz eslesmesi bulunmali."""
        from app.services.session import DeviceFingerprint
        from app.services.session import SessionManager

        with app.test_request_context(
            headers={"User-Agent": "pytest/1.0", "X-Device-ID": "known-dev"}
        ):
            SessionManager.create_session("507f1f77bcf86cd799439011", "dev-token")

        assert (
            DeviceFingerprint.is_known_device("507f1f77bcf86cd799439011", "known-dev")
            is True
        )
        assert (
            DeviceFingerprint.is_known_device("507f1f77bcf86cd799439011", "unknown-dev")
            is False
        )


# ---------------------------------------------------------------------------
# app/services/rate_limiter.py
# ---------------------------------------------------------------------------
class TestRateLimiter:
    """app/services/rate_limiter.py — tier limitleri."""

    def test_tier_constants(self):
        from app.services.rate_limiter import UserTier

        assert UserTier.FREE == "free"
        assert UserTier.PRO == "pro"
        assert UserTier.ENTERPRISE == "enterprise"
        assert UserTier.ADMIN == "admin"

    def test_tier_limits_structure(self):
        """Her tier'ın default limiti list olmalı."""
        from app.services.rate_limiter import TIER_LIMITS

        for tier, limits in TIER_LIMITS.items():
            assert isinstance(limits["default"], list)
            assert len(limits["default"]) == 2

    def test_get_user_tier_with_user_id(self):
        """user_id verildiğinde DB'den tier okunmalı."""
        from app.services.rate_limiter import UserTier
        from app.services.rate_limiter import get_user_tier

        fake_db = MagicMock()
        fake_db.users.find_one.return_value = {"_id": "x", "tier": UserTier.PRO}

        with patch("app.database.db", fake_db):
            tier = get_user_tier("507f1f77bcf86cd799439011")

        assert tier == UserTier.PRO
        fake_db.users.find_one.assert_called_once()

    def test_get_user_tier_default_free(self):
        """Tier yoksa FREE varsayılmalı."""
        from app.services.rate_limiter import UserTier
        from app.services.rate_limiter import get_user_tier

        fake_db = MagicMock()
        fake_db.users.find_one.return_value = None

        with patch("app.database.db", fake_db):
            tier = get_user_tier("507f1f77bcf86cd799439011")

        assert tier == UserTier.FREE

    def test_check_tier_limit(self):
        """check_tier_limit tier ve limitleri döndürmeli."""
        from app.services.rate_limiter import UserTier
        from app.services.rate_limiter import check_tier_limit

        fake_db = MagicMock()
        fake_db.users.find_one.return_value = {"_id": "x", "tier": UserTier.ENTERPRISE}

        with patch("app.database.db", fake_db):
            result = check_tier_limit(
                "507f1f77bcf86cd799439011", endpoint_type="export"
            )

        assert result["tier"] == UserTier.ENTERPRISE
        assert result["can_proceed"] is True
        assert result["limits"]["export"] == "500 per day"

    def test_get_user_tier_from_jwt(self):
        """user_id yokken JWT'den tier okunmali."""
        from app.services.rate_limiter import UserTier
        from app.services.rate_limiter import get_user_tier

        with patch(
            "app.core.auth.get_current_user", return_value={"tier": UserTier.ADMIN}
        ):
            tier = get_user_tier()

        assert tier == UserTier.ADMIN

    def test_get_user_tier_no_user(self):
        """JWT'den kullanici yoksa FREE donmeli."""
        from app.services.rate_limiter import UserTier
        from app.services.rate_limiter import get_user_tier

        with patch("app.core.auth.get_current_user", return_value=None):
            tier = get_user_tier()

        assert tier == UserTier.FREE

    def test_tier_limit_decorator(self):
        """tier_limit callable-limit kaydetmeli; request-time'da tier'dan hesaplanmalı."""
        from app.services.rate_limiter import tier_limit

        fake_limiter = MagicMock()
        fake_limiter.limit.return_value = lambda f: lambda *a, **k: "ok"

        with (
            patch("app.services.rate_limiter.limiter", fake_limiter),
            patch(
                "app.services.rate_limiter.get_user_tier", return_value="pro"
            ) as mock_tier,
        ):

            @tier_limit("login")
            def handler():
                return "inside"

            result = handler()

            # Dekorasyon anında limiter.limit bir KEZ çağrılmalı ve callable geçilmeli
            fake_limiter.limit.assert_called_once()
            limit_fn = fake_limiter.limit.call_args[0][0]
            assert callable(limit_fn)
            # Request-time değerlendirme (patch'ler aktifken): pro tier login
            assert limit_fn() == "10 per minute"
            assert mock_tier.called

        assert result == "ok"

    def test_tier_limit_default_for_unknown_type(self):
        """Bilinmeyen endpoint tipi icin default limit kullanilmali."""
        from app.services.rate_limiter import tier_limit

        fake_limiter = MagicMock()
        fake_limiter.limit.return_value = lambda f: lambda *a, **k: "ok"

        with (
            patch("app.services.rate_limiter.limiter", fake_limiter),
            patch("app.services.rate_limiter.get_user_tier", return_value="enterprise"),
        ):

            @tier_limit("bilinmeyen-tip")
            def handler():
                return "inside"

            handler()

            fake_limiter.limit.assert_called_once()
            limit_fn = fake_limiter.limit.call_args[0][0]
            # default listesinin en sikiskin (dakikalik) limiti kullanilir
            assert limit_fn() == "10000 per hour"


# ---------------------------------------------------------------------------
# app/services/energy_optimizer.py
# ---------------------------------------------------------------------------
class TestEnergyOptimizer:
    """app/services/energy_optimizer.py — enerji optimizasyon mantığı."""

    def test_get_current_rate_returns_valid_tariff(self):
        from app.services.energy_optimizer import EnergyOptimizer

        rate = EnergyOptimizer.get_current_rate()
        assert rate in (
            EnergyOptimizer.OFF_PEAK_RATE,
            EnergyOptimizer.NORMAL_RATE,
            EnergyOptimizer.PEAK_RATE,
        )

    def test_get_optimal_irrigation_time_structure(self):
        from datetime import datetime

        from app.services.energy_optimizer import EnergyOptimizer

        result = EnergyOptimizer.get_optimal_irrigation_time()
        assert isinstance(result["optimal_start"], datetime)
        assert result["estimated_rate"] == EnergyOptimizer.OFF_PEAK_RATE
        assert "Off-peak" in result["reason"]
        assert result["savings_vs_peak"] == 57.1

    def test_estimate_irrigation_cost(self):
        from app.services.energy_optimizer import EnergyOptimizer

        result = EnergyOptimizer.estimate_irrigation_cost(
            pump_power_kw=5, duration_hours=2
        )
        assert result["energy_kwh"] == 10.0
        assert result["current_rate_tl"] == EnergyOptimizer.get_current_rate()
        assert result["estimated_cost_tl"] == round(10 * result["current_rate_tl"], 2)
        assert result["optimal_cost_tl"] == round(10 * EnergyOptimizer.OFF_PEAK_RATE, 2)

    def test_device_energy_report_no_data(self):
        from app.services.energy_optimizer import EnergyOptimizer

        result = EnergyOptimizer.get_device_energy_report("yok-boyle-cihaz")
        assert result == {
            "device_id": "yok-boyle-cihaz",
            "total_kwh": 0,
            "estimated_cost_tl": 0,
        }

    def test_device_energy_report_with_data(self, app):
        from datetime import datetime

        from app.database import db
        from app.services.energy_optimizer import EnergyOptimizer

        db.device_logs.insert_one(
            {"device_id": "D-ENER", "timestamp": datetime.utcnow(), "energy_kwh": 3.5}
        )

        result = EnergyOptimizer.get_device_energy_report("D-ENER")
        assert result["total_kwh"] == 3.5
        assert result["estimated_cost_tl"] == round(
            3.5 * EnergyOptimizer.NORMAL_RATE, 2
        )
        assert result["days_with_data"] == 1

    def test_farm_energy_summary_no_devices(self):
        from app.services.energy_optimizer import EnergyOptimizer

        result = EnergyOptimizer.get_farm_energy_summary("bos-ciftlik")
        assert result["total_kwh"] == 0
        assert result["devices"] == []

    def test_farm_energy_summary_with_devices(self, app):
        from datetime import datetime

        from app.database import db
        from app.services.energy_optimizer import EnergyOptimizer

        db.devices.insert_one({"farm_id": "F-ENER", "device_id": "D1"})
        db.device_logs.insert_one(
            {"device_id": "D1", "timestamp": datetime.utcnow(), "energy_kwh": 2.0}
        )

        result = EnergyOptimizer.get_farm_energy_summary("F-ENER")
        assert result["total_kwh"] == 2.0
        assert result["device_count"] == 1
        assert result["devices"][0]["device_id"] == "D1"

    def test_suggest_optimizations_empty(self):
        from app.services.energy_optimizer import EnergyOptimizer

        assert EnergyOptimizer.suggest_optimizations("bos-ciftlik") == []

    def test_suggest_optimizations_all_rules(self, app):
        from datetime import datetime

        from app.database import db
        from app.services.energy_optimizer import EnergyOptimizer

        # Peak saatte (18:00) sulama -> irrigation_timing önerisi
        peak_ts = datetime.utcnow().replace(hour=18, minute=0, second=0, microsecond=0)
        db.irrigation_logs.insert_one({"farm_id": "F-ENER2", "timestamp": peak_ts})

        # 4 sürekli online cihaz -> device_sleep önerisi
        for i in range(4):
            db.devices.insert_one(
                {
                    "farm_id": "F-ENER2",
                    "device_id": f"D{i}",
                    "status": "online",
                    "last_seen": datetime.utcnow(),
                }
            )

        # Yüksek tüketim (60 kWh > 50) -> high_consumption önerisi
        db.device_logs.insert_one(
            {
                "farm_id": "F-ENER2",
                "device_id": "D0",
                "timestamp": datetime.utcnow(),
                "energy_kwh": 60.0,
            }
        )

        suggestions = EnergyOptimizer.suggest_optimizations("F-ENER2")
        types = {s["type"] for s in suggestions}
        assert "irrigation_timing" in types
        assert "device_sleep" in types
        assert "high_consumption" in types


# ---------------------------------------------------------------------------
# app/services/optimization.py
# ---------------------------------------------------------------------------
class TestQueryOptimizer:
    """app/services/optimization.py — sorgu optimizasyon yardımcıları."""

    def test_paginate_metadata(self, app):
        from app.database import db
        from app.services.optimization import QueryOptimizer

        for i in range(5):
            db.farms.insert_one(
                {"name": f"farm{i}", "user_id": "u1", "created_at": f"2026-01-0{i + 1}"}
            )

        result = QueryOptimizer.paginate(
            db.farms, {"user_id": "u1"}, page=2, per_page=2
        )
        assert len(result["items"]) == 2
        p = result["pagination"]
        assert p["total"] == 5
        assert p["pages"] == 3
        assert p["has_next"] is True
        assert p["has_prev"] is True

    def test_bulk_upsert_empty_list(self):
        from app.database import db
        from app.services.optimization import QueryOptimizer

        result = QueryOptimizer.bulk_upsert(db.farms, [])
        assert result == {"matched": 0, "modified": 0, "upserted": 0}

    def test_bulk_upsert_without_key(self):
        from app.database import db
        from app.services.optimization import QueryOptimizer

        result = QueryOptimizer.bulk_upsert(
            db.farms, [{"name": "anahtarsiz"}], key_field="device_id"
        )
        assert result == {"matched": 0, "modified": 0, "upserted": 0}

    def test_bulk_upsert_roundtrip(self, app):
        from app.database import db
        from app.services.optimization import QueryOptimizer

        docs = [{"device_id": "A", "value": 1}, {"device_id": "B", "value": 2}]
        result = QueryOptimizer.bulk_upsert(db.farms, docs, key_field="device_id")
        assert result["upserted"] == 2

        result2 = QueryOptimizer.bulk_upsert(
            db.farms, [{"device_id": "A", "value": 99}], key_field="device_id"
        )
        assert result2["matched"] == 1
        assert result2["modified"] == 1
        assert result2["upserted"] == 0
        assert db.farms.find_one({"device_id": "A"})["value"] == 99

    def test_get_user_entities_filters(self, app):
        from app.database import db
        from app.services.optimization import QueryOptimizer

        db.farms.insert_one(
            {"name": "A", "user_id": "u1", "type": "greenhouse", "created_at": "x"}
        )
        db.farms.insert_one(
            {"name": "B", "user_id": "u1", "type": "field", "created_at": "y"}
        )
        db.farms.insert_one(
            {"name": "C", "user_id": "u2", "type": "field", "created_at": "z"}
        )

        result = QueryOptimizer.get_user_entities(
            db.farms, "u1", entity_type="field", additional_query={"active": True}
        )
        # active alanı hiçbir dokümanda yok -> sadece u1'in field'ları eşleşmez
        assert result["pagination"]["total"] == 0

        result2 = QueryOptimizer.get_user_entities(
            db.farms, "u1", entity_type="greenhouse"
        )
        assert result2["pagination"]["total"] == 1
        assert result2["items"][0]["name"] == "A"

    def test_search_text_with_index(self, app):
        from app.database import db
        from app.services.optimization import QueryOptimizer

        # Koleksiyonda text index zaten varsa (app index yonetimi tarafindan
        # olusturulan gibi) yeniden olusturma — MongoDB koleksiyon basina tek
        # text index'e izin verir, aksi halde IndexOptionsConflict (kod 85).
        if not any(idx.get("textIndexVersion") for idx in db.farms.list_indexes()):
            db.farms.create_index([("name", "text"), ("description", "text")])
        db.farms.insert_one(
            {"name": "Domates Tarlası", "description": "Sera", "user_id": "u1"}
        )
        db.farms.insert_one(
            {"name": "Mısır Bahçesi", "description": "Açık alan", "user_id": "u1"}
        )

        hits = QueryOptimizer.search_text(db.farms, "Domates", user_id="u1")
        assert len(hits) == 1
        assert hits[0]["name"] == "Domates Tarlası"

    def test_aggregate_time_series(self, app):
        from datetime import datetime
        from datetime import timedelta

        from app.database import db
        from app.services.optimization import QueryOptimizer

        now = datetime.utcnow()
        for v in (10.0, 20.0):
            db.sensor_readings.insert_one(
                {"field_id": "f1", "metric": "temp", "timestamp": now, "value": v}
            )

        buckets = QueryOptimizer.aggregate_time_series(
            db.sensor_readings,
            "f1",
            "temp",
            now - timedelta(hours=1),
            now + timedelta(hours=1),
        )
        assert len(buckets) == 1
        assert buckets[0]["avg_value"] == 15.0
        assert buckets[0]["count"] == 2

    def test_timed_query_decorator(self):
        from unittest.mock import MagicMock
        from unittest.mock import patch

        from app.services.optimization import timed_query

        @timed_query("farms", "test-op")
        def dummy():
            return "ok"

        assert dummy() == "ok"

        fake_metrics = MagicMock()
        fake_metrics._enabled = True
        with patch("app.services.monitoring.metrics", fake_metrics):

            @timed_query("farms", "test-op2")
            def dummy2():
                return 42

            assert dummy2() == 42
        fake_metrics.increment.assert_called_once()


# ---------------------------------------------------------------------------
# app/crops/advice.py
# ---------------------------------------------------------------------------
class TestCropAdvice:
    """app/crops/advice.py — ürün tavsiye bilgi tabanı."""

    def test_get_product_advice_known(self):
        from app.crops.advice import get_product_advice

        advice = get_product_advice("Buğday")
        assert advice["known"] is True
        assert advice["soil_moisture"] == (45, 70)

    def test_get_product_advice_strips_and_lowercases(self):
        from app.crops.advice import get_product_advice

        assert get_product_advice("  Mısır ")["known"] is True
        assert get_product_advice("Domates")["known"] is True

    def test_get_product_advice_unknown_and_none(self):
        from app.crops.advice import GENERIC
        from app.crops.advice import get_product_advice

        for name in ("muz", "", None):
            advice = get_product_advice(name)
            assert advice["known"] is False
            assert advice["soil_moisture"] == GENERIC["soil_moisture"]

    def test_evaluate_against_ranges_statuses(self):
        from app.crops.advice import evaluate_against_ranges
        from app.crops.advice import get_product_advice

        advice = get_product_advice("buğday")
        result = evaluate_against_ranges(
            advice, {"soil_moisture": 30, "temperature": 20, "humidity": 80}
        )
        assert result["soil_moisture"]["status"] == "düşük"
        assert result["temperature"]["status"] == "uygun"
        assert result["humidity"]["status"] == "yüksek"
        assert result["soil_moisture"]["value"] == 30

    def test_evaluate_skips_missing_metrics(self):
        from app.crops.advice import evaluate_against_ranges
        from app.crops.advice import get_product_advice

        result = evaluate_against_ranges(
            get_product_advice("buğday"), {"soil_moisture": 50}
        )
        assert list(result.keys()) == ["soil_moisture"]

    def test_build_advice_response_without_reading(self):
        from app.crops.advice import build_advice_response

        resp = build_advice_response("domates")
        assert resp["known"] is True
        assert resp["evaluation"] is None
        assert "sensör verisi" in resp["summary"]
        assert resp["ranges"]["soil_moisture"]["min"] == 55

    def test_build_advice_response_all_ok(self):
        from app.crops.advice import build_advice_response

        reading = {"soil_moisture": 60, "temperature": 22, "humidity": 70}
        resp = build_advice_response("buğday", reading)
        assert resp["summary"] == "Tüm değerler ideal aralıkta."
        assert all(d["status"] == "uygun" for d in resp["evaluation"].values())

    def test_build_advice_response_with_problems(self):
        from app.crops.advice import build_advice_response

        reading = {"soil_moisture": 10, "temperature": 40, "humidity": 70}
        resp = build_advice_response("buğday", reading)
        assert resp["summary"].startswith("Dikkat:")
        assert "düşük" in resp["summary"]
        assert "yüksek" in resp["summary"]


# ---------------------------------------------------------------------------
# app/analytics/optimization.py (saf yardımcılar)
# ---------------------------------------------------------------------------
class TestAnalyticsOptimizationHelpers:
    """app/analytics/optimization.py — hava durumu + sulama hesabı."""

    def test_get_weather_forecast_default(self):
        from app.analytics.optimization import get_weather_forecast

        assert get_weather_forecast(None) == {
            "temperature": 25,
            "humidity": 50,
            "rain_probability": 0,
        }
        assert get_weather_forecast("")["rain_probability"] == 0

    def test_get_weather_forecast_city(self):
        from app.analytics.optimization import get_weather_forecast

        w = get_weather_forecast("Konya")
        assert w["forecast"] == "Güneşli"
        assert w["rain_probability"] == 20

    def test_calculate_irrigation_not_needed(self):
        from bson import ObjectId

        from app.analytics.optimization import calculate_irrigation

        field = {"_id": ObjectId(), "name": "Tarla A"}
        sensor = {"soil_moisture": 60, "temperature": 25}
        rec = calculate_irrigation(field, sensor, {"rain_probability": 0})
        assert rec["needs_irrigation"] is False
        assert rec["recommended_duration_minutes"] == 0
        assert rec["water_saved_liters"] == 0
        assert rec["field_id"] == str(field["_id"])

    def test_calculate_irrigation_dry_soil(self):
        from bson import ObjectId

        from app.analytics.optimization import calculate_irrigation

        rec = calculate_irrigation(
            {"_id": ObjectId(), "name": "B"},
            {"soil_moisture": 20, "temperature": 25},
            {"rain_probability": 0},
        )
        assert rec["needs_irrigation"] is True
        assert rec["recommended_duration_minutes"] == 45  # int((50-20)*1.5)

    def test_calculate_irrigation_hot_temperature(self):
        from bson import ObjectId

        from app.analytics.optimization import calculate_irrigation

        rec = calculate_irrigation(
            {"_id": ObjectId(), "name": "C"},
            {"soil_moisture": 50, "temperature": 35},
            {"rain_probability": 0},
        )
        assert rec["needs_irrigation"] is True

    def test_calculate_irrigation_rain_saves_water(self):
        from bson import ObjectId

        from app.analytics.optimization import calculate_irrigation

        rec = calculate_irrigation(
            {"_id": ObjectId(), "name": "D"},
            {"soil_moisture": 20, "temperature": 25},
            {"rain_probability": 80},
        )
        # 45 dk hesaplanir, yagmur yuzunden yariya iner
        assert rec["recommended_duration_minutes"] == 22  # int(45 * 0.5)
        assert rec["water_saved_liters"] == 45 * 0.5

    def test_calculate_irrigation_duration_bounds(self):
        from bson import ObjectId

        from app.analytics.optimization import calculate_irrigation

        rec = calculate_irrigation(
            {"_id": ObjectId(), "name": "E"},
            {"soil_moisture": 0, "temperature": 25},
            {"rain_probability": 0},
        )
        assert rec["recommended_duration_minutes"] == 60  # min(60, 75) -> 60

    def test_calculate_irrigation_no_sensor_data(self):
        from bson import ObjectId

        from app.analytics.optimization import calculate_irrigation

        rec = calculate_irrigation({"_id": ObjectId(), "name": "F"}, None, {})
        assert rec["soil_moisture"] == 50
        assert rec["temperature"] == 25
        assert rec["needs_irrigation"] is False


# ---------------------------------------------------------------------------
# app/search/schemas.py + app/export/schemas.py (marshmallow)
# ---------------------------------------------------------------------------
class TestApiSchemas:
    """Arama ve export şemalarının doğrulama davranışı."""

    def test_search_query_schema_valid(self):
        from app.search.schemas import SearchQuerySchema

        data = SearchQuerySchema().load(
            {"q": "domates", "type": "farms", "limit": 50, "sort_by": "date"}
        )
        assert data["q"] == "domates"
        assert data["type"] == "farms"
        assert data["limit"] == 50
        assert data["sort_by"] == "date"

    def test_search_query_schema_dump_defaults(self):
        from app.search.schemas import SearchQuerySchema

        # marshmallow 3'te default dump sirasinda uygulanir
        data = SearchQuerySchema().dump({})
        assert data["type"] == "all"
        assert data["limit"] == 20
        assert data["offset"] == 0

    def test_search_query_schema_rejects_bad_type(self):
        from marshmallow import ValidationError

        from app.search.schemas import SearchQuerySchema

        with pytest.raises(ValidationError):
            SearchQuerySchema().load({"q": "x", "type": "hackers"})

    def test_search_query_schema_rejects_long_query(self):
        from marshmallow import ValidationError

        from app.search.schemas import SearchQuerySchema

        with pytest.raises(ValidationError):
            SearchQuerySchema().load({"q": "a" * 201})

    def test_search_response_schema(self):
        from app.search.schemas import SearchResponseSchema

        data = SearchResponseSchema().dump(
            {
                "query": "mısır",
                "total": 1,
                "results": [{"id": "1", "title": "Mısır", "score": 0.9}],
            }
        )
        assert data["total"] == 1
        assert data["results"][0]["title"] == "Mısır"

    def test_export_request_schema_valid_and_dump_defaults(self):
        from app.export.schemas import ExportRequestSchema

        schema = ExportRequestSchema()
        data = schema.load({"data_type": "sensors", "format": "csv", "compress": True})
        assert data["data_type"] == "sensors"
        assert data["compress"] is True

        # marshmallow 3'te default dump sirasinda uygulanir
        dumped = schema.dump({})
        assert dumped["format"] == "json"
        assert dumped["compress"] is False

    def test_export_request_schema_rejects_bad_format(self):
        from marshmallow import ValidationError

        from app.export.schemas import ExportRequestSchema

        with pytest.raises(ValidationError):
            ExportRequestSchema().load({"data_type": "sensors", "format": "exe"})

    def test_export_request_schema_rejects_unknown_data_type(self):
        from marshmallow import ValidationError

        from app.export.schemas import ExportRequestSchema

        with pytest.raises(ValidationError):
            ExportRequestSchema().load({"data_type": "top-secret"})

    def test_export_history_schema_status_validation(self):
        from marshmallow import ValidationError

        from app.export.schemas import ExportHistorySchema

        ok = ExportHistorySchema().load(
            {"status": "completed", "data_type": "sensors", "format": "csv"}
        )
        assert ok["status"] == "completed"
        with pytest.raises(ValidationError):
            ExportHistorySchema().load({"status": "cancelled"})


class TestAppStartupFallbacks:
    """create_app: opsiyonel bileşen hataları uygulamayı düşürmemeli."""

    def test_swagger_init_failure_is_logged_not_raised(self):
        from app import create_app

        with patch(
            "app.api.spec.init_swagger", side_effect=RuntimeError("flasgger yok")
        ):
            test_app = create_app()

        assert test_app is not None
