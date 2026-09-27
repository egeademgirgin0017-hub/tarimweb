"""
Yeni Özellikler Test Suite
===========================
Son eklenen modüllerin testleri.
"""


class TestIrrigationOptimization:
    """Sulama optimizasyonu testleri."""

    def test_optimization_module_exists(self):
        """Optimizasyon modülü mevcut mu?"""
        from app.analytics import optimization

        assert optimization is not None

    def test_optimization_blueprint(self):
        """Optimizasyon blueprint'i var mı?"""
        from app.analytics.optimization import optimization_bp

        assert optimization_bp is not None


class TestWeatherAPI:
    """Hava durumu API testleri."""

    def test_weather_module_exists(self):
        """Hava durumu modülü mevcut mu?"""
        from app.weather import api

        assert api is not None

    def test_weather_blueprint(self):
        """Hava durumu blueprint'i var mı?"""
        from app.weather.api import weather_api_bp

        assert weather_api_bp is not None


class TestMapService:
    """Harita servisi testleri."""

    def test_map_module_exists(self):
        """Harita modülü mevcut mu?"""
        from app.map import service

        assert service is not None

    def test_map_blueprint(self):
        """Harita blueprint'i var mı?"""
        from app.map.service import map_service_bp

        assert map_service_bp is not None


class TestReportGeneration:
    """Raporlama testleri."""

    def test_report_module_exists(self):
        """Rapor modülü mevcut mu?"""
        from app.reports import routes

        assert routes.reports_bp is not None


class TestEmailTemplates:
    """E-posta şablonu testleri."""

    def test_email_module_exists(self):
        """E-posta şablonu modülü mevcut mu?"""
        from app.email_templates import send_welcome_email

        assert send_welcome_email is not None


class TestGDPRExport:
    """GDPR veri dışa aktarma testleri."""

    def test_export_module_exists(self):
        """Dışa aktarma modülü mevcut mu?"""
        from app.export import gdpr

        assert gdpr is not None

    def test_export_blueprint(self):
        """Dışa aktarma blueprint'i var mı?"""
        from app.export.gdpr import export_service_bp

        assert export_service_bp is not None


class TestAutomationRules:
    """Otomasyon kural testleri."""

    def test_automation_module_exists(self):
        """Otomasyon modülü mevcut mu?"""
        from app.automation import rules

        assert rules is not None

    def test_automation_blueprint(self):
        """Otomasyon blueprint'i var mı?"""
        from app.automation.rules import automation_rules_bp

        assert automation_rules_bp is not None


class TestSearchEngine:
    """Arama motoru testleri.

    9.31: `app/search/engine.py` ikinci bir arama modülüydü ve **hiçbir
    yerde kaydedilmemişti** — `/api/search/all` ucu 404 veriyordu. Silindi.
    """

    def test_search_module_exists(self, app):
        """Arama **kayıtlı** modülü mevcut olmalı (ölü `engine` değil).

        Önce `from app.search import engine` + `is not None` diyordu; o
        modül kayıtsız olduğu için bu test **yanlış güvence** üretiyordu.
        Artık doğrudan uygulamanın kayıt defterine bakılıyor.
        """
        from app.search import search_bp

        registered = {bp.name for bp in app.blueprints.values()}
        assert search_bp.name in registered, "arama blueprint'i kayıtlı değil"

    def test_search_blueprint(self, client):
        """Arama ucu **gerçekten kayıtlı** ve yanıt vermeli.

        Önce `app.search.engine`'den `search_service_bp` import edip
        `is not None` diyordu — ama o blueprint **hiçbir yerde
        kaydedilmemişti** (ölü modül, 9.31'de silindi). "Import
        edilebiliyor" kanıt değildir; 9.26 / P0-15'in tanımladığı sahte
        yeşilin tipik örneği. Artık gerçek uc çağrılıyor.
        """
        from tests.conftest import auth_headers
        from tests.conftest import login_and_token
        from tests.conftest import register_user

        register_user(client)
        headers = auth_headers(login_and_token(client))
        resp = client.get("/api/search?q=bulunamayacak", headers=headers)
        assert resp.status_code == 200, resp.get_data(as_text=True)
        assert "results" in resp.get_json()


class TestCompareAnalytics:
    """Karşılaştırma analizi testleri."""

    def test_compare_module_exists(self):
        """Karşılaştırma modülü mevcut mu?"""
        from app.compare import analytics

        assert analytics is not None

    def test_compare_blueprint(self):
        """Karşılaştırma blueprint'i var mı?"""
        from app.compare.analytics import compare_service_bp

        assert compare_service_bp is not None


