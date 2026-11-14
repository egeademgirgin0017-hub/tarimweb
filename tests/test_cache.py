"""
Cache service tests - mevcut CacheService API'sine göre.
"""

import json
from unittest.mock import MagicMock

from app.services.cache import CacheService


class TestCacheService:
    """Test cache service functionality"""

    def test_cache_get_miss(self):
        service = CacheService()
        service._redis = MagicMock()
        service._redis.get.return_value = None

        result = service.get("test_key")
        assert result is None

    def test_cache_get_hit(self):
        service = CacheService()
        service._redis = MagicMock()
        service._redis.get.return_value = json.dumps({"data": "test"})

        result = service.get("test_key")
        assert result == {"data": "test"}

    def test_cache_set(self):
        service = CacheService()
        service._redis = MagicMock()

        result = service.set("test_key", {"data": "test"}, ttl=300)
        assert result is True
        service._redis.setex.assert_called_once()
        # TTL ve değer kontrol
        args, _ = service._redis.setex.call_args
        assert args[0] == "test_key"
        assert args[1] == 300

    def test_cache_delete(self):
        service = CacheService()
        service._redis = MagicMock()

        result = service.delete("test_key")
        assert result is True
        service._redis.delete.assert_called_once_with("test_key")

    def test_invalidate_pattern(self):
        service = CacheService()
        service._redis = MagicMock()
        # SCAN tabanlı implementasyon: ilk turda cursor=0 ile key listesi döner
        service._redis.scan.return_value = (0, ["key1", "key2"])
        service._redis.unlink.return_value = 2

        result = service.invalidate_pattern("test:*")
        assert result == 2
        # KEYS komutu yerine SCAN kullanılmalı (büyük key uzayında bloklamaz)
        service._redis.keys.assert_not_called()
        service._redis.scan.assert_called_once_with(cursor=0, match="test:*", count=200)
        # Toplu silmede bloklamayan UNLINK tercih edilmeli
        service._redis.unlink.assert_called_once_with("key1", "key2")
        service._redis.delete.assert_not_called()

    def test_invalidate_pattern_falls_back_to_delete(self):
        """UNLINK desteklemeyen istemcilerde DELETE'e düşülmeli."""
        service = CacheService()
        service._redis = MagicMock(spec=["scan", "delete"])
        service._redis.scan.return_value = (0, ["key1", "key2"])
        service._redis.delete.return_value = 2

        result = service.invalidate_pattern("test:*")
        assert result == 2
        service._redis.delete.assert_called_once_with("key1", "key2")

    def test_cache_without_redis(self):
        service = CacheService()
        service._redis = None
        service._enabled = False

        assert service.get("key") is None
        assert service.set("key", "value") is False
        assert service.delete("key") is False
        assert service.invalidate_pattern("key:*") == 0

    def test_make_key_stable(self):
        """Aynı girdi → aynı cache key üretilmeli."""
        service = CacheService()
        k1 = service._make_key("prefix", 1, 2, {"a": "b"})
        k2 = service._make_key("prefix", 1, 2, {"a": "b"})
        assert k1 == k2
        assert k1.startswith("tarimplatform:")


class TestCacheDecorator:
    """Test cache decorator"""

    def test_cached_decorator(self):
        service = CacheService()
        service._redis = MagicMock()
        # İlk çağrı cache miss
        service._redis.get.return_value = None

        call_count = 0

        @service.cached(prefix="test", ttl=60)
        def expensive_function(x):
            nonlocal call_count
            call_count += 1
            return x * 2

        result = expensive_function(5)
        assert result == 10
        assert call_count == 1
        # Sonuç cache'e yazıldı
        service._redis.setex.assert_called_once()

        # İkinci çağrı cache'ten okunmalı
        service._redis.get.return_value = "10"
        result = expensive_function(5)
        assert result == 10
        assert call_count == 1  # Fonksiyon tekrar çağrılmadı

    def test_cached_decorator_none_result(self):
        """None dönen fonksiyon cache'e yazılmamalı."""
        service = CacheService()
        service._redis = MagicMock()
        service._redis.get.return_value = None

        @service.cached(prefix="none-test")
        def returns_none():
            return None

        returns_none()
        service._redis.setex.assert_not_called()
