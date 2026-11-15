"""app/core/config.py validate_config() üretim fail-fast kontrollerinin testleri.

Bu testler, üretimde (FLASK_ENV=production) zayıf SECRET_KEY veya boş
CORS_ORIGINS ile uygulamanın başlatılamamasını (fail-fast) kilitler.
"""

import pytest

from app.core.config import Config
from app.core.config import validate_config

# Rastgele görünen, varsayılan olmayan güçlü anahtar
STRONG_SECRET = "f3a1" * 16


@pytest.fixture()
def production_config(monkeypatch):
    """Config'i geçerli bir üretim konfigürasyonuna ayarlar (monkeypatch ile)."""
    monkeypatch.setattr(Config, "FLASK_ENV", "production")
    monkeypatch.setattr(Config, "SECRET_KEY", STRONG_SECRET)
    monkeypatch.setattr(Config, "CORS_ORIGINS", "https://tarim.example.com")
    monkeypatch.setattr(Config, "SESSION_COOKIE_SECURE", True)
    monkeypatch.setattr(Config, "TRUST_PROXY", True)
    monkeypatch.setattr(Config, "RATELIMIT_STORAGE_URI", "redis://redis:6379/0")
    return Config


class TestProductionFailFast:
    def test_valid_production_config_returns_no_critical_error(self, production_config):
        # Kritik hata yok; SMTP/VAPID gibi kritik olmayan uyarilar donebilir.
        assert isinstance(validate_config(), list)

    @pytest.mark.parametrize(
        "weak_key",
        [
            "",
            "dev-secret-change-me",
            "tarim-platform-secret-key-256-bit-prod-CHANGE-ME-IN-PRODUCTION-32bytes",
        ],
    )
    def test_weak_secret_key_fails_fast_in_production(
        self, production_config, monkeypatch, weak_key
    ):
        monkeypatch.setattr(Config, "SECRET_KEY", weak_key)
        with pytest.raises(RuntimeError, match="SECRET_KEY"):
            validate_config()

    def test_empty_cors_origins_fails_fast_in_production(
        self, production_config, monkeypatch
    ):
        monkeypatch.setattr(Config, "CORS_ORIGINS", "")
        with pytest.raises(RuntimeError, match="CORS_ORIGINS"):
            validate_config()


class TestDevelopmentWarnings:
    def test_default_secret_key_warns_but_does_not_raise(self, monkeypatch):
        monkeypatch.setattr(Config, "FLASK_ENV", "development")
        monkeypatch.setattr(Config, "SECRET_KEY", "dev-secret-change-me")
        monkeypatch.setattr(Config, "CORS_ORIGINS", "")
        warnings = validate_config()
        assert any("SECRET_KEY" in w for w in warnings)
        assert any("CORS_ORIGINS" in w for w in warnings)

    def test_memory_rate_limit_warning(self, monkeypatch):
        monkeypatch.setattr(Config, "RATELIMIT_STORAGE_URI", "memory://")
        assert any("memory" in w for w in validate_config())


class TestCreateAppFailFast:
    def test_create_app_refuses_to_start_with_weak_secret_key(self, monkeypatch):
        from app import create_app

        monkeypatch.setattr(Config, "FLASK_ENV", "production")
        monkeypatch.setattr(Config, "SECRET_KEY", "dev-secret-change-me")
        with pytest.raises(RuntimeError, match="SECRET_KEY"):
            create_app()

    def test_create_app_refuses_to_start_with_empty_cors(self, monkeypatch):
        from app import create_app

        monkeypatch.setattr(Config, "FLASK_ENV", "production")
        monkeypatch.setattr(Config, "SECRET_KEY", STRONG_SECRET)
        monkeypatch.setattr(Config, "CORS_ORIGINS", "")
        with pytest.raises(RuntimeError, match="CORS_ORIGINS"):
            create_app()

    def test_create_app_exposes_flask_env_to_config(self, monkeypatch):
        # Regresyon: Flask 3.x FLASK_ENV'i app.config'e kopyalamaz; Config
        # sinifi bunu tasimali, aksi halde HSTS ve uretim kontrolleri devre
        # disi kalir.
        from app import create_app

        monkeypatch.setattr(Config, "FLASK_ENV", "production")
        monkeypatch.setattr(Config, "SECRET_KEY", STRONG_SECRET)
        monkeypatch.setattr(Config, "CORS_ORIGINS", "https://tarim.example.com")
        monkeypatch.setattr(Config, "SESSION_COOKIE_SECURE", True)
        monkeypatch.setattr(Config, "SESSION_COOKIE_HTTPONLY", True)
        monkeypatch.setattr(Config, "SESSION_COOKIE_SAMESITE", "Lax")
        monkeypatch.setattr(Config, "RATELIMIT_STORAGE_URI", "redis://localhost:6379/1")
        app = create_app()
        assert app.config["FLASK_ENV"] == "production"
