"""
Kapsamlı Proje Test Suite
==========================
Tüm modüller için entegrasyon ve birim testleri.
"""

import json

import pytest


class TestProjectStructure:
    """Proje yapısı testleri."""

    def test_app_module_exists(self):
        """App modülü mevcut mu?"""
        import app

        assert app is not None

    def test_create_app_factory(self):
        """App factory çalışıyor mu?"""
        from app import create_app

        app = create_app()
        assert app is not None

    def test_config_loaded(self):
        """Konfigürasyon yüklendi mi?"""
        from app.core.config import Config

        assert Config is not None
        assert hasattr(Config, "MONGO_URI")
        assert hasattr(Config, "SECRET_KEY")

    def test_all_blueprints_registered(self):
        """Tüm blueprint'ler kayıtlı mı?"""
        from app import create_app

        app = create_app()
        # Blueprint'lerin varlığını kontrol et
        assert "authentication" in app.blueprints
        assert "users" in app.blueprints
        assert "monitoring" in app.blueprints


class TestDatabaseLayer:
    """Veritabanı katmanı testleri."""

    def test_database_connection(self):
        """Veritabanı bağlantısı çalışıyor mu?"""
        from app.database import db

        assert db is not None

    def test_mongodb_ping(self):
        """MongoDB ping çalışıyor mu?"""
        # 9.97: burada `db.command(...)` çağrılıyordu ama `db` bir
        # `Collections` nesnesidir (property tabanlı koleksiyon
        # erişimi) ve `command` metodu YOKTUR. AttributeError
        # `except Exception` tarafından yutuluyor ve test her koşuda
        # sessizce SKIP oluyordu — yani MongoDB erişilemez olsa da
        # olmasa da yeşil kalıyordu. Doğru erişim `db_instance`.
        from app.database import db_instance

        try:
            result = db_instance.command("ping")
        except Exception as exc:  # noqa: BLE001 - baglanti yoksa atla
            pytest.skip(f"MongoDB bağlantısı yok: {exc}")
        assert result["ok"] == 1.0, result

    def test_redis_connection(self):
        """Redis bağlantısı çalışıyor mu?"""
        from app.services.cache import cache

        try:
            assert cache is not None
        except Exception:
            pytest.skip("Redis bağlantısı yok")


class TestAuthentication:
    """Kimlik doğrulama testleri."""

    def test_jwt_token_creation(self):
        """JWT token oluşturma çalışıyor mu?"""
        from app import create_app
        from app.core.security import create_token

        app = create_app()
        with app.app_context():
            token = create_token({"user_id": "test123"})
            assert token is not None
            assert isinstance(token, str)

    def test_jwt_token_decode(self):
        """JWT token decode çalışıyor mu?"""
        from app import create_app
        from app.core.security import create_token
        from app.core.security import decode_token

        app = create_app()
        with app.app_context():
            token = create_token({"user_id": "test123"})
            payload = decode_token(token)
            assert payload is not None
            assert payload["user_id"] == "test123"

    def test_device_token_hashing(self):
        """Device token SHA256 hashleme (app.core.security) çalışıyor mu?"""
        from app.core.security import hash_device_token

        token = "test_password_123"
        digest = hash_device_token(token)
        assert digest is not None
        assert digest != token  # plaintext saklanmaz
        assert len(digest) == 64  # sha256 hexdigest uzunluğu
        assert digest == hash_device_token(token)  # deterministik

    def test_2fa_generation(self):
        """2FA secret oluşturma çalışıyor mu?"""
        from app.authentication.two_factor import generate_secret

        secret = generate_secret()
        assert secret is not None
        assert len(secret) > 0


class TestServices:
    """Servis katmanı testleri."""

    def test_cache_service(self):
        """Cache servisi çalışıyor mu?"""
        from app.services.cache import cache

        assert cache is not None

    def test_monitoring_service(self):
        """Monitoring servisi çalışıyor mu?"""
        from app.services.monitoring import metrics

        assert metrics is not None

    def test_audit_service(self):
        """Audit log servisi çalışıyor mu?"""
        from app.services.audit import AuditLogger

        assert AuditLogger is not None

    def test_websocket_service(self):
        """WebSocket servisi çalışıyor mu?"""
        from app.services.websocket import socketio

        assert socketio is not None


