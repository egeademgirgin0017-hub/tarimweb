"""Redis-backed cache service for API response caching."""

import hashlib
import json
import logging
from functools import wraps
from typing import Any
from typing import Callable
from typing import Optional

from redis.exceptions import RedisError

logger = logging.getLogger(__name__)


class CacheConfigurationError(RuntimeError):
    """Cache yapilandirmasi eksik veya gecersiz oldugunda firlatilir."""


# Cache TTL'leri (saniye cinsinden)
CACHE_TTL = {
    "user_profile": 300,  # 5 dakika
    "farm_detail": 600,  # 10 dakika
    "farm_list": 60,  # 1 dakika
    "field_detail": 300,  # 5 dakika
    "crop_detail": 300,  # 5 dakika
    "device_detail": 60,  # 1 dakika
    "sensor_latest": 30,  # 30 saniye
    "sensor_data": 60,  # 1 dakika
    "weather_current": 600,  # 10 dakika
    "weather_forecast": 3600,  # 1 saat
    "irrigation_schedule": 300,  # 5 dakika
    "notifications": 60,  # 1 dakika
    "search_results": 120,  # 2 dakika
    "analytics": 300,  # 5 dakika
    "map_data": 300,  # 5 dakika
}

# Cache key prefix'leri
CACHE_KEYS = {
    "user_profile": "user:{user_id}:profile",
    "farm_detail": "farm:{farm_id}",
    "farm_list": "farms:user:{user_id}",
    "field_detail": "field:{field_id}",
    "crop_detail": "crop:{crop_id}",
    "device_detail": "device:{device_id}",
    "sensor_latest": "sensor:{device_id}:latest",
    "sensor_data": "sensor:{device_id}:data",
    "weather_current": "weather:current:{lat}:{lon}",
    "weather_forecast": "weather:forecast:{lat}:{lon}",
    "irrigation_schedule": "irrigation:schedule:{user_id}",
    "notifications": "notifications:user:{user_id}",
    "search_results": "search:{query}",
    "analytics": "analytics:{user_id}:{type}",
    "map_data": "map:{user_id}:{type}",
}


