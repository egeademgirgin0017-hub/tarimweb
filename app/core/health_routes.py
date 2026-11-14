"""/health ve /health/detailed route'lari (create_app'ten tasinan).

Route yollari ve endpoint adlari orijinal ile birebir aynidir; uptime
olcumu icin app_start_time create_app() icinden gecirilir.
"""

from flask import Flask
from flask import jsonify
from pymongo.errors import PyMongoError


def register_health_routes(app: Flask, app_start_time: float) -> None:
    """Health route'larini kaydeder; uptime baslangici app_start_time."""
    from app import limiter

    @app.route("/health/detailed")
    @limiter.exempt
    def health_detailed():
        """Detaylı sağlık durumu."""
        import time

        from app.services.cache import cache
        from app.services.monitoring import HealthChecker

        detailed = HealthChecker.full_check()

        # Cache durumu
        cache_status = "healthy" if cache._enabled else "disabled"
        detailed["cache"] = {"status": cache_status}

        # Uptime
        detailed["uptime_seconds"] = round(time.time() - app_start_time, 2)

        return jsonify(detailed)

    @app.route("/health")
    @limiter.exempt
    def health():
        """Basit sağlık durumu."""
        from app.database import db_instance
        from app.services.monitoring import HealthChecker
        from app.services.monitoring import _safe_error
        from app.services.websocket import socketio as _socketio

        try:
            db_instance.command("ping")
            mongo_status = {"status": "healthy"}
        except PyMongoError as e:
            mongo_status = {"status": "unhealthy", "error": _safe_error(e)}

        redis_status = HealthChecker.check_redis()

        overall = "healthy"
        if mongo_status["status"] != "healthy":
            overall = "critical"
        elif redis_status["status"] != "healthy":
            overall = "degraded"

        ws_ready = _socketio.server is not None

        return jsonify(
            {
                "status": overall,
                "mongo": mongo_status,
                "redis": redis_status,
                "websocket": ws_ready,
            }
        )
