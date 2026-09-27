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
    fake_db.devices.count_documents.side_effect = PyMongoError("mongo down")
    # `db` bir Collections whitelist proxy'sidir; gerçek client ayrı durur
    # (app.database.db_instance.client) — ping hata yolu oradan sınanır.
    fake_client = MagicMock()
    fake_client.admin.command.side_effect = PyMongoError("mongo down")
    fake_redis = MagicMock()
    fake_redis.ping.side_effect = RedisError("redis down")

    with (
        app.app_context(),
        patch("app.database.db", fake_db),
        patch("app.admin.web.db_instance.client", fake_client),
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


@pytest.fixture
def service_boundary_client(app):
    from app.automation.rules import automation_rules_bp
    from app.compare.analytics import compare_service_bp

    app.register_blueprint(
        compare_service_bp,
        url_prefix="/api/compare-boundary",
    )
    app.register_blueprint(
        automation_rules_bp,
        url_prefix="/api/automation-rules-boundary",
    )
    return app.test_client()


@pytest.mark.parametrize(
    ("path", "body"),
    [
        ("/api/compare-boundary/farms", {}),
        (
            "/api/compare-boundary/farms",
            {"farm_ids": ["bad-id", "507f1f77bcf86cd799439011"]},
        ),
        ("/api/compare-boundary/crops", {}),
        (
            "/api/compare-boundary/crops",
            {"crop_ids": ["bad-id", "507f1f77bcf86cd799439011"]},
        ),
    ],
)
def test_compare_rejects_invalid_payload_and_ids(service_boundary_client, path, body):
    register_user(service_boundary_client, email="compare-boundary@test.local")
    token = login_and_token(
        service_boundary_client, email="compare-boundary@test.local"
    )

    response = service_boundary_client.post(
        path, json=body, headers=auth_headers(token)
    )

    assert response.status_code == 400


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("post", "/api/automation-rules-boundary", {}),
        (
            "post",
            "/api/automation-rules-boundary",
            {"name": "rule", "condition": "bad", "action": {}},
        ),
        (
            "put",
            "/api/automation-rules-boundary/not-an-id",
            {"name": "updated"},
        ),
        ("delete", "/api/automation-rules-boundary/not-an-id", None),
        ("post", "/api/automation-rules-boundary/not-an-id/toggle", None),
    ],
)
def test_automation_rules_reject_invalid_payload_and_ids(
    service_boundary_client, method, path, body
):
    register_user(service_boundary_client, email="automation-boundary@test.local")
    token = login_and_token(
        service_boundary_client, email="automation-boundary@test.local"
    )

    response = getattr(service_boundary_client, method)(
        path,
        json=body,
        headers=auth_headers(token),
    )

    assert response.status_code == 400


def test_monitoring_cache_uses_redis_and_reports_errors(app):
    from app.monitoring.routes import cache_stats
    from app.monitoring.routes import clear_cache
    from app.services.cache import cache

    fake_redis = MagicMock()
    fake_redis.info.return_value = {
        "used_memory_human": "1M",
        "connected_clients": 1,
        "total_commands_processed": 2,
        "keyspace_hits": 3,
        "keyspace_misses": 1,
    }

    with app.test_request_context(), patch.object(cache, "_redis", fake_redis):
        response = cache_stats.__wrapped__()
        assert response.status_code == 200
        assert response.get_json()["status"] == "connected"
        response = clear_cache.__wrapped__()
        assert response.status_code == 200
        fake_redis.flushdb.assert_called_once()

    fake_redis.info.side_effect = RedisError("redis down")
    with app.test_request_context(), patch.object(cache, "_redis", fake_redis):
        error_response, status = cache_stats.__wrapped__()
        assert status == 500
        assert error_response.get_json()["status"] == "error"

    with app.test_request_context(), patch.object(cache, "_redis", None):
        disconnected_response, status = cache_stats.__wrapped__()
        assert status == 503
        assert disconnected_response.get_json()["status"] == "disconnected"
        disconnected_response, status = clear_cache.__wrapped__()
        assert status == 503
        assert disconnected_response.get_json()["error"] == "Redis not connected"


def test_feedback_requires_nonempty_message(client):
    register_user(client, email="feedback-validation@test.local")
    token = login_and_token(client, email="feedback-validation@test.local")

    response = client.post(
        "/api/utilities/feedback",
        data="not-json",
        content_type="application/json",
        headers=auth_headers(token),
    )

    assert response.status_code == 400
    assert "message" in response.get_json()["error"]


