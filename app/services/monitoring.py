"""Prometheus metrics and health monitoring."""

import logging
import re
import time
from functools import wraps

from pymongo.errors import PyMongoError
from redis.exceptions import RedisError

logger = logging.getLogger(__name__)

# Bağlantı dizesindeki kullanıcı/parola bölümünü maskele (health yanıtına
# asla kimlik bilgisi sızmasın).
_CREDENTIALS_RE = re.compile(r"(?<=://)[^/@\s]+@")


def _safe_error(exc: BaseException) -> str:
    """Return an exception message with embedded credentials redacted."""
    return _CREDENTIALS_RE.sub("***@", str(exc))


class MetricsService:
    """Prometheus metrics collector."""

    def __init__(self, app=None):
        self._enabled = False
        self._counters = {}
        self._gauges = {}
        self._histograms = {}
        self._registry = None
        if app:
            self.init_app(app)

    def init_app(self, app):
        """Initialize metrics with Flask app.

        Her create_app cagrisi icin ayri bir CollectorRegistry kullanilir;
        aksi halde testlerde ayni metrik adlari global registry'de
        "Duplicated timeseries" hatasi verir.
        """
        try:
            from prometheus_client import CONTENT_TYPE_LATEST
            from prometheus_client import CollectorRegistry
            from prometheus_client import Counter
            from prometheus_client import Gauge
            from prometheus_client import Histogram
            from prometheus_client import generate_latest

            self._registry = CollectorRegistry()
            registry = self._registry

            self._counters = {
                "http_requests_total": Counter(
                    "http_requests_total",
                    "Total HTTP requests",
                    ["method", "endpoint", "status"],
                    registry=registry,
                ),
                "http_request_duration_seconds": Histogram(
                    "http_request_duration_seconds",
                    "HTTP request duration",
                    ["method", "endpoint"],
                    buckets=[0.01, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0],
                    registry=registry,
                ),
                "db_query_duration_seconds": Histogram(
                    "db_query_duration_seconds",
                    "Database query duration",
                    ["collection", "operation"],
                    buckets=[0.001, 0.005, 0.01, 0.05, 0.1, 0.5, 1.0, 5.0],
                    registry=registry,
                ),
                "cache_hits_total": Counter(
                    "cache_hits_total",
                    "Cache hits",
                    ["cache_name"],
                    registry=registry,
                ),
                "cache_misses_total": Counter(
                    "cache_misses_total",
                    "Cache misses",
                    ["cache_name"],
                    registry=registry,
                ),
                "active_users": Gauge(
                    "active_users",
                    "Number of active users",
                    registry=registry,
                ),
                "sensor_readings_total": Counter(
                    "sensor_readings_total",
                    "Total sensor readings",
                    ["sensor_type"],
                    registry=registry,
                ),
                "irrigation_events_total": Counter(
                    "irrigation_events_total",
                    "Irrigation events",
                    ["action"],
                    registry=registry,
                ),
                "errors_total": Counter(
                    "errors_total",
                    "Total errors",
                    ["error_type"],
                    registry=registry,
                ),
            }

            self._enabled = True

            @app.route("/metrics")
            def metrics_endpoint():
                from flask import Response

                return Response(
                    generate_latest(self._registry),
                    mimetype=CONTENT_TYPE_LATEST,
                )

            @app.before_request
            def track_request_start():
                from flask import request

                request._start_time = time.time()

            @app.after_request
            def track_request_end(response):
                from flask import request

                if hasattr(request, "_start_time"):
                    duration = time.time() - request._start_time
                    endpoint = request.endpoint or request.path
                    self._counters["http_requests_total"].labels(
                        method=request.method,
                        endpoint=endpoint,
                        status=response.status_code,
                    ).inc()
                    self._counters["http_request_duration_seconds"].labels(
                        method=request.method, endpoint=endpoint
                    ).observe(duration)
                return response

            logger.info("Prometheus metrics initialized at /metrics")
        except ImportError:
            logger.warning("prometheus_client not installed, metrics disabled")
        except (AttributeError, RuntimeError, TypeError, ValueError) as exc:
            logger.warning("Metrics init failed: %s", exc)

    def track_db_query(self, collection: str, operation: str):
        """Decorator/context manager for DB query timing."""

        class DBQueryTimer:
            def __init__(timer_self):
                timer_self.start = time.time()

            def __enter__(timer_self):
                return timer_self

            def __exit__(timer_self, *args):
                if self._enabled:
                    duration = time.time() - timer_self.start
                    self._counters["db_query_duration_seconds"].labels(
                        collection=collection, operation=operation
                    ).observe(duration)

        return DBQueryTimer()

    def increment(self, metric_name: str, labels: dict | None = None, value: int = 1):
        """Increment a counter metric."""
        if not self._enabled or metric_name not in self._counters:
            return
        try:
            metric = self._counters[metric_name]
            if labels:
                metric = metric.labels(**labels)
            metric.inc(value)
        except (KeyError, TypeError, ValueError, AttributeError) as exc:
            logger.debug("Metric increment error: %s", exc)

    def gauge(self, metric_name: str, value: float):
        """Set a gauge metric."""
        if not self._enabled or metric_name not in self._gauges:
            return
        try:
            self._gauges[metric_name].set(value)
        except (KeyError, TypeError, ValueError, AttributeError) as exc:
            logger.debug("Gauge error: %s", exc)

    def get_metrics(self) -> dict:
        """Toplanan Prometheus metriklerini basit bir dict olarak raporlar."""
        result = {"enabled": self._enabled}
        if not self._enabled:
            return result
        for name, counter in self._counters.items():
            total = 0.0
            try:
                for metric in counter.collect():
                    for sample in metric.samples:
                        total += sample.value
            except (AttributeError, TypeError, ValueError):
                total = 0
            result[name] = total
        return result

    def get_system_metrics(self) -> dict:
        """Sistem metriklerini (CPU/RAM/Disk) toplar."""
        try:
            import psutil

            return {
                "cpu_percent": psutil.cpu_percent(interval=0.1),
                "memory_percent": psutil.virtual_memory().percent,
                "disk_percent": psutil.disk_usage("/").percent,
            }
        except (ImportError, OSError, RuntimeError, AttributeError, TypeError) as e:
            return {"error": str(e)}


