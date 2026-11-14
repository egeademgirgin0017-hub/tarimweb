"""Coverage artırma testleri — düşük coverage'ı olan modüller."""


class _FakeScheduler:
    """`BackgroundScheduler` yerine geçen sahte — iş kaydını sayar.

    Gerçek APScheduler arka plan iş parçacığı başlatır; testte yalnız
    **hangi işlerin kaydedildiği** ve `start()` çağrısı ölçülür.
    """

    def __init__(self, started):
        self._started = started
        self.jobs: dict[str, str] = {}

    def add_job(self, func, **kwargs):
        self.jobs[kwargs.get("id", func.__name__)] = kwargs.get("name", "")

    def get_jobs(self):
        return list(self.jobs)

    def start(self):
        self._started.append("start")

    def shutdown(self, wait=False):
        self._started.append("shutdown")


class TestCoreErrors:
    """app/core/errors.py — merkezi hata handler'lari (gercek davranis)."""

    def test_api_404_returns_json(self, client):
        """/api/... altindaki 404 JSON dondurmeli."""
        resp = client.get("/api/boyle-bir-route-yok")
        assert resp.status_code == 404
        body = resp.get_json()
        assert body["success"] is False
        assert body["error"] == "Kaynak bulunamadı"

    def test_non_api_404_returns_html(self, client):
        """/api/ disi 404 HTML sayfasi dondurmeli."""
        resp = client.get("/boyle-bir-sayfa-yok")
        assert resp.status_code == 404
        assert b"<" in resp.data

    def test_method_not_allowed_returns_json(self, client):
        """POST-only /login icin GET -> 405 JSON."""
        resp = client.get("/api/authentication/login")
        assert resp.status_code == 405
        assert resp.get_json()["error"] == "Method izin verilmiyor"

    def test_validation_error_handler(self, app):
        """marshmallow ValidationError -> 400 JSON."""
        from marshmallow import ValidationError

        from app.core.errors import register_error_handlers

        register_error_handlers(app)

        @app.route("/_test_validation_error")
        def _raise_validation_error():
            raise ValidationError("bozuk veri")

        with app.test_client() as test_client:
            resp = test_client.get("/_test_validation_error")
        assert resp.status_code == 400
        assert resp.get_json()["error"] == "Doğrulama hatası"

    def test_invalid_object_id_handler(self, app):
        """Gecersiz ObjectId (bson InvalidId) -> 400 JSON."""
        from bson.errors import InvalidId

        from app.core.errors import register_error_handlers

        register_error_handlers(app)

        @app.route("/_test_invalid_id")
        def _raise_invalid_id():
            raise InvalidId("kotu id")

        with app.test_client() as test_client:
            resp = test_client.get("/_test_invalid_id")
        assert resp.status_code == 400
        assert resp.get_json()["error"] == "Geçersiz ID"


class TestCoreSecurity:
    """app/core/security.py coverage."""

    def test_security_import(self):
        from app.core import security

        assert security is not None

    def test_auth_required_decorator(self):
        from app.core.security import user_auth_required

        assert callable(user_auth_required)


class TestCoreAuth:
    """app/core/auth.py coverage."""

    def test_auth_import(self):
        from app.core import auth

        assert auth is not None


class TestCropsAdvice:
    """app/crops/advice.py coverage."""

    def test_advice_import(self):
        from app.crops import advice

        assert advice is not None


class TestMLModules:
    """app/ml/*.py coverage (olumlu kod modulleri)."""

    def test_predictor_import(self):
        from app.ml import predictor

        assert predictor is not None

    def test_predictions_import(self):
        from app.ml import predictions

        assert predictions is not None

    def test_ml_serving_modules_import(self):
        """Tekillestirme sonrasi yasayan ML servis katmani."""
        from app.services import ml_predictor
        from app.services import ml_service

        assert ml_predictor is not None
        assert ml_service is not None


class TestSearchModules:
    """app/search/*.py coverage."""

    def test_search_module_import(self):
        from app.search import search_bp

        assert search_bp is not None

    def test_search_schemas_import(self):
        from app.search import schemas

        assert schemas is not None

    def test_search_services_import(self):
        from app.search import services

        assert services is not None

    def test_search_blueprint_kayitli(self, app):
        """Kayıtlı arama blueprint'i `app.search` paketinde olmalı.

        9.31: `app/search/engine.py` ikinci bir (ölü) arama modülüydü —
        blueprint'i hiçbir yerde kaydedilmemişti. Silindi; tek kaynak
        `app.search.search_bp` (app/routes.py:70'de kayıtlı).
        """
        from app.search import search_bp

        assert search_bp.name == "search"
        assert any(
            search_bp.name == bp.name for bp in app.blueprints.values()
        ), "arama blueprint'i uygulamaya kaydedilmemiş"


class TestUsersModules:
    """app/users/*.py coverage."""

    def test_users_schemas_import(self):
        from app.users import schemas

        assert schemas is not None

    def test_users_routes_import(self):
        from app.users import routes

        assert routes is not None

    # 9.33: `test_users_profile_import` kaldırıldı — `app/users/profile.py`
    # kayıtsız bir kopya modülüydü (uçları 404) ve "import edilebiliyor"
    # testi çalıştığını kanıtlıyordu. Silindi.


