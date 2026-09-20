"""Test fixtures and factories."""

import json
import os
from datetime import datetime

import pytest
import redis
from bson import ObjectId
from faker import Faker
from pymongo import MongoClient

fake = Faker()


# ===== PYTEST FIXTURES =====


@pytest.fixture(scope="session")
def mongodb():
    """Connect to test MongoDB."""
    mongo_uri = os.getenv("MONGO_URI", "mongodb://localhost:27017/")
    client = MongoClient(mongo_uri)
    db = client["tarim_test"]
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
    """Clean up test database before each test."""
    yield
    mongodb.users.delete_many({})
    mongodb.farms.delete_many({})
    mongodb.devices.delete_many({})
    mongodb.irrigation_schedules.delete_many({})
    mongodb.sensor_data.delete_many({})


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
        user = {
            "email": kwargs.get("email", fake.email()),
            "username": kwargs.get("username", fake.user_name()),
            "password_hash": kwargs.get("password_hash", "hashed_password"),
            "role": kwargs.get("role", "user"),
            "is_verified": kwargs.get("is_verified", True),
            "created_at": datetime.utcnow(),
            **{
                k: v
                for k, v in kwargs.items()
                if k not in ["email", "username", "password_hash", "role", "is_verified"]
            },
        }
        result = mongodb.users.insert_one(user)
        user["_id"] = result.inserted_id
        return user


class FarmFactory:
    """Generate test farms."""

    @staticmethod
    def create(mongodb, owner_id, **kwargs):
        """Create a test farm."""
        farm = {
            "name": kwargs.get("name", f"{fake.word()} Farm"),
            "description": kwargs.get("description", fake.sentence()),
            "owner_id": owner_id,
            "location": kwargs.get("location", {"type": "Point", "coordinates": [fake.longitude(), fake.latitude()]}),
            "area_hectares": kwargs.get("area_hectares", fake.random.uniform(10, 100)),
            "soil_type": kwargs.get("soil_type", "Killi"),
            "created_at": datetime.utcnow(),
            **{
                k: v
                for k, v in kwargs.items()
                if k not in ["name", "description", "location", "area_hectares", "soil_type"]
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
            "location": kwargs.get("location", {"type": "Point", "coordinates": [fake.longitude(), fake.latitude()]}),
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
            "location": kwargs.get("location", {"type": "Point", "coordinates": [fake.longitude(), fake.latitude()]}),
            **{k: v for k, v in kwargs.items() if k not in ["sensor_type", "value", "unit", "timestamp", "location"]},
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


def auth_headers(token="test-token-123"):
    """Generate authorization headers with JWT token."""
    return {"Authorization": f"Bearer {token}"}


def login_and_token(client, email="test@test.com", password="password123"):
    """Login and return token."""
    response = client.post("/auth/login", json={"email": email, "password": password})
    if response.status_code == 200:
        data = json.loads(response.data)
        return data.get("token") or data.get("access_token")
    return None


def register_user(client, email="newuser@test.com", password="password123", username="newuser"):
    """Register new user."""
    response = client.post("/auth/register", json={"email": email, "password": password, "username": username})
    return response


import json