def test_invalid_user_id_returns_bad_request(client):
    register_user(client, email="invalid-user-id@test.local")
    token = login_and_token(client, email="invalid-user-id@test.local")

    response = client.get("/api/users/not-an-object-id", headers=auth_headers(token))

    assert response.status_code == 400
    assert "kimliği" in response.get_json()["error"]


def test_qr_data_overflow_returns_empty_fallback():
    from qrcode.exceptions import DataOverflowError

    from app.authentication.service import AuthenticationService

    with patch("qrcode.make", side_effect=DataOverflowError("too much data")):
        assert AuthenticationService._qr_data_uri("x" * 10_000) == ""


def test_smtp_failure_is_reported_as_false(monkeypatch):
    from app import email_templates

    monkeypatch.setattr(email_templates, "SMTP_USERNAME", "user")
    monkeypatch.setattr(email_templates, "SMTP_PASSWORD", "pass")
    monkeypatch.setattr(
        email_templates.smtplib,
        "SMTP",
        lambda *args, **kwargs: (_ for _ in ()).throw(
            email_templates.smtplib.SMTPException("smtp down")
        ),
    )

    assert email_templates._send_email("a@b.com", "subject", "<p>body</p>") is False


def test_unexpected_smtp_programming_error_is_not_hidden(monkeypatch):
    from app import email_templates

    monkeypatch.setattr(email_templates, "SMTP_USERNAME", "user")
    monkeypatch.setattr(email_templates, "SMTP_PASSWORD", "pass")
    monkeypatch.setattr(
        email_templates.smtplib,
        "SMTP",
        lambda *args, **kwargs: (_ for _ in ()).throw(RuntimeError("bug")),
    )

    with pytest.raises(RuntimeError, match="bug"):
        email_templates._send_email("a@b.com", "subject", "<p>body</p>")


def test_optional_email_dependency_failure_does_not_break_registration(client):
    with (
        patch(
            "app.authentication.routes._issue_email_verification",
            side_effect=ImportError("verification unavailable"),
        ),
        patch(
            "app.email_templates.send_welcome_email",
            side_effect=ImportError("welcome unavailable"),
        ),
    ):
        response = register_user(client, email="email-fallback@test.local")

    assert response.status_code == 201


def test_forgot_password_dependency_failure_keeps_reset_flow(client):
    register_user(client, email="reset-email-fallback@test.local")

    with patch(
        "app.email_templates.send_password_reset",
        side_effect=ImportError("reset mail unavailable"),
    ):
        response = client.post(
            "/api/authentication/forgot",
            json={"email": "reset-email-fallback@test.local"},
        )

    assert response.status_code == 200
    assert len(response.get_json()["reset_code"]) == 6


def test_optional_blueprint_registration_errors_are_non_critical(monkeypatch):
    from flask import Flask

    from app import routes

    app = Flask("optional-blueprint-test")
    real_register = app.register_blueprint
    failed = set()

    def register_blueprint(blueprint, **kwargs):
        if blueprint.name in {"email", "ai_dashboard"}:
            failed.add(blueprint.name)
            raise ValueError("optional blueprint invalid")
        return real_register(blueprint, **kwargs)

    monkeypatch.setattr(app, "register_blueprint", register_blueprint)
    routes.register_blueprints(app)

    assert failed == {"email", "ai_dashboard"}


def test_scheduler_start_failure_is_not_hidden(app, monkeypatch, caplog):
    """Canli scheduler'da ``start()`` hatasi hem yutulmaz hem yarim kayit birakmaz.

    Onceki regresyon testi silinen ``app/core/scheduler_config.py`` icindi ve o
    modulun fail-fast (``except: raise``) davranisini kilitliyordu. Yedekleme
    ise zaten ``app/services/scheduler.py`` ile canliydi, dolayisiyla endise
    canli yola tasindi: isler kaydedilip ``start()`` patlarsa uygulama
    ayakta kalmali, hataci "Scheduler baslatilamadi" uyarisiyla bildirmeli ve
    ``app.extensions["scheduler"]`` YAZILMAMALI -- yoksa ucuz kazanan her
    istek, hicbir zaman calismayan bir zamanlayiciya guvenir.
    """
    from app.services.scheduler import start_scheduler

    class _Boom:
        def __init__(self, *args, **kwargs):
            self.jobs = []

        def add_job(self, *args, **kwargs):
            self.jobs.append(kwargs.get("id"))

        def start(self):
            raise RuntimeError("scheduler bug")

    monkeypatch.setattr("apscheduler.schedulers.background.BackgroundScheduler", _Boom)
    app.extensions.pop("scheduler", None)

    start_scheduler(app)

    assert "scheduler" not in app.extensions
    assert any(
        "Scheduler baslatilamadi" in rec.getMessage() for rec in caplog.records
    ), "start() hatasi sessizce yutulmamali"