class TestUserProfile:
    """Kullanıcı profili testleri."""

    def test_users_module_exists(self):
        """Kullanıcı modülü mevcut mu?"""
        from app.users import profile

        assert profile is not None

    def test_users_blueprint(self):
        """Kullanıcı blueprint'i var mı?"""
        from app.users.profile import users_service_bp

        assert users_service_bp is not None


class TestSensorData:
    """Sensör veri testleri."""

    def test_sensors_module_exists(self):
        """Sensör modülü mevcut mu?"""
        from app.sensors import data

        assert data is not None

    def test_sensors_blueprint(self):
        """Sensör blueprint'i var mı?"""
        from app.sensors.data import sensors_data_bp

        assert sensors_data_bp is not None


class TestPushNotifications:
    """Push bildirim testleri."""

    def test_push_blueprint(self):
        """Canlı push blueprint'i var mı?"""
        from app.push import push_bp

        assert push_bp is not None


class TestImageUpload:
    """Görsel yükleme testleri."""

    def test_image_upload_blueprint(self):
        """Canlı görsel blueprint'i var mı?"""
        from app.images import images_bp

        assert images_bp is not None


class TestMLPredictions:
    """ML tahmin endpoint'leri (``app.ml.predictions``)."""

    def _auth(self, client):
        from tests.conftest import auth_headers
        from tests.conftest import login_and_token
        from tests.conftest import register_user

        register_user(client, email="ml-pred@ciftci.com")
        return auth_headers(login_and_token(client, email="ml-pred@ciftci.com"))

    def test_ml_predictions_module_exists(self):
        """ML tahmin modülü mevcut mu?"""
        from app.ml import predictions

        assert predictions is not None

    def test_ml_predictions_blueprint(self):
        """ML tahmin blueprint'i var mı?"""
        from app.ml.predictions import ml_predictions_bp

        assert ml_predictions_bp is not None

    def test_irrigation_prediction_needed(self, client):
        headers = self._auth(client)
        resp = client.post(
            "/api/ml/irrigation",
            json={"soil_moisture": 20, "temperature": 35, "humidity": 40},
            headers=headers,
        )
        assert resp.status_code == 200
        body = resp.get_json()
        assert body["needs_irrigation"] is True
        assert body["recommended_duration_minutes"] > 0

    def test_irrigation_prediction_not_needed(self, client):
        headers = self._auth(client)
        resp = client.post(
            "/api/ml/irrigation",
            json={"soil_moisture": 80, "temperature": 20, "humidity": 60},
            headers=headers,
        )
        assert resp.status_code == 200
        assert resp.get_json()["needs_irrigation"] is False

    def test_irrigation_prediction_requires_auth(self, client):
        resp = client.post("/api/ml/irrigation", json={"soil_moisture": 20})
        assert resp.status_code == 401

    def test_crop_yield_prediction(self, client):
        headers = self._auth(client)
        resp = client.post(
            "/api/ml/crop-yield",
            json={"crop_type": "corn", "area_hectares": 2},
            headers=headers,
        )
        assert resp.status_code == 200
        body = resp.get_json()
        assert body["estimated_yield_tons"] == 12
        assert body["unit"] == "tons"

    def test_crop_yield_prediction_defaults(self, client):
        headers = self._auth(client)
        resp = client.post("/api/ml/crop-yield", json={}, headers=headers)
        assert resp.status_code == 200
        assert resp.get_json()["crop_type"] == "wheat"

    def test_prediction_history(self, client):
        headers = self._auth(client)
        client.post("/api/ml/irrigation", json={"soil_moisture": 20}, headers=headers)

        resp = client.get("/api/ml/history", headers=headers)
        assert resp.status_code == 200
        body = resp.get_json()
        assert body["count"] >= 1
        assert body["predictions"][0]["type"] == "irrigation"


class TestUtilitiesHelpers:
    """Yardımcı araçlar testleri."""

    def test_utilities_helpers_module_exists(self):
        """Yardımcı araçlar modülü mevcut mu?"""
        from app.utilities import routes

        assert routes.utilities_bp is not None


class TestChangelog:
    """Değişiklik günlüğü testleri."""

    def test_changelog_module_exists(self):
        """Değişiklik günlüğü modülü mevcut mu?"""
        from app.api import changelog

        assert changelog is not None

    def test_changelog_blueprint(self):
        """Değişiklik günlüğü blueprint'i var mı?"""
        from app.api.changelog import changelog_bp

        assert changelog_bp is not None
