"""Domain exception boundary regressions for P0-2/P0-7."""

from unittest.mock import MagicMock
from unittest.mock import patch

import pytest
from pymongo.errors import PyMongoError
from redis.exceptions import RedisError

from tests.conftest import auth_headers
from tests.conftest import login_and_token
from tests.conftest import register_user


@pytest.fixture
def sensor_client(app):
    from app.sensors.data import sensors_data_bp

    app.register_blueprint(sensors_data_bp, url_prefix="/api/sensor-boundary")
    return app.test_client()


@pytest.fixture
def sensor_auth(sensor_client):
    register_user(sensor_client, email="sensor-boundary@test.local")
    token = login_and_token(sensor_client, email="sensor-boundary@test.local")
    return auth_headers(token)


def test_sensor_post_rejects_invalid_json(sensor_client, sensor_auth):
    response = sensor_client.post(
        "/api/sensor-boundary/readings",
        data="not-json",
        content_type="application/json",
        headers=sensor_auth,
    )

    assert response.status_code == 400
    assert "JSON" in response.get_json()["error"]


@pytest.mark.parametrize(
    ("path", "query"),
    [
        ("/api/sensor-boundary/readings/device-1", "limit=invalid"),
        ("/api/sensor-boundary/readings/device-1", "limit=0"),
        ("/api/sensor-boundary/readings/device-1", "hours=-1"),
        ("/api/sensor-boundary/stats/device-1", "hours=invalid"),
        ("/api/sensor-boundary/stats/device-1", "hours=0"),
    ],
)
def test_sensor_query_validation_returns_bad_request(
    sensor_client, sensor_auth, path, query
):
    response = sensor_client.get(f"{path}?{query}", headers=sensor_auth)

    assert response.status_code == 400


def test_sensor_mongo_failure_is_a_server_error(sensor_client, sensor_auth):
    fake_db = MagicMock()
    fake_db.sensor_readings.insert_one.side_effect = PyMongoError("mongo down")

    with patch("app.sensors.data.db", fake_db):
        response = sensor_client.post(
            "/api/sensor-boundary/readings",
            json={"device_id": "device-1", "temperature": 24.5},
            headers=sensor_auth,
        )

    assert response.status_code == 500
    assert response.get_json()["error"] == "mongo down"


def test_admin_health_payload_uses_dependency_fallbacks(app):
    from app.admin.web import _health_payload

    fake_db = MagicMock()
    fake_db.client.admin.command.side_effect = PyMongoError("mongo down")
    fake_db.devices.count_documents.side_effect = PyMongoError("mongo down")
    fake_redis = MagicMock()
    fake_redis.ping.side_effect = RedisError("redis down")

    with (
        app.app_context(),
        patch("app.database.db", fake_db),
        patch("app.services.cache.cache._redis", fake_redis),
    ):
        payload = _health_payload()

    assert payload["mongo"] == "down"
    assert payload["redis"] == "down"
    assert payload["devices"] == {"total": 0, "online_15m": 0, "offline": 0}


def test_index_stats_uses_mongo_fallback():
    from app.models.indexes import INDEX_DEFINITIONS
    from app.models.indexes import get_index_stats

    collection = MagicMock()
    collection.index_information.side_effect = PyMongoError("index unavailable")
    fake_db = MagicMock()
    fake_db.__getitem__.return_value = collection

    with patch("app.database.db", fake_db):
        stats = get_index_stats()

    assert set(stats) == set(INDEX_DEFINITIONS)
    assert all(value == {"index_count": 0, "indexes": []} for value in stats.values())


def test_malformed_index_definition_is_not_hidden():
    from app.models.indexes import init_db_indexes

    collection = MagicMock()
    collection.index_information.return_value = {}
    collection.create_index.side_effect = KeyError("keys")
    fake_db = MagicMock()
    fake_db.users = collection
    fake_db.__getitem__.return_value = collection

    with (
        patch("app.database.db", fake_db),
        patch.dict(
            "app.models.indexes.LEGACY_INDEX_DROPS",
            {},
            clear=True,
        ),
        pytest.raises(KeyError, match="keys"),
    ):
        init_db_indexes()