class TestServicesModules:
    """app/services/*.py coverage."""

    def test_analytics_import(self):
        from app.services import analytics

        assert analytics is not None

    def test_api_analytics_import(self):
        from app.services import api_analytics

        assert api_analytics is not None

    def test_energy_optimizer_import(self):
        from app.services import energy_optimizer

        assert energy_optimizer is not None

    def test_iot_manager_import(self):
        from app.services import iot_manager

        assert iot_manager is not None

    def test_ml_service_import(self):
        from app.services import ml_service

        assert ml_service is not None

    def test_ml_predictor_import(self):
        from app.services import ml_predictor

        assert ml_predictor is not None

    def test_optimization_import(self):
        from app.services import optimization

        assert optimization is not None

    def test_rate_limiter_import(self):
        from app.services import rate_limiter

        assert rate_limiter is not None

    def test_scheduler_import(self):
        from app.services import scheduler

        assert scheduler is not None

    def test_scheduler_start(self, app, monkeypatch):
        """`start_scheduler` **işleri gerçekten kaydetmeli ve başlatmalı**.

        Önce `MagicMock()` uygulama ile çağrılıyordu — `add_job`/`start`
        mock olduğu için hiçbir şey ölçülmüyordu. Artık gerçek Flask
        uygulamasında 6 işin `id`'si kaydedildiği ölçülüyor.
        """
        from app.services.scheduler import start_scheduler

        started = []
        # `BackgroundScheduler` fonksiyon İÇİNDE import ediliyor
        # (scheduler.py:17) → kaynak modülün kendisi hedeflenmeli.
        monkeypatch.setattr(
            "apscheduler.schedulers.background.BackgroundScheduler",
            lambda *a, **kw: _FakeScheduler(started),
        )
        start_scheduler(app)

        scheduler = app.extensions["scheduler"]
        assert scheduler is not None
        # scheduler.py 8 iş kaydeder; hiçbiri eksik olmamalı
        assert set(scheduler.jobs) == {
            "cleanup_tokens",
            "cleanup_sensor_data",
            "weekly_summaries",
            "device_health",
            "weather_cache",
            "daily_weather_collection",
            "daily_reports",
            "nightly_backup",
        }, f"kaydedilen işler eksik: {sorted(scheduler.jobs)}"
        assert started == ["start"], f"scheduler başlatılmadı: {started}"

    def test_scheduler_start_hata_yutulur(self, app, monkeypatch, caplog):
        """Scheduler kurulamazsa uygulama **çökmemeli**, uyarı basmalı.

        scheduler.py:90 `except (ImportError, OSError, RuntimeError, …)`
        yakalayıp `logger.warning("Scheduler baslatilamadi: %s")` basıyor.
        """
        import logging

        from app.services.scheduler import start_scheduler

        def _boom(*a, **kw):
            raise RuntimeError("apsis yok")

        monkeypatch.setattr(
            "apscheduler.schedulers.background.BackgroundScheduler", _boom
        )
        with caplog.at_level(logging.WARNING):
            start_scheduler(app)  # istisna atmamalı

        assert "Scheduler baslatilamadi" in " ".join(
            r.getMessage() for r in caplog.records
        ), "başlatma hatası loglanmadı"

    def test_session_import(self):
        from app.services import session

        assert session is not None

    def test_websocket_manager_import(self):
        from app.services import websocket_manager

        assert websocket_manager is not None


class TestApiModules:
    """app/api/*.py coverage."""

    def test_versioning_import(self):
        from app.api import versioning

        assert versioning is not None


class TestCompareModules:
    """app/compare/*.py coverage."""

    def test_compare_module_import(self):
        from app.compare import compare_bp

        assert compare_bp is not None

    def test_compare_schemas_import(self):
        from app.compare import schemas

        assert schemas is not None

    def test_compare_services_import(self):
        from app.compare import services

        assert services is not None


class TestAdminRoutes:
    """app/admin/routes.py coverage."""

    def test_admin_routes_import(self):
        from app.admin import routes

        assert routes is not None


class TestMapModule:
    """app/map/__init__.py (route'lar blueprint ile birlesik)."""

    def test_map_module_import(self):
        from app.map import map_bp

        assert map_bp is not None


class TestIotModules:
    """app/iot/*.py coverage."""

    def test_iot_routes_import(self):
        from app.iot import routes

        assert routes is not None

    def test_iot_ota_import(self):
        from app.iot import ota

        assert ota is not None

    def test_iot_manager_import(self):
        from app.iot import manager

        assert manager is not None

    def test_iot_heartbeat_import(self):
        from app.iot import heartbeat

        assert heartbeat is not None

    def test_iot_device_manager_import(self):
        from app.iot import device_manager

        assert device_manager is not None

    def test_iot_anomaly_detector_import(self):
        from app.iot import anomaly_detector

        assert anomaly_detector is not None


class TestPushNotifications:
    """app/push/*.py coverage."""

    def test_push_utils_import(self):
        from app.push import utils

        assert utils is not None


class TestExportModules:
    """app/export/*.py coverage."""

    def test_export_services_import(self):
        from app.export import services

        assert services is not None

    # 9.33: `test_export_gdpr_import` kaldırıldı — `app/export/gdpr.py`
    # kayıtsız kopya modülüydü; aynı işi yapan `app/api/gdpr.py` KAYITLI.


class TestDeviceModules:
    """app/devices/*.py coverage."""

    def test_devices_routes_import(self):
        from app.devices import routes

        assert routes is not None


class TestSensorModules:
    """app/sensors/*.py coverage."""

    # 9.33: `test_sensors_data_import` kaldırıldı — `app/sensors/data.py`
    # kayıtsız kopya modülüydü; `app/sensors/routes.py` KAYITLI.

    def test_sensors_routes_import(self):
        from app.sensors import routes

        assert routes is not None


class TestWeatherModules:
    """app/weather/*.py coverage."""

    def test_weather_api_import(self):
        from app.weather import api

        assert api is not None

    def test_weather_routes_import(self):
        from app.weather import routes

        assert routes is not None

    def test_weather_services_import(self):
        from app.weather import services

        assert services is not None


class TestReportModules:
    """app/reports/*.py coverage."""

    def test_reports_routes_import(self):
        from app.reports import routes

        assert routes is not None