class CacheService:
    """Redis cache wrapper with automatic serialization."""

    def __init__(self, app=None):
        self._redis = None
        self._enabled = True
        self._namespace: str = "tarimplatform"
        if app:
            self.init_app(app)

    @property
    def redis_client(self):
        """Return the active Redis client, if initialization succeeded."""
        return self._redis

    @property
    def namespace(self) -> str:
        """Return the active cache key namespace."""
        return self._namespace

    def init_app(self, app):
        """Initialize cache with Flask app."""
        try:
            import redis

            redis_url = app.config.get("REDIS_URL", "redis://localhost:6379/0")
            configured_namespace = app.config.get("CACHE_KEY_NAMESPACE")
            if configured_namespace is None:
                configured_namespace = "tarimplatform"
            self._namespace = str(configured_namespace).strip()
            self._redis = redis.from_url(redis_url, decode_responses=True)
            self._redis.ping()
            self._enabled = True
            logger.info("Redis cache connected: %s", redis_url)
        except (
            ImportError,
            RedisError,
            OSError,
            TypeError,
            ValueError,
            AttributeError,
        ) as exc:
            self._enabled = False
            logger.warning("Redis cache disabled: %s", exc)

    def _make_key(self, prefix: str, *args, **kwargs) -> str:
        """Generate cache key from arguments."""
        raw = f"{prefix}:{json.dumps(args, sort_keys=True, default=str)}:{json.dumps(kwargs, sort_keys=True, default=str)}"
        return f"{self._namespace}:{hashlib.md5(raw.encode(), usedforsecurity=False).hexdigest()}"

    def get(self, key: str) -> Optional[Any]:
        """Get value from cache."""
        if not self._enabled or not self._redis:
            return None
        try:
            value = self._redis.get(key)
            if value:
                return json.loads(value)
        except (RedisError, TypeError, ValueError, AttributeError) as exc:
            logger.debug("Cache get error: %s", exc)
        return None

    def set(self, key: str, value: Any, ttl: int = 300) -> bool:
        """Set value with TTL (seconds)."""
        if not self._enabled or not self._redis:
            return False
        try:
            self._redis.setex(key, ttl, json.dumps(value, default=str))
            return True
        except (RedisError, TypeError, ValueError, AttributeError) as exc:
            logger.debug("Cache set error: %s", exc)
            return False

    def delete(self, key: str) -> bool:
        """Delete key from cache."""
        if not self._enabled or not self._redis:
            return False
        try:
            self._redis.delete(key)
            return True
        except (RedisError, TypeError, ValueError, AttributeError) as exc:
            logger.debug("Cache delete error: %s", exc)
            return False

    def _delete_keys(self, keys) -> int:
        """Delete a batch of keys, preferring UNLINK over DELETE."""
        if not keys:
            return 0
        unlink = getattr(self._redis, "unlink", None)
        if callable(unlink):
            return int(unlink(*keys))
        return int(self._redis.delete(*keys))

    def invalidate_pattern(self, pattern: str) -> int:
        """Invalidate all keys matching pattern (SCAN tabanlı, KEYS yok)."""
        if not self._enabled or not self._redis:
            return 0
        try:
            deleted = 0
            cursor = 0
            while True:
                cursor, keys = self._redis.scan(cursor=cursor, match=pattern, count=200)
                if keys:
                    deleted += self._delete_keys(keys)
                if cursor == 0:
                    break
            return deleted
        except (RedisError, TypeError, ValueError, AttributeError) as exc:
            logger.debug("Cache invalidate error: %s", exc)
        return 0

    def delete_pattern(self, pattern: str) -> int:
        """Alias for invalidate_pattern (modullerin kullandigi isim)."""
        return self.invalidate_pattern(pattern)

    def cached(self, prefix: str, ttl: int = 300):
        """Decorator for caching function results."""

        def decorator(f: Callable):
            @wraps(f)
            def wrapper(*args, **kwargs):
                # Skip cache for fresh data requests
                if kwargs.get("fresh"):
                    return f(*args, **kwargs)

                key = self._make_key(prefix, *args, **kwargs)
                cached = self.get(key)
                if cached is not None:
                    return cached

                result = f(*args, **kwargs)
                if result is not None:
                    self.set(key, result, ttl)
                return result

            return wrapper

        return decorator

    def memoize(self, timeout: int = 300, prefix: str = "memoize"):
        """Flask-Caching'in memoize dekoratorune gecis uyumlulugu.

        Fonksiyon sonuclarini argumanlara gore onbellekler. ``cached()``
        uzerine insa edildigi icin ayni key uretme/okuma mantigini kullanir.
        """

        def decorator(f: Callable):
            @wraps(f)
            def wrapper(*args, **kwargs):
                # Skip cache for fresh data requests
                if kwargs.get("fresh"):
                    return f(*args, **kwargs)

                key = self._make_key(prefix, *args, **kwargs)
                cached = self.get(key)
                if cached is not None:
                    return cached

                result = f(*args, **kwargs)
                if result is not None:
                    self.set(key, result, timeout)
                return result

            return wrapper

        return decorator

    def clear(self) -> bool:
        """Clear only the keys belonging to the configured cache namespace.

        Fails safe when the namespace is empty: an empty prefix would match
        every key (including rate-limit/Socket.IO/session keys), so callers
        get an explicit configuration error instead of a destructive clear.
        """
        if not self._enabled or not self._redis:
            return False
        namespace = str(self._namespace or "").strip()
        if not namespace:
            raise CacheConfigurationError("CACHE_KEY_NAMESPACE tanimli degil")
        return self.invalidate_pattern(f"{namespace}:*") > 0


def cache_key(key_type: str, **kwargs) -> str:
    """Cache key olustur.

    Ornek:
        cache_key("farm_detail", farm_id="123")
        -> "farm:123"
    """
    template = CACHE_KEYS.get(key_type, key_type)
    try:
        return template.format(**kwargs)
    except KeyError:
        return f"tarimplatform:{key_type}:{json.dumps(kwargs, sort_keys=True, default=str)}"


# Global instance
cache = CacheService()
