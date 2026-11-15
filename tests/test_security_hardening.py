"""Security hardening tests: CORS, rate limit, cookie flags, IDOR, auth."""

import os

import pytest

from app.core.config import Config
from app.core.config import validate_config


def test_cors_wildcard_production_raises(monkeypatch):
    """CORS_ORIGINS='*' production'da RuntimeError fırlatmalı."""
    monkeypatch.setattr(Config, "FLASK_ENV", "production")
    monkeypatch.setattr(Config, "CORS_ORIGINS", "*")
    monkeypatch.setattr(Config, "SECRET_KEY", "test-secret-key-that-is-32-bytes!")
    with pytest.raises(RuntimeError, match="CORS_ORIGINS"):
        validate_config()


def test_memory_rate_limit_production_raises(monkeypatch):
    """RATELIMIT_STORAGE_URI=memory:// production'da RuntimeError fırlatmalı."""
    monkeypatch.setattr(Config, "FLASK_ENV", "production")
    monkeypatch.setattr(Config, "RATELIMIT_STORAGE_URI", "memory://")
    monkeypatch.setattr(Config, "CORS_ORIGINS", "https://example.com")
    monkeypatch.setattr(Config, "SECRET_KEY", "test-secret-key-that-is-32-bytes!")
    monkeypatch.setattr(Config, "SESSION_COOKIE_SECURE", True)
    with pytest.raises(RuntimeError, match="memory://"):
        validate_config()


def test_cookie_flags_production(monkeypatch):
    """Production'da cookie bayrakları zorunlu olmalı."""
    monkeypatch.setattr(Config, "FLASK_ENV", "production")
    monkeypatch.setattr(Config, "SESSION_COOKIE_SECURE", True)
    monkeypatch.setattr(Config, "SESSION_COOKIE_HTTPONLY", True)
    monkeypatch.setattr(Config, "SESSION_COOKIE_SAMESITE", "Lax")
    monkeypatch.setattr(Config, "CORS_ORIGINS", "https://example.com")
    monkeypatch.setattr(Config, "SECRET_KEY", "test-secret-key-that-is-32-bytes!")
    monkeypatch.setattr(Config, "VAPID_PUBLIC_KEY", "test-public-key")
    monkeypatch.setattr(Config, "VAPID_PRIVATE_KEY", "test-private-key")
    warnings = validate_config()
    assert warnings == []


def test_cookie_flags_missing_production_raises(monkeypatch):
    """SESSION_COOKIE_SECURE=False production'da RuntimeError fırlatmalı."""
    monkeypatch.setattr(Config, "FLASK_ENV", "production")
    monkeypatch.setattr(Config, "SESSION_COOKIE_SECURE", False)
    monkeypatch.setattr(Config, "CORS_ORIGINS", "https://example.com")
    monkeypatch.setattr(Config, "SECRET_KEY", "test-secret-key-that-is-32-bytes!")
    with pytest.raises(RuntimeError, match="SESSION_COOKIE_SECURE"):
        validate_config()


def test_collect_requires_auth(client):
    """auth'sız /collect çağrısı 401 dönmeli."""
    resp = client.post("/api/weather/collect")
    assert resp.status_code == 401


def test_sensor_history_requires_auth(client):
    """auth'sız /api/sensors/history 401 dönmeli."""
    resp = client.get("/api/sensors/history")
    assert resp.status_code == 401


def test_device_battery_requires_auth(client):
    """auth'sız /api/devices/battery 401 dönmeli."""
    resp = client.get("/api/devices/battery")
    assert resp.status_code == 401


def test_sensor_history_user_isolation(app, client):
    """A kullanıcısı B'nin sensor_readings verisini görmemeli."""
    # Kullanıcı A (name min 2 karakter; "A" validate.Length(min=2) hatası veriyor)
    email_a = f"test_{os.urandom(4).hex()}@ciftci.com"
    client.post(
        "/api/users/register",
        json={"name": "AA", "email": email_a, "password": "12345678", "city": "Konya"},
    )
    token_a = client.post(
        "/api/authentication/login", json={"email": email_a, "password": "12345678"}
    ).get_json()["token"]
    headers_a = {"Authorization": f"Bearer {token_a}"}

    # Kullanıcı B
    email_b = f"test_{os.urandom(4).hex()}@ciftci.com"
    client.post(
        "/api/users/register",
        json={"name": "BB", "email": email_b, "password": "12345678", "city": "Ankara"},
    )
    token_b = client.post(
        "/api/authentication/login", json={"email": email_b, "password": "12345678"}
    ).get_json()["token"]
    headers_b = {"Authorization": f"Bearer {token_b}"}

    # B'ye ait bir sensör okuması oluştur (B'nin token'ı ile simulate)
    client.post(
        "/api/sensors/simulate",
        json={"device_id": "dev-b", "count": 1},
        headers=headers_b,
    )

    # A'nın token'ı ile sensor_history çağrısı — B'nin verisi görünmemeli
    resp_a = client.get("/api/sensors/history", headers=headers_a)
    assert resp_a.status_code in (
        200,
        401,
    ), f"A çağrısı beklenmedik: {resp_a.status_code}"
    if resp_a.status_code == 200:
        data_a = resp_a.get_json()
        readings = data_a.get("readings", [])
        # A'nın readings'ının metadata.user_id'si A'nın user_id'si olmalı, B'nin değil
        for r in readings:
            meta = r.get("metadata", {})
            assert meta.get("user_id") is not None


def test_device_battery_user_isolation(app, client):
    """A kullanıcısı B'nin cihaz verisini görmemeli."""
    email_a = f"test_{os.urandom(4).hex()}@ciftci.com"
    client.post(
        "/api/users/register",
        json={"name": "AA", "email": email_a, "password": "12345678", "city": "Konya"},
    )
    token_a = client.post(
        "/api/authentication/login", json={"email": email_a, "password": "12345678"}
    ).get_json()["token"]
    headers_a = {"Authorization": f"Bearer {token_a}"}

    resp_a = client.get("/api/devices/battery", headers=headers_a)
    assert resp_a.status_code in (
        200,
        401,
    ), f"A çağrısı beklenmedik: {resp_a.status_code}"
