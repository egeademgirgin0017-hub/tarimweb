"""Kapsam bosluklari: cache servisi, iot cihaz uclari, veritabani koleksiyonlari."""

from datetime import datetime
from unittest.mock import MagicMock
from unittest.mock import patch

from bson import ObjectId
from flask import Flask
from redis.exceptions import RedisError

from app.services.cache import CacheService
from app.services.cache import cache_key
from tests.conftest import auth_headers
from tests.conftest import register_and_login

# ------------------------------------------------------------------- cache


def test_cache_service_disabled_paths():
    service = CacheService()
    assert service.redis_client is None
    assert service.get("k") is None
    assert service.set("k", 1) is False
    assert service.delete("k") is False
    assert service.invalidate_pattern("*") == 0
    assert service.delete_pattern("*") == 0
    assert service.clear() is False


def test_cache_service_redis_error_paths():
    service = CacheService()
    service._redis = MagicMock()
    service._enabled = True

    service._redis.get.side_effect = RedisError("boom")
    assert service.get("k") is None
    service._redis.setex.side_effect = RedisError("boom")
    assert service.set("k", 1) is False
    service._redis.delete.side_effect = RedisError("boom")
    assert service.delete("k") is False
    service._redis.scan.side_effect = RedisError("boom")
    assert service.invalidate_pattern("*") == 0

    with patch("redis.from_url", side_effect=OSError("redis yok")):
        failing = CacheService(Flask(__name__))
    assert failing._enabled is False


def test_cache_service_enabled_and_decorators():
    app = Flask(__name__)
    app.config["REDIS_URL"] = "redis://localhost:6379/9"
    service = CacheService(app)
    assert service.redis_client is not None

    assert service.set("tkey", {"a": 1}, ttl=5) is True
    assert service.get("tkey") == {"a": 1}
    assert service.delete("tkey") is True
    service.set("tarimplatform:tmp", 1, ttl=5)
    assert service.clear() is True

    calls = []

    @service.cached("test_cache")
    def compute(x, **kwargs):
        calls.append(x)
        return {"x": x}

    assert compute(1) == {"x": 1}
    assert compute(1) == {"x": 1}
    assert len(calls) == 1
    assert compute(2, fresh=True) == {"x": 2}

    @service.memoize(timeout=5)
    def other(x, **kwargs):
        return x * 2

    assert other(3) == 6
    assert other(3) == 6

    assert cache_key("farm_detail", farm_id="f1") == "farm:f1"
    assert cache_key("map_data", user_id="u1").startswith("tarimplatform:map_data:")


# -------------------------------------------------------------- iot devices


def test_iot_device_admin_endpoints(client, mongodb):
    token = register_and_login(client)
    headers = auth_headers(token)

    assert client.get("/api/iot/devices", headers=headers).status_code == 403

    mongodb.users.update_one({}, {"$set": {"role": "admin"}})
    assert client.get("/api/iot/devices", headers=headers).status_code == 200

    mongodb.devices.insert_one(
        {
            "_id": ObjectId(),
            "device_id": "ESP-1",
            "registered_at": datetime(2026, 1, 1),
        }
    )
    assert client.get("/api/iot/devices/ESP-1", headers=headers).status_code == 200
    assert client.get("/api/iot/devices/yok", headers=headers).status_code == 404

    missing = client.post("/api/iot/devices/ESP-1/command", json={}, headers=headers)
    assert missing.status_code == 400

    with patch("app.iot.routes.device.iot_manager.send_command", return_value=True):
        ok = client.post(
            "/api/iot/devices/ESP-1/command",
            json={"command": "reboot", "payload": {"delay": 1}},
            headers=headers,
        )
    assert ok.status_code == 200

    with patch("app.iot.routes.device.iot_manager.send_command", return_value=False):
        failed = client.post(
            "/api/iot/devices/ESP-1/command",
            json={"command": "reboot"},
            headers=headers,
        )
    assert failed.status_code == 500


# --------------------------------------------------------------- database


def test_database_collection_properties(app):
    from app.database import db

    for name in (
        "irrigation_records",
        "feedback",
        "automation_rules",
        "analytics",
        "energy_logs",
        "weather_history",
        "local_buffer",
        "sync_history",
        "fs",
    ):
        assert getattr(db, name) is not None

    assert isinstance(db.list_collection_names(), list)
