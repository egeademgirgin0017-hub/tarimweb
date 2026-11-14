"""Section 10.3 — cache clear must stay inside its namespace.

Production ``clear_cache`` must never issue FLUSHDB/FLUSHALL: doing so wipes
unrelated keys in the shared Redis database (rate-limit counters, Socket.IO
session keys, other apps). These tests exercise the namespace-scoped clear
against an isolated test Redis database plus the admin HTTP contract.
"""

import uuid
from urllib.parse import urlparse

import pytest
import redis as redis_lib

from app.database import db
from app.services.cache import CacheConfigurationError
from app.services.cache import cache
from tests.conftest import auth_headers
from tests.conftest import login_and_token
from tests.conftest import register_and_login
from tests.conftest import register_and_login_email

CLEAR_ENDPOINT = "/api/monitoring/cache/clear"


def _ns() -> str:
    """Return the active test cache namespace."""
    return cache.namespace


def _key(name: str) -> str:
    return f"{_ns()}:{name}-{uuid.uuid4().hex}"


def _admin_headers(client) -> dict:
    """Register a user, promote to admin, and return its bearer headers."""
    token, email = register_and_login_email(client)
    db.users.update_one({"email": email}, {"$set": {"is_admin": True, "role": "admin"}})
    return auth_headers(login_and_token(client, email=email))


def _other_db_client():
    """Raw client for Redis DB1 (used for rate-limit sentinel checks)."""
    url = urlparse(cache.redis_client.connection_pool.connection_kwargs.get("url", ""))
    if not url.hostname:
        host = cache.redis_client.connection_pool.connection_kwargs.get(
            "host", "localhost"
        )
        port = cache.redis_client.connection_pool.connection_kwargs.get("port", 6379)
    else:
        host, port = url.hostname, url.port or 6379
    return redis_lib.Redis(host=host, port=port, db=1, decode_responses=True)


def test_namespace_keys_are_created_under_configured_namespace():
    key = _key("alpha")
    cache.redis_client.set(key, "1", ex=60)
    try:
        assert cache.redis_client.exists(key) == 1
        assert key.startswith(_ns() + ":")
    finally:
        cache.redis_client.delete(key)


def test_sentinel_outside_namespace_is_ignored_by_clear():
    sentinel = f"other-app:{uuid.uuid4().hex}:sentinel"
    cache.redis_client.set(sentinel, "keep", ex=60)
    try:
        cache.clear()
        assert cache.redis_client.exists(sentinel) == 1
    finally:
        cache.redis_client.delete(sentinel)


def test_rate_limit_sentinel_in_db1_survives_clear():
    raw = _other_db_client()
    sentinel = f"rate-limit:{uuid.uuid4().hex}"
    raw.set(sentinel, "5", ex=60)
    try:
        cache.clear()
        assert raw.exists(sentinel) == 1
    finally:
        raw.delete(sentinel)
        raw.close()


def test_clear_call_succeeds_with_namespace_keys():
    key = _key("one")
    cache.redis_client.set(key, "1", ex=60)
    try:
        assert cache.clear() is True
    finally:
        cache.redis_client.delete(key)


def test_clear_deletes_only_namespace_cache_keys():
    ours = _key("ours")
    foreign = f"session:{uuid.uuid4().hex}"
    cache.redis_client.set(ours, "1", ex=60)
    cache.redis_client.set(foreign, "keep", ex=60)
    try:
        cache.clear()
        assert cache.redis_client.exists(ours) == 0
        assert cache.redis_client.exists(foreign) == 1
    finally:
        cache.redis_client.delete(ours, foreign)


def test_clear_keeps_unrelated_sentinel_alive():
    sentinel = f"tarim-other-ns:{uuid.uuid4().hex}"
    cache.redis_client.set(sentinel, "keep", ex=60)
    try:
        cache.clear()
        assert cache.redis_client.get(sentinel) == "keep"
    finally:
        cache.redis_client.delete(sentinel)


def test_clear_keeps_rate_limit_counter_key_alive():
    sentinel = f"LIMITER:{uuid.uuid4().hex}"
    cache.redis_client.set(sentinel, "1", ex=60)
    try:
        cache.clear()
        assert cache.redis_client.exists(sentinel) == 1
    finally:
        cache.redis_client.delete(sentinel)


def test_empty_namespace_rejects_clear_and_deletes_nothing(monkeypatch):
    sentinel = _key("sentinel")
    cache.redis_client.set(sentinel, "keep", ex=60)
    monkeypatch.setattr(cache, "_namespace", "")
    try:
        with pytest.raises(CacheConfigurationError):
            cache.clear()
        assert cache.redis_client.exists(sentinel) == 1
    finally:
        cache.redis_client.delete(sentinel)


def test_clear_requires_authentication(client):
    response = client.post(CLEAR_ENDPOINT)
    assert response.status_code == 401


def test_clear_denied_for_normal_user(client):
    token = register_and_login(client)
    response = client.post(CLEAR_ENDPOINT, headers=auth_headers(token))
    assert response.status_code == 403


def test_admin_clear_uses_namespace_scoped_deletion(client, monkeypatch):
    headers = _admin_headers(client)
    calls = []
    real_delete = cache._delete_keys

    def spy(keys):
        calls.extend(keys)
        return real_delete(keys)

    key = _key("route")
    cache.redis_client.set(key, "1", ex=60)
    monkeypatch.setattr(cache, "_delete_keys", spy)
    try:
        response = client.post(CLEAR_ENDPOINT, headers=headers)
        assert response.status_code == 200
        body = response.get_json()
        assert body["status"] == "ok"
        assert body["namespace"] == _ns()
        assert key in calls
    finally:
        cache.redis_client.delete(key)


def test_production_code_has_no_active_flushdb_or_flushall():
    import re
    from pathlib import Path

    project_root = Path(__file__).resolve().parents[1]
    pattern = re.compile(r"\.(flushdb|flushall)\s*\(")
    offenders = []
    for path in (project_root / "app").rglob("*.py"):
        text = path.read_text(encoding="utf-8", errors="ignore")
        if pattern.search(text):
            offenders.append(str(path.relative_to(project_root)))
    assert not offenders, f"production code calls flushdb/flushall: {offenders}"