class TestAPIRoutes:
    """API route testleri."""

    def test_health_endpoint(self):
        """Health endpoint çalışıyor mu?"""
        from app import create_app

        app = create_app()
        with app.test_client() as client:
            response = client.get("/health")
            assert response.status_code == 200
            data = json.loads(response.data)
            # Redis olmadığı için "degraded" veya "healthy" olabilir
            assert data["status"] in ["healthy", "degraded"]
            assert "mongo" in data
            assert "redis" in data

    def test_login_page(self):
        """Login sayfasi gercekten giris formu icermeli."""
        from app import create_app

        app = create_app()
        with app.test_client() as client:
            response = client.get("/login")
            assert response.status_code == 200
            body = response.get_data(as_text=True).lower()
            assert "<form" in body, "giris formu yok"
            assert 'type="password"' in body, "sifre alani yok"
            assert "</html>" in body, "eksik HTML dokumani"

    def test_register_page(self):
        """Register sayfasi gercekten kayit formu icermeli."""
        from app import create_app

        app = create_app()
        with app.test_client() as client:
            response = client.get("/register")
            assert response.status_code == 200
            body = response.get_data(as_text=True).lower()
            assert "<form" in body, "kayit formu yok"
            assert (
                'type="email"' in body or 'type="password"' in body
            ), "e-posta/sifre alani yok"
            assert "</html>" in body, "eksik HTML dokumani"

    def test_dashboard_page(self):
        """Dashboard sayfasi TAM HTML dokumani donmeli."""
        from app import create_app

        app = create_app()
        with app.test_client() as client:
            response = client.get("/dashboard")
            assert response.status_code == 200
            body = response.get_data(as_text=True)
            assert "TOPRAK" in body, "dashboard kabuk sayfasi eksik"
            assert "</html>" in body.lower(), "eksik HTML dokumani"

    def test_404_handler(self):
        """404 handler çalışıyor mu?"""
        from app import create_app

        app = create_app()
        with app.test_client() as client:
            response = client.get("/nonexistent-page")
            assert response.status_code == 404

    def test_api_404_handler(self):
        """API 404 handler çalışıyor mu?"""
        from app import create_app

        app = create_app()
        with app.test_client() as client:
            response = client.get("/api/nonexistent")
            assert response.status_code == 404
            data = json.loads(response.data)
            assert "error" in data


class TestMLModels:
    """ML model testleri."""

    def test_irrigation_model_training(self):
        """Sulama modeli eğitimi çalışıyor mu?"""
        from ai.training.train_models import train_irrigation_model

        result = train_irrigation_model()
        assert "accuracy" in result
        assert result["accuracy"] > 0.5

    def test_duration_model_training(self):
        """Süre modeli eğitimi çalışıyor mu?"""
        from ai.training.train_models import train_duration_model

        result = train_duration_model()
        assert "rmse" in result
        assert result["rmse"] < 10

    def test_decision_tree_predict(self):
        """Decision Tree tahmin çalışıyor mu?"""
        from ai.training.train_models import SimpleDecisionTree

        X = [[1, 2], [3, 4], [5, 6], [7, 8]]
        y = [0, 0, 1, 1]
        model = SimpleDecisionTree(max_depth=3)
        model.fit(X, y)
        pred = model.predict([[2, 3]])
        assert pred[0] in [0, 1]

    def test_linear_regression_predict(self):
        """Linear Regression tahmin çalışıyor mu?"""
        from ai.training.train_models import SimpleLinearRegression

        X = [[1], [2], [3], [4]]
        y = [2, 4, 6, 8]
        model = SimpleLinearRegression()
        model.fit(X, y)
        pred = model.predict([[5]])
        assert abs(pred[0] - 10) < 1


class TestAIServices:
    """AI servis testleri."""

    def test_crop_recommender(self):
        """Mahsul önerici çalışıyor mu?"""
        from ai.services.crop_recommender import CropRecommender

        recommender = CropRecommender()
        result = recommender.recommend({"soil_type": "clay", "climate": "temperate"})
        assert isinstance(result, list)

    def test_irrigation_predictor(self):
        """Sulama tahminci çalışıyor mu?"""
        from ai.services.irrigation_predictor import IrrigationPredictor

        predictor = IrrigationPredictor()
        result = predictor.predict(humidity=30, temperature=35)
        assert result["success"] is True
        assert "irrigate" in result

    def test_anomaly_detector(self):
        """Anomali dedektörü çalışıyor mu?"""
        from ai.services.anomaly_detector import AnomalyDetector

        detector = AnomalyDetector()
        result = detector.check({"soil_moisture": 150, "temperature": 35})
        assert isinstance(result, list)