def test_ota_invalid_version_is_ignored():
    from app.iot.ota import OTAManager

    fake_db = MagicMock()
    fake_db.devices.find_one.return_value = {
        "firmware_version": "not-a-version",
        "device_type": "esp32-s3",
    }
    cursor = MagicMock()
    cursor.sort.return_value.limit.return_value = [
        {"version": "also-bad", "device_types": ["esp32-s3"]}
    ]
    fake_db.firmware.find.return_value = cursor

    with patch("app.iot.ota.db", fake_db):
        result = OTAManager.check_update("device-1")

    assert result == {"available": False, "current_version": "not-a-version"}


def test_push_runtime_error_is_not_hidden(app):
    from app.push import utils

    with (
        app.app_context(),
        patch.object(utils, "webpush", side_effect=RuntimeError("push bug")),
    ):
        with pytest.raises(RuntimeError, match="push bug"):
            utils._send_one({"endpoint": "https://push.example/1"}, "{}")


def test_push_os_error_is_non_critical(app):
    from app.push import utils

    with (
        app.app_context(),
        patch.object(utils, "webpush", side_effect=OSError("network down")),
    ):
        assert utils._send_one({"endpoint": "https://push.example/1"}, "{}") is False


def test_push_missing_dependency_is_non_critical(app):
    from app.push import utils

    with app.app_context(), patch.object(utils, "webpush", None):
        assert utils._send_one({"endpoint": "https://push.example/1"}, "{}") is False


def test_event_bus_infrastructure_error_is_non_critical(monkeypatch, caplog):
    from app.services.automation import EventBus

    def broken(_data):
        raise PyMongoError("mongo down")

    monkeypatch.setattr(EventBus, "_handlers", {"test_event": [broken]})
    EventBus.emit("test_event", {})
    assert "Event handler error" in caplog.text


def test_event_bus_programming_error_is_not_hidden(monkeypatch):
    from app.services.automation import EventBus

    def broken(_data):
        raise RuntimeError("handler bug")

    monkeypatch.setattr(EventBus, "_handlers", {"test_event": [broken]})
    with pytest.raises(RuntimeError, match="handler bug"):
        EventBus.emit("test_event", {})


def test_api_analytics_and_audit_mongo_errors_are_non_critical(app, caplog):
    """PyMongo hatası **yutulmalı** ve **loglanmalı** (sessizce kaybolmamalı).

    Önce yalnız "çağrılıyor" diye test ediliyordu — hatanın gerçekten
    yutulduğu da, loglandığı da ölçülmüyordu. `AuditLogger.log`
    `logger.warning("Audit log error: %s", exc)` basıyor (audit.py:54).
    """
    import logging

    from app.services.api_analytics import APIAnalytics
    from app.services.audit import AuditLogger

    fake_db = MagicMock()
    fake_db.api_logs.insert_one.side_effect = PyMongoError("api log down")
    fake_db.audit_logs.insert_one.side_effect = PyMongoError("audit log down")

    with (
        app.test_request_context(),
        patch("app.services.api_analytics.db", fake_db),
        patch("app.services.audit.db", fake_db),
    ):
        with caplog.at_level(logging.WARNING):
            # İstisna atmamalı (kritik olmayan yol)
            APIAnalytics.record_request("/x", "GET", 200, 1.0)
            AuditLogger.log("test_action")

    logged = " ".join(r.getMessage() for r in caplog.records)
    assert (
        "Audit log error" in logged
    ), f"denetim hatası loglanmadı (sessizce kayboldu): {logged!r}"


def test_websocket_ownership_mongo_error_denies_access():
    from app.services.websocket import _owns_device
    from app.services.websocket import _owns_farm

    fake_db = MagicMock()
    fake_db.farms.find_one.side_effect = PyMongoError("farms down")
    fake_db.devices.find_one.side_effect = PyMongoError("devices down")

    assert not _owns_farm(fake_db, "farm-1", "user-1")
    assert not _owns_device(fake_db, "device-1", "user-1")
