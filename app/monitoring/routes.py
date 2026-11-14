from flask import Blueprint
from flask import current_app
from flask import jsonify
from redis.exceptions import RedisError

from app import limiter
from app.core.auth import admin_required
from app.services.cache import CacheConfigurationError
from app.services.cache import cache
from app.services.monitoring import HealthChecker
from app.services.monitoring import metrics

monitoring_bp = Blueprint("monitoring", __name__)


@monitoring_bp.route("/health", methods=["GET"])
@limiter.exempt
def health_check():
    """Public health check endpoint with system stats."""
    health = HealthChecker.full_health_check()

    # Genel durumu hesapla: MongoDB (ana veri deposu) sağlıklıysa "ok".
    # Redis test/dev ortamında kapatılabilir (memory://) — bilgisel olarak kalır.
    mongo = health.get("mongodb", {})
    if mongo.get("status") == "healthy":
        health["status"] = "ok"
    elif mongo.get("status") == "unhealthy" or "error" in mongo:
        health["status"] = "degraded"
    else:
        health["status"] = "ok"

    return jsonify(health)


health_bp = Blueprint("health_public", __name__)


@health_bp.route("/api/health", methods=["GET"])
@limiter.exempt
def public_health():
    """Public /api/health alias (load balancer ve CI health probe'lari icin)."""
    health = HealthChecker.full_health_check()
    mongo = health.get("mongodb", {})
    if mongo.get("status") == "unhealthy" or "error" in mongo:
        health["status"] = "degraded"
    else:
        health["status"] = "ok"
    return jsonify(health)


@monitoring_bp.route("/health/detailed", methods=["GET"])
@admin_required
def detailed_health():
    """Detailed health check (admin only)."""
    return jsonify(HealthChecker.full_health_check())


@monitoring_bp.route("/metrics", methods=["GET"])
@admin_required
def get_metrics():
    """Get application metrics (admin only)."""
    return jsonify(
        {
            "application": metrics.get_metrics(),
            "system": metrics.get_system_metrics(),
        }
    )


@monitoring_bp.route("/cache/stats", methods=["GET"])
@admin_required
def cache_stats():
    """Get cache statistics (admin only)."""
    if cache.redis_client:
        try:
            info = cache.redis_client.info()
            return jsonify(
                {
                    "status": "connected",
                    "used_memory": info.get("used_memory_human", "unknown"),
                    "connected_clients": info.get("connected_clients", 0),
                    "total_commands_processed": info.get("total_commands_processed", 0),
                    "keyspace_hits": info.get("keyspace_hits", 0),
                    "keyspace_misses": info.get("keyspace_misses", 0),
                }
            )
        except (RedisError, TypeError, ValueError, AttributeError) as exc:
            return jsonify({"status": "error", "error": str(exc)}), 500
    return jsonify({"status": "disconnected"}), 503


@monitoring_bp.route("/cache/clear", methods=["POST"])
@admin_required
def clear_cache():
    """Clear the application cache namespace (admin only)."""
    if not cache.redis_client:
        return jsonify({"status": "error", "error": "Redis not connected"}), 503

    try:
        cleared = cache.clear()
    except CacheConfigurationError:
        current_app.logger.error(
            "Cache clear reddedildi: CACHE_KEY_NAMESPACE bos"
        )
        return (
            jsonify(
                {
                    "status": "error",
                    "error": "Cache namespace yapilandirilmamis",
                }
            ),
            503,
        )
    except (RedisError, TypeError, ValueError, AttributeError):
        current_app.logger.exception("Cache temizleme basarisiz")
        return jsonify({"status": "error", "error": "Cache clear failed"}), 500

    return jsonify(
        {
            "status": "ok",
            "cleared": bool(cleared),
            "namespace": cache.namespace,
        }
    )
