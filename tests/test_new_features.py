"""
Yeni Özellikler Test Suite
===========================
Son eklenen modüllerin testleri.
"""


class TestIrrigationOptimization:
    """Sulama optimizasyonu testleri.

    9.33: `optimization_bp` **hiçbir yerde kayıtlı değildi** → `/api/optimization/*`
    uçları 404 döndürüyordu. Blueprint kaldırıldı; saf hesaplama fonksiyonları
    korundu ve **gerçek davranış** burada ölçülüyor.
    """

    def test_saf_hesaplama_dogru_sure_donduruyor(self):
        """Öneri süresi toprak nemine göre hesaplanmalı (0–60 dk arası)."""
        from bson import ObjectId

        from app.analytics.optimization import calculate_irrigation

        field = {"_id": ObjectId(), "name": "Tarla"}
        kuru = calculate_irrigation(field, {"soil_moisture": 20, "temperature": 25}, {})
        assert kuru["needs_irrigation"] is True
        assert 0 < kuru["recommended_duration_minutes"] <= 60

        normal = calculate_irrigation(
            field, {"soil_moisture": 60, "temperature": 25}, {}
        )
        assert normal["needs_irrigation"] is False
        assert normal["recommended_duration_minutes"] == 0

    def test_yagmur_sureyi_azaltir(self):
        """Yağmur ihtimali yüksekse öneri süresi kısalmalı, su tasarrufu artmalı."""
        from bson import ObjectId

        from app.analytics.optimization import calculate_irrigation

        rec = calculate_irrigation(
            {"_id": ObjectId()},
            {"soil_moisture": 20, "temperature": 25},
            {"rain_probability": 80},
        )
        kuru = calculate_irrigation(
            {"_id": ObjectId()},
            {"soil_moisture": 20, "temperature": 25},
            {"rain_probability": 0},
        )
        assert (
            rec["recommended_duration_minutes"] < kuru["recommended_duration_minutes"]
        )
        assert rec["water_saved_liters"] > 0

    def test_eksik_veride_guvenli_varsayilan(self):
        """Sensör verisi yoksa makul varsayılanlarla sulama önermemeli."""
        from bson import ObjectId

        from app.analytics.optimization import calculate_irrigation

        rec = calculate_irrigation({"_id": ObjectId()}, None, {})
        assert rec["soil_moisture"] == 50
        assert rec["temperature"] == 25
        assert rec["needs_irrigation"] is False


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
    """GDPR veri dışa aktarma testleri.

    9.33: `app/export/gdpr.py` **kayıtsız** ikinci bir dışa aktarma modülüydü
    (`/api/export/user-data`, `/delete-account`) → 404. Aynı işi yapan ve
    KAYITLI `app/api/gdpr.py` (`/api/gdpr/export`, `/delete-account`) vardır.
    """

    def test_gdpr_ucu_gercekten_calisiyor(self, client):
        """Kayıtlı GDPR ucu HTTP ile yanıt vermeli (import kontrolü değil)."""
        resp = client.get("/api/gdpr/export")
        # Kimliksiz istek reddedilmeli; kritik olan 404/500 DEĞIL 401/403 olması
        assert resp.status_code in (401, 403), resp.get_data(as_text=True)


class TestAutomationRules:
    """Otomasyon kural testleri.

    9.33: `app/automation/rules.py` kayıtsız ikinci bir kural modülüydü
    (`/api/automation-rules/*`) → 404. Aynı işi yapan ve KAYITLI
    `app/automation/routes.py` (`/api/automation/rules`) vardır.
    """

    def test_automation_ucu_gercekten_calisiyor(self, client):
        """Kayıtlı otomasyon ucu 404 DEĞIL, yetki hatası dönmeli."""
        resp = client.get("/api/automation/rules")
        assert resp.status_code in (401, 403), resp.get_data(as_text=True)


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
    """Karşılaştırma analizi testleri.

    9.33: `app/compare/analytics.py` kayıtsız ikinci bir karşılaştırma
    modülüydü (`/api/compare/farms|crops|yield`) → 404. KAYITLI
    `app/compare/__init__.py` (`/api/compare/devices`) vardır.
    """

    def test_compare_ucu_gercekten_calisiyor(self, client):
        """Kayıtlı karşılaştırma ucu 404 DEĞIL, yetki hatası dönmeli."""
        resp = client.get("/api/compare/devices")
        assert resp.status_code in (401, 403), resp.get_data(as_text=True)


class TestUserProfile:
    """Kullanıcı profili testleri.

    9.33: `app/users/profile.py` kayıtsız ikinci bir profil modülüydü
    (`/api/users/profile`, `/preferences`) → 404. KAYITLI
    `app/users/routes.py` aynı yolları veriyor.
    """

    def test_profile_ucu_gercekten_calisiyor(self, client):
        """Kayıtlı profil ucu 404 DEĞIL, yetki hatası dönmeli."""
        resp = client.get("/api/users/profile")
        assert resp.status_code in (401, 403), resp.get_data(as_text=True)


class TestSensorData:
    """Sensör veri testleri.

    9.33: `app/sensors/data.py` kayıtsız ikinci bir sensör modülüydü
    (`/api/sensors/readings|latest|stats`) → 404. KAYITLI
    `app/sensors/routes.py` (`/api/sensors/data`) vardır.
    """

    def test_sensor_ucu_gercekten_calisiyor(self, client):
        """Kayıtlı sensör ucu 404 DEĞIL, gerçek bir yanıt vermeli.

        `GET /api/sensors/data` yalnız POST destekliyor → 405, "yol var"
        demektir. Asıl ölçüm: **404** almamak (yol kayıtsız demektir).
        """
        resp = client.get("/api/sensors/data")
        assert resp.status_code != 404, "sensör ucu kayıtsız (404)"

        # Doğru metotla yetki hatası dönmeli
        post = client.post("/api/sensors/data", json={"temperature": 1})
        assert post.status_code in (401, 403), post.get_data(as_text=True)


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
    """Değişiklik günlüğü testleri.

    9.33: `app/api/changelog.py` kayıtsız bir uçtu → 404. Ayrıca uç
    **uydurma sürümler** döndürüyordu (3.0.0/2.0.0/1.0.0) — projenin
    gerçek sürümü `pyproject.toml`'da **0.1.0**. Kullanıcıya yanlış sürüm
    geçmişi göstermektense uç kaldırıldı; kaynak dosya `CHANGELOG.md`.
    """

    def test_changelog_dosyasi_gercek_surumu_yansitiyor(self):
        """CHANGELOG.md gerçek sürümle tutarlı olmalı (uydurma sürüm yok)."""
        import tomllib
        from pathlib import Path

        root = Path(__file__).resolve().parents[1]
        pyproject = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
        real_version = pyproject["project"]["version"]
        text = (root / "CHANGELOG.md").read_text(encoding="utf-8")
        assert (
            real_version in text
        ), f"CHANGELOG.md gerçek sürümü ({real_version}) içermiyor"
        for fake in ("3.0.0", "2.0.0"):
            assert f"[{fake}]" not in text, f"uydurma sürüm {fake} dosyada"