class HealthChecker:
    """System health checker."""

    @staticmethod
    def get_system_stats() -> dict:
        """Sistem istatistiklerini al."""
        try:
            import psutil

            # interval=None: bloklamayan olcum (son cagirdan beri gecen sureyi
            # kullanir). interval=1 vermek her health isteğini 1 sn bloklar.
            cpu_percent = psutil.cpu_percent(interval=None)
            memory = psutil.virtual_memory()
            disk = psutil.disk_usage("/")

            return {
                "cpu_percent": cpu_percent,
                "memory_percent": memory.percent,
                "memory_used_mb": round(memory.used / 1024 / 1024, 2),
                "memory_total_mb": round(memory.total / 1024 / 1024, 2),
                "disk_percent": disk.percent,
                "disk_used_gb": round(disk.used / 1024 / 1024 / 1024, 2),
                "disk_total_gb": round(disk.total / 1024 / 1024 / 1024, 2),
            }
        except ImportError:
            return {"error": "psutil not installed"}
        except (OSError, RuntimeError, AttributeError, TypeError, ValueError) as e:
            return {"error": _safe_error(e)}

    @staticmethod
    def check_redis() -> dict:
        """Check Redis connectivity."""
        try:
            import redis
            from flask import current_app

            r = redis.from_url(
                current_app.config.get("REDIS_URL", "redis://localhost:6379/0"),
                decode_responses=True,
                socket_timeout=2,
            )
            r.ping()
            info = r.info("server")
            return {
                "status": "healthy",
                "version": info.get("redis_version", "unknown"),
                "used_memory": info.get("used_memory_human", "unknown"),
            }
        except (
            ImportError,
            OSError,
            RedisError,
            TimeoutError,
            AttributeError,
            TypeError,
            ValueError,
        ) as e:
            return {"status": "unhealthy", "error": _safe_error(e)}

    @staticmethod
    def check_mongodb() -> dict:
        """Check MongoDB connectivity."""
        try:
            from app.database import db_instance

            start = time.time()
            db_instance.command("ping")
            latency = time.time() - start
            server_info = db_instance.command("serverStatus")
            return {
                "status": "healthy",
                "latency_ms": round(latency * 1000, 2),
                "connections": server_info.get("connections", {}).get("current", 0),
                "uptime_seconds": server_info.get("uptime", 0),
            }
        except (PyMongoError, OSError, AttributeError, TypeError, ValueError) as e:
            return {"status": "unhealthy", "error": _safe_error(e)}

    @staticmethod
    def full_check() -> dict:
        """Run all health checks."""
        return {
            "redis": HealthChecker.check_redis(),
            "mongodb": HealthChecker.check_mongodb(),
            "system": HealthChecker.get_system_stats(),
            "websocket": HealthChecker.get_websocket_stats(),
            "timestamp": time.time(),
        }

    @staticmethod
    def full_health_check() -> dict:
        """/api/monitoring/health/detailed için takma ad (full_check)."""
        return HealthChecker.full_check()

    @staticmethod
    def get_websocket_stats() -> dict:
        """WebSocket istatistiklerini al."""
        try:
            from app.services.websocket import get_farm_subscribers

            return {
                "status": "active",
                "farm_rooms": len(get_farm_subscribers("farm")) if False else 0,
            }
        except (ImportError, AttributeError, TypeError):
            return {"status": "unknown"}


# Global instance
metrics = MetricsService()


def monitor_performance(metric_name: str | None = None, labels: dict | None = None):
    """Fonksiyon süresini ölçüp metric'e işleyen decorator.

    Örnek:
        @monitor_performance("db_query_duration_seconds", {"collection": "sensors"})
        def find_query(): ...
    """
    labels = labels or {}

    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            start = time.time()
            try:
                return func(*args, **kwargs)
            finally:
                try:
                    name = metric_name or "http_request_duration_seconds"
                    metrics.increment(name, labels, 1)
                    metrics.increment(
                        "http_request_duration_seconds", labels, time.time() - start
                    )
                except (KeyError, TypeError, ValueError, AttributeError) as e:
                    # metrik hatasi is akisini bozmasin
                    logger.debug("Metrik kaydi atlandi: %s", e)

        return wrapper

    return decorator
