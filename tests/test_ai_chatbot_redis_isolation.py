"""AI Chatbot Redis izolasyon testleri (sentinelsiz FLUSHDB yok).

E2E fixture'i paylasilan Redis DB'sini (DB15) kullanir. Eskiden teardown'da
``FLUSHDB`` cagriliyor, bu da ayni DB'deki ilgisiz kullanici verisini de
siliyordu. Bu testler, E2E teardown'inin kullandigi
``_cleanup_redis_namespace`` yardimcisinin:

- yalnizca kendi namespace onekli anahtarlari sildigini,
- ayni DB'deki sentinel (kullanici) anahtarini korudugunu,
- baska bir test namespace'ine ait anahtarlara dokunmadigini

dogrular. Sentinel anahtari testin sonunda yalnizca kendisi silinir;
``FLUSHDB``/``FLUSHALL`` hicbir adimda kullanilmaz.
"""

from __future__ import annotations

import uuid

import pytest

from test_ai_chatbot_e2e import _cleanup_redis_namespace

REDIS_URL = "redis://localhost:6379/15"


def _redis_or_skip():
    import redis as _redis

    client = _redis.from_url(REDIS_URL)
    try:
        client.ping()
    except Exception as exc:  # Redis yoksa testi gercek kosu sayma
        client.close()
        pytest.skip(f"Redis erisilemiyor: {type(exc).__name__}")
    return client


def _keys(client, namespace: str) -> list[str]:
    cursor = 0
    found: list[str] = []
    while True:
        cursor, keys = client.scan(
            cursor=cursor, match=f"{namespace}:*", count=200
        )
        found.extend(k.decode() if isinstance(k, bytes) else k for k in keys)
        if cursor == 0:
            return found


def test_e2e_namespace_cleanup_preserves_sentinel_and_other_namespaces():
    """E2E teardown temizligi sentinel'i ve baska namespace'i silmemeli."""
    client = _redis_or_skip()
    run_a = uuid.uuid4().hex[:12]
    run_b = uuid.uuid4().hex[:12]
    ns_a = f"tarimplatform:e2e:{run_a}"
    ns_b = f"tarimplatform:e2e:{run_b}"
    sentinel = f"tarim_web:user-data:{uuid.uuid4().hex}"

    created: list[str] = []
    try:
        # Kullanici verisi taklidi: test namespace'i DISINDA bir anahtar.
        client.set(sentinel, "korunmali")
        created.append(sentinel)

        # Bu kosuya ait anahtarlar (temizlenmeli).
        for suffix in ("cache:1", "cache:2", "limiter:1"):
            key = f"{ns_a}:{suffix}"
            client.set(key, "x")
            created.append(key)
        # BASKA bir test kosusuna ait anahtar (korunmali).
        other_key = f"{ns_b}:cache:1"
        client.set(other_key, "y")
        created.append(other_key)

        assert client.get(sentinel) == b"korunmali"

        deleted = _cleanup_redis_namespace(REDIS_URL, ns_a)

        # Yalnizca ns_a anahtarlari silindi.
        assert deleted == 3
        assert _keys(client, ns_a) == []
        # Sentinel ve diger namespace korunuyor.
        assert client.get(sentinel) == b"korunmali"
        assert client.get(other_key) == b"y"
        assert _keys(client, ns_b) == [other_key]
    finally:
        # Yalnizca bu testin yazdigi anahtarlar; FLUSHDB yok.
        try:
            client.delete(*created)
        finally:
            client.close()


def test_namespace_cleanup_does_not_touch_unrelated_db15_keys():
    """Temizlik baska bir on ekli anahtari (DB15 kullanici verisi) silmemeli."""
    client = _redis_or_skip()
    unrelated = f"tarim_web:weather-cache:{uuid.uuid4().hex}"
    namespace = f"tarimplatform:e2e:{uuid.uuid4().hex[:12]}"
    own_key = f"{namespace}:cache:1"

    try:
        client.set(unrelated, "payload")
        client.set(own_key, "x")
        assert _cleanup_redis_namespace(REDIS_URL, namespace) == 1
        assert client.get(unrelated) == b"payload"
        assert client.get(own_key) is None
    finally:
        try:
            client.delete(unrelated, own_key)
        finally:
            client.close()