class TestFrontend:
    """Frontend testleri."""

    def test_css_file_exists(self):
        """CSS dosyası mevcut mu?"""
        import os

        assert os.path.exists("frontend/static/css/style.css")

    def test_js_files_exist(self):
        """JS dosyaları mevcut mu?"""
        import os

        assert os.path.exists("frontend/static/js/app.js")
        assert os.path.exists("frontend/static/js/theme.js")

    def test_templates_exist(self):
        """Template dosyaları mevcut mu?"""
        import os

        templates = ["login.html", "register.html", "dashboard.html", "cihazlar.html"]
        for template in templates:
            path = f"frontend/templates/{template}"
            assert os.path.exists(path), f"{path} bulunamadı"

    def test_theme_toggle_in_base(self):
        """Base template'de theme toggle var mı?"""
        with open("frontend/templates/base.html", "r", encoding="utf-8") as f:
            content = f.read()
        assert (
            "theme-toggle" in content
            or "theme.js" in content
            or "data-theme" in content
        )


class TestDocker:
    """Docker yapılandırma testleri."""

    def test_docker_compose_exists(self):
        """Docker Compose dosyası mevcut mu?"""
        import os

        assert os.path.exists(os.path.join("docker", "docker-compose.prod.yml")) or (
            os.path.exists("docker-compose.yml")
        )

    def test_dockerfile_exists(self):
        """Üretim Dockerfile'ı mevcut mu? (P1-4: 4 → 2, kanonik dosya prod)"""
        import os

        assert os.path.exists("docker/Dockerfile.prod")
        assert os.path.exists("docker/Dockerfile.test")

    def test_nginx_config_exists(self):
        """Nginx config mevcut mu?"""
        import os

        assert os.path.exists("docker/nginx.conf")


class TestCICD:
    """CI/CD yapılandırma testleri."""

    def test_ci_workflow_exists(self):
        """CI workflow dosyası mevcut mu?"""
        import os

        assert os.path.exists(".github/workflows/ci.yml")

    def test_cicd_workflow_exists(self):
        """CI/CD workflow dosyası mevcut mu?"""
        import os

        assert os.path.exists(".github/workflows/ci.yml")

    def test_dependabot_exists(self):
        """Dependabot config mevcut mu?"""
        import os

        assert os.path.exists(".github/dependabot.yml")


class TestSecurity:
    """Güvenlik testleri."""

    def test_env_file_exists(self):
        """Yapilandirma açık: .env dosyası VEYA ortam değişkenleri mevcut."""
        import os

        has_env_file = os.path.exists(".env")
        has_env_vars = bool(os.environ.get("SECRET_KEY")) and bool(
            os.environ.get("MONGO_URI") or os.environ.get("MONGO_DB_NAME")
        )
        assert has_env_file or has_env_vars

    def test_gitignore_exists(self):
        """Gitignore mevcut mu?"""
        import os

        assert os.path.exists(".gitignore")

    def test_gitignore_contains_env(self):
        """Gitignore .env içeriyor mu?

        9.67: burada `encoding` verilmediği için Windows'ta `cp1254`
        (Türkçe kod sayfası) kullanılıyordu; `.gitignore` içindeki
        Türkçe karakterli yorum satırları `UnicodeDecodeError` fırlatıyor
        ve test kiriliyordu. Dosya UTF-8; acikca belirtmek zorunlu.
        """
        with open(".gitignore", "r", encoding="utf-8") as f:
            content = f.read()
        assert ".env" in content

    def test_security_headers(self):
        """Güvenlik başlıkları ayarlanmış mı?"""
        from app import create_app

        app = create_app()
        with app.test_client() as client:
            response = client.get("/health")
            # Güvenlik başlıkları kontrolü
            assert response.headers.get("X-Content-Type-Options") == "nosniff"


class TestPerformance:
    """Performans testleri."""

    def test_health_response_time(self):
        """Health endpoint response time < 100ms?"""
        import time

        from app import create_app

        app = create_app()
        with app.test_client() as client:
            start = time.time()
            response = client.get("/health")
            elapsed = (time.time() - start) * 1000
            assert elapsed < 100  # 100ms altı

    def test_concurrent_requests(self):
        """Eszamanli istekler kayip vermemeli; tum govde tutarli olmali."""
        import concurrent.futures

        from app import create_app

        app = create_app()

        def make_request():
            with app.test_client() as client:
                return client.get("/health").get_json()["status"]

        with concurrent.futures.ThreadPoolExecutor(max_workers=10) as executor:
            futures = [executor.submit(make_request) for _ in range(10)]
            results = [f.result() for f in concurrent.futures.as_completed(futures)]

        assert len(results) == 10, f"bazi istekler kayboldu: {len(results)}"
        assert len(set(results)) == 1, f"eszamanli istekler tutarsiz: {set(results)}"
