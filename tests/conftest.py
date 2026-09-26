"""Pytest yapılandırması, fixture'lar ve test fabrikaları.

Testler AYRI bir MongoDB veritabanı (tarim_web_test) kullanır ve her test
öncesi temizler. Ortam değişkenleri app import'undan ÖNCE ayarlanır; aksi
halde .env'deki canlı veritabanı (tarim_web) kullanılır.
"""

import os
from datetime import datetime

# ── Ortam izolasyonu (app import'undan ÖNCE olmalı) ──
# .env dosyasında MONGO_DB_NAME=tarim_web tanımlıdır; testler canlı
# veritabanına ASLA dokunmamalıdır (bazı testler drop_database çağırır).
os.environ["MONGO_DB_NAME"] = "tarim_web_test"
os.environ["SECRET_KEY"] = "test-secret-key-that-is-32-bytes!"
# pytest altında olduğumuzu işaretle (e-posta vb. yerlerde kontrol için)
os.environ["PYTEST_RUNNING"] = "1"
os.environ["TESTING"] = "true"
# Testlerde gerçek SMTP sunucusuna bağlanma: localhost:1'e yönlendir
# (anında bağlantı reddi; mock'layan testler zaten smtplib.SMTP'yi ezer).
os.environ["SMTP_SERVER"] = "localhost"
os.environ["SMTP_PORT"] = "1"
os.environ["SMTP_USERNAME"] = "test@toprak.local"
os.environ["SMTP_PASSWORD"] = "dummy"
# Weather API - testlerde requests.get mock'landığı için gerçek çağrı yapılmaz
os.environ["WEATHER_API_KEY"] = "test-weather-api-key"
os.environ["WEATHER_API_URL"] = "https://api.openweathermap.org/data/2.5"

import pytest  # noqa: E402
import redis  # noqa: E402
from bson import ObjectId  # noqa: E402
from faker import Faker  # noqa: E402
from pymongo import MongoClient  # noqa: E402

# Testlerde gerçek SMTP'ye bağlanma; .env değerleri load_dotenv ile modül
# sabitlerine yazılmış olabilir, import sonrası doğrudan sıfırlıyoruz.
import app.email_templates as _email_templates  # noqa: E402

_email_templates.SMTP_USERNAME = ""
_email_templates.SMTP_PASSWORD = ""

# test_esp_workflow.py canlı sunucu gerektiren uçtan uca script'tir;
# pytest tarafından test olarak toplanmamalıdır (elle: python tests/test_esp_workflow.py)
collect_ignore = ["test_esp_workflow.py"]

# Uygulamanın (ve mongodb fixture'ının) kullandığı ortak test veritabanı
TEST_DB_NAME = os.environ["MONGO_DB_NAME"]

fake = Faker()


# ===== İZOLASYON Fixture'LARI =====


@pytest.fixture(scope="session", autouse=True)
def _clean_shared_test_db():
    """Session başında paylaşılan test DB'sini temizle.

    Yarida kalmış/çökmüş çalışmalardan kalan veriler ayrı test değerlerine
    sızabilir; temiz bir başlangıç tam-suit determinizmini sağlar.

    Not: app.database.db_instance.init_app() henüz çağrılmamış olabilir
    (db_instance.db None döner); bu yüzden bağımsız bir MongoClient ile
    drop yapıyoruz. Daha önce buradaki AttributeError sessizce yutuluyor
    ve eski test verileri birikmişti.
    """
    try:
        mongo_uri = os.getenv("MONGO_URI", "mongodb://localhost:27017/")
        client = MongoClient(mongo_uri, serverSelectionTimeoutMS=2000)
        client.admin.command("ping")
        client.drop_database(TEST_DB_NAME)
        client.close()
    except Exception:  # pragma: no cover - DB bağlı değilse sorun yok
        pass
    yield


