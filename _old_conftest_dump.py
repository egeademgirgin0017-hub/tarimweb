"""Pytest yapılandırması.

Testler ayrı bir MongoDB veritabanı (tarim_web_test) kullanır ve her
test öncesi temizler. Ortam değişkenleri app import'undan önce ayarlanır.
"""

import os

# Test DB'sini app import'undan ÖNCE ayarla (app.database modül import'u okur)
os.environ["MONGO_DB_NAME"] = "tarim_web_test"
os.environ["SECRET_KEY"] = "test-secret-key-that-is-32-bytes!"
# Test makinesinde Redis kurulu olmayabiliyor; cache'i devre disi birak (hizli).
# Degersiz URL -> redis.from_url hata verir -> cache disabled, health checker hizli down.
os.environ["REDIS_URL"] = "memory://"
# Rate-limit sayaçları bellekte tutulsun (Redis'siz de testler calissin)
os.environ["RATELIMIT_STORAGE_URI"] = "memory://"
# pytest altinda oldugumuzu isaretle (email _send_email gibi yerlerde kontrol icin)
os.environ["PYTEST_RUNNING"] = "1"
# Testlerde gercek SMTP'ye baglanma (yavaslik ve ag hatasi onlemi)
os.environ["SMTP_USERNAME"] = ""
os.environ["SMTP_PASSWORD"] = ""
# Testing modunu app import'undan ONCE ayarla (limiter/email kisilmalari icin)
os.environ["TESTING"] = "true"
# Testlerde gercek SMTP sunucusuna baglanma: localhost'a yonlendir (aninda baglanti reddi,
# mock'lanan testler zaten smtplib.SMTP'yi ezer). Kimlik bilgileri bos kalsin ki
# _send_email akisi test edilebilsin.
os.environ["SMTP_SERVER"] = "localhost"
os.environ["SMTP_PORT"] = "1"
os.environ["SMTP_USERNAME"] = "test@toprak.local"
os.environ["SMTP_PASSWORD"] = "dummy"
# Weather API key - testlerde requests.get mock'landigi icin gercek API çağrısı yapılmaz
os.environ["WEATHER_API_KEY"] = "test-weather-api-key"
# Weather API URL - test konfigurasyonu için
os.environ["WEATHER_API_URL"] = "https://api.openweathermap.org/data/2.5"

import pytest  # noqa: E402

# Testlerde gercek SMTP'ye baglanma (yavaslik ve ag hatasi onlemi).
# .env degerleri load_dotenv ile module sabitlerine yazilmis olabilir;
# import sonrasi dogrudan sifirlıyoruz.
import app.email_templates as _email_templates  # noqa: E402
from app import create_app  # noqa: E402
from app.database import db_instance  # noqa: E402

_email_templates.SMTP_USERNAME = ""
_email_templates.SMTP_PASSWORD = ""

# test_esp_workflow.py canlı sunucu gerektiren uçtan uca script'tir;
# pytest tarafından test olarak toplanmamalıdır (elle çalıştırılır: python tests/test_esp_workflow.py)
collect_ignore = ["test_esp_workflow.py"]


@pytest.fixture(scope="session", autouse=True)
def _clean_shared_test_db():
    """Session basinda paylasilan test DB'sini temizle.

    Yarida kalan/cokmus calismalardan kalan veriler ayri test degerlerine
    sirzabilir; temiz bir baslangic tam-suit determinizmini saglar.
    """
    try:
        db_instance.client.drop_database(db_instance.db.name)
    except Exception:  # pragma: no cover - DB bagli degilse sorun yok
        pass
    yield


@pytest.fixture(autouse=True)
def _isolate_ai_model_artifacts(tmp_path, monkeypatch):
    """Egitim yapan testler gercek `ai/models/` dosyalarini ezmesin.

    Aksi halde her test kosusu `ai/models/*.pkl` + `registry.json` dosyalarini
    yeniden uretip calisma agacini kirletir (surum ve zaman damgasi degisir,
    commit'lere sahte binary diff girer). Testler kendi gecici dizininde
    egitir; gercek model dosyalari yalnizca `ai/training/train_models.py`
    elle calistirildiginda guncellenir.
    """
    from ai.services import model_registry as _model_registry
    from ai.training import train_models as _train_models

    model_dir = tmp_path / "ai_models"
    model_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(_train_models, "MODEL_DIR", str(model_dir))
    monkeypatch.setattr(
        _train_models, "IRRIGATION_MODEL", str(model_dir / "irrigation_model.pkl")
    )
    monkeypatch.setattr(
        _train_models, "DURATION_MODEL", str(model_dir / "duration_model.pkl")
    )
    monkeypatch.setattr(_model_registry, "MODEL_DIR", str(model_dir))
    monkeypatch.setattr(
        _model_registry, "REGISTRY_PATH", str(model_dir / "registry.json")
    )


@pytest.fixture()
def app():
    """Test uygulaması ve temiz (boş) test veritabanı."""
    test_app = create_app()
    test_app.config.update(TESTING=True)

    # Rate limit sayaçlarını sıfırla (testler arası paylasilan memory storage
    # birlikli IP limitini tuketip sonraki testleri 429'a dusurebilir)
    from app import limiter as _limiter

    _limiter.reset()

    # Test DB'sini temizle (drop_database çok daha hızlı)
    db_instance.client.drop_database(db_instance.db.name)

    yield test_app

    db_instance.client.drop_database(db_instance.db.name)


@pytest.fixture()
def client(app):
    """Flask test client'i. Kimlik doğrulama gerektiren uçlara erişim için."""
    return app.test_client()


def register_user(client, email="test@ciftci.com"):
    """Yardımcı: eksiksiz bir kullanıcı kaydı."""
    resp = client.post(
        "/api/users/register",
        json={
            "name": "Test Çiftçi",
            "email": email,
            "password": "12345678",
            "city": "Konya",
        },
    )
    return resp


def login_and_token(client, email="test@ciftci.com", password="12345678"):
    """Yardımcı: giriş yapar ve JWT token döndürür."""
    resp = client.post(
        "/api/authentication/login", json={"email": email, "password": password}
    )
    return resp.get_json()["token"]


def auth_headers(token):
    """Build Authorization header dict for the given token."""
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture()
def auth_headers_fixture(client):
    """Fixture providing authenticated headers via a fresh test user."""
    register_user(client)
    token = login_and_token(client)
    return {"Authorization": f"Bearer {token}"}


def register_device_and_token(client, token, **overrides):
    """Yardımcı: cihaz kaydeder ve device_token döndürür."""
    payload = {"device_name": "Test Sensör", "location": "Tarla 1", **overrides}
    resp = client.post(
        "/api/devices/register", json=payload, headers=auth_headers(token)
    )
    return resp.get_json()


def uuid_suffix():
    import uuid

    return uuid.uuid4().hex[:8]