@pytest.fixture(autouse=True)
def _isolate_ai_model_artifacts(tmp_path, monkeypatch):
    """Eğitim yapan testler gerçek `ai/models/` dosyalarını ezmesin.

    Aksi halde her test koşusu `ai/models/*.pkl` + `registry.json` dosyalarını
    yeniden üretip çalışma ağacını kirletir. Testler kendi geçici dizininde
    eğitir; gerçek model dosyaları yalnızca `ai/training/train_models.py`
    elle çalıştırıldığında güncellenir.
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


# ===== PYTEST FIXTURES =====


@pytest.fixture(scope="session")
def mongodb():
    """Connect to test MongoDB."""
    mongo_uri = os.getenv("MONGO_URI", "mongodb://localhost:27017/")
    client = MongoClient(mongo_uri)
    # Uygulamanın kullandığı test DB'siyle AYNI olmalı (tarim_web_test);
    # aksi halde factory ile eklenen kayıtlar API tarafından görülmez.
    db = client[TEST_DB_NAME]
    yield db
    client.close()


@pytest.fixture(scope="session")
def redis_client():
    """Connect to test Redis."""
    redis_url = os.getenv("REDIS_URL", "redis://localhost:6379/0")
    client = redis.from_url(redis_url)
    yield client
    client.close()


@pytest.fixture
def app():
    """Create Flask app for testing."""
    os.environ["TESTING"] = "true"
    from app import create_app

    app = create_app()
    app.config["TESTING"] = True
    yield app


@pytest.fixture
def client(app):
    """Flask test client."""
    return app.test_client()


@pytest.fixture
def runner(app):
    """Flask CLI test runner."""
    return app.test_cli_runner()


@pytest.fixture(autouse=True)
def cleanup_db(mongodb):
    """Clean up the test database after each test.

    Tüm koleksiyonları (notifications, sessions, token_blacklist,
    irrigation_rules, irrigation vb.) temizler; yeni eklenen koleksiyonlar
    için de geçerlidir.
    """
    yield
    for collection in mongodb.list_collection_names():
        if collection.startswith("system"):
            continue
        try:
            mongodb[collection].delete_many({})
        except Exception:
            pass


@pytest.fixture(autouse=True)
def cleanup_redis(redis_client):
    """Clean up Redis before each test."""
    yield
    redis_client.flushdb()


# ===== FACTORIES =====


class UserFactory:
    """Generate test users."""

    @staticmethod
    def create(mongodb, **kwargs):
        """Create a test user."""
        # None değerleri filtrele: email=None gibi geçen çağrılar unique
        # idx_users_email_unique index'inde E11000 çakışması yaratıyordu.
        extra = {
            k: v
            for k, v in kwargs.items()
            if k not in ["email", "username", "password_hash", "role", "is_verified"]
            and v is not None
        }
        user = {
            "email": kwargs.get("email") or fake.email(),
            "username": kwargs.get("username") or fake.user_name(),
            "password_hash": kwargs.get("password_hash", "hashed_password"),
            "role": kwargs.get("role", "user"),
            "is_verified": kwargs.get("is_verified", True),
            "created_at": datetime.utcnow(),
            **extra,
        }
        result = mongodb.users.insert_one(user)
        user["_id"] = result.inserted_id
        return user


class FarmFactory:
    """Generate test farms."""

    @staticmethod
    def create(mongodb, user_id=None, owner_id=None, **kwargs):
        """Create a test farm with the *production* field names.

        Onceki surum ``owner_id`` yaziyordu; uretimde tarla ``user_id`` ile
        saklaniyor (``app/farms/routes.py:126`` ve 14 ayri ``farms.find_one``
        sorgusu ``user_id`` ile filtreliyor). Bu fark yuzden bu fabrikayla
        kurulan tarla uretim sorgusuna 404 donuyordu; testler de gevsek
        assert'lerle (``in [200, 404]``) yesil gorunuyordu. Artik ``user_id``
        yaziliyor; ``owner_id`` verilirse geriye donuk uyum icin kabul edilir.
        """
        uid = user_id if user_id is not None else owner_id
        if uid is None:
            raise ValueError("FarmFactory.create icin user_id zorunludur")
        farm = {
            "name": kwargs.get("name", f"{fake.word()} Farm"),
            "description": kwargs.get("description", fake.sentence()),
            "user_id": uid,
            "location": kwargs.get(
                "location",
                {
                    "type": "Point",
                    "coordinates": [float(fake.longitude()), float(fake.latitude())],
                },
            ),
            "area_hectares": kwargs.get("area_hectares", fake.random.uniform(10, 100)),
            "soil_type": kwargs.get("soil_type", "Killi"),
            "created_at": datetime.utcnow(),
            **{
                k: v
                for k, v in kwargs.items()
                if k
                not in ["name", "description", "location", "area_hectares", "soil_type"]
            },
        }
        result = mongodb.farms.insert_one(farm)
        farm["_id"] = result.inserted_id
        return farm


class DeviceFactory:
    """Generate test devices."""

    @staticmethod
    def create(mongodb, farm_id, **kwargs):
        """Create a test device."""
        device = {
            "name": kwargs.get("name", f"Device {fake.word()}"),
            "device_type": kwargs.get("device_type", "sensor"),
            "device_id": kwargs.get("device_id", f"device_{ObjectId()}"),
            "device_token": kwargs.get("device_token", fake.sha256()[:32]),
            "farm_id": farm_id,
            "location": kwargs.get(
                "location",
                {
                    "type": "Point",
                    "coordinates": [float(fake.longitude()), float(fake.latitude())],
                },
            ),
            "status": kwargs.get("status", "active"),
            "battery_level": kwargs.get("battery_level", 85),
            "last_reading": datetime.utcnow(),
            "created_at": datetime.utcnow(),
            **{
                k: v
                for k, v in kwargs.items()
                if k
                not in [
                    "name",
                    "device_type",
                    "device_id",
                    "device_token",
                    "farm_id",
                    "location",
                    "status",
                    "battery_level",
                ]
            },
        }
        result = mongodb.devices.insert_one(device)
        device["_id"] = result.inserted_id
        return device


class SensorDataFactory:
    """Generate test sensor readings."""

    @staticmethod
    def create(mongodb, device_id, farm_id, **kwargs):
        """Create test sensor data."""
        data = {
            "device_id": device_id,
            "farm_id": farm_id,
            "sensor_type": kwargs.get("sensor_type", "temperature"),
            "value": kwargs.get("value", fake.random.uniform(15, 35)),
            "unit": kwargs.get("unit", "°C"),
            "timestamp": kwargs.get("timestamp", datetime.utcnow()),
            "location": kwargs.get(
                "location",
                {
                    "type": "Point",
                    "coordinates": [float(fake.longitude()), float(fake.latitude())],
                },
            ),
            **{
                k: v
                for k, v in kwargs.items()
                if k not in ["sensor_type", "value", "unit", "timestamp", "location"]
            },
        }
        result = mongodb.sensor_data.insert_one(data)
        data["_id"] = result.inserted_id
        return data


# ===== HELPERS =====


def create_test_user(mongodb, email="test@test.com", password="password123"):
    """Quick test user creation."""
    return UserFactory.create(mongodb, email=email, is_verified=True)


def create_test_farm(mongodb, owner_id):
    """Quick test farm creation."""
    return FarmFactory.create(mongodb, owner_id=owner_id)


def create_test_device(mongodb, farm_id, device_type="sensor"):
    """Quick test device creation."""
    return DeviceFactory.create(mongodb, farm_id=farm_id, device_type=device_type)


# ===== AUTH HELPERS =====


def auth_headers(token):
    """Build Authorization header dict for the given token."""
    return {"Authorization": f"Bearer {token}"}


def register_user(client, email="test@ciftci.com"):
    """Yardımcı: eksiksiz bir kullanıcı kaydı (/api/users/register)."""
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
    """Yardımcı: giriş yapar ve JWT token döndürür (/api/authentication/login)."""
    resp = client.post(
        "/api/authentication/login", json={"email": email, "password": password}
    )
    return resp.get_json()["token"]


def register_device_and_token(client, token, **overrides):
    """Yardımcı: cihaz kaydeder ve kayıt yanıtını (device_token dahil) döndürür."""
    payload = {"device_name": "Test Sensör", "location": "Tarla 1", **overrides}
    resp = client.post(
        "/api/devices/register", json=payload, headers=auth_headers(token)
    )
    return resp.get_json()


def uuid_suffix():
    """Benzersiz kısa sonek (e-posta/isim çakışmalarını önler)."""
    import uuid

    return uuid.uuid4().hex[:8]


@pytest.fixture()
def auth_headers_fixture(client):
    """Fixture: taze test kullanıcısı oluşturup kimlik doğrulamalı header döndürür."""
    register_user(client)
    token = login_and_token(client)
    return {"Authorization": f"Bearer {token}"}
