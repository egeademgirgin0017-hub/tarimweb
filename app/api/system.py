"""
System Settings & Health Check - Sistem ayarları ve dış API kontrolü.
"""

from datetime import UTC
from datetime import datetime
from urllib.error import URLError

from flask import Blueprint
from flask import current_app
from flask import jsonify
from pymongo.errors import PyMongoError

from app import limiter
from app.core.auth import token_required
from app.schemas.response import error_response
from app.schemas.response import success_response

system_bp = Blueprint("system", __name__, url_prefix="/api/system")


@system_bp.route("/health/external", methods=["GET"])
@limiter.exempt
def external_health():
    """Dış servislerin sağlık durumu."""
    results = {
        "timestamp": datetime.now(UTC).isoformat(),
        "services": {},
    }

    # Weather API kontrol
    weather_key = current_app.config.get("WEATHER_API_KEY", "")
    if weather_key:
        try:
            import urllib.request

            req = urllib.request.Request(
                f"https://api.openweathermap.org/data/2.5/weather?q=Istanbul&appid={weather_key}",
                method="GET",
            )
            # Kullanici girdisi degil, hardcoded https literal
            with urllib.request.urlopen(req, timeout=5) as resp:  # nosec B310
                results["services"]["weather_api"] = {
                    "status": "healthy" if resp.status == 200 else "degraded",
                    "status_code": resp.status,
                }
        except (URLError, OSError, TimeoutError) as e:
            results["services"]["weather_api"] = {
                "status": "unhealthy",
                "error": str(e)[:100],
            }
    else:
        results["services"]["weather_api"] = {"status": "not_configured"}

    # Redis kontrol
    try:
        from app.services.cache import cache

        results["services"]["redis"] = {
            "status": "healthy" if cache._enabled else "disabled",
        }
    except (ImportError, AttributeError) as e:
        results["services"]["redis"] = {"status": "unhealthy", "error": str(e)[:100]}

    # MongoDB kontrol
    try:
        from app.database import db_instance

        db_instance.command("ping")
        results["services"]["mongodb"] = {"status": "healthy"}
    except PyMongoError as e:
        results["services"]["mongodb"] = {"status": "unhealthy", "error": str(e)[:100]}

    # WebSocket kontrol
    try:
        from app.services.websocket import socketio

        results["services"]["websocket"] = {
            "status": "healthy" if socketio.server else "inactive",
        }
    except (ImportError, AttributeError) as e:
        results["services"]["websocket"] = {
            "status": "unhealthy",
            "error": str(e)[:100],
        }

    # Genel durum
    all_healthy = all(
        s.get("status") in ("healthy", "not_configured", "disabled")
        for s in results["services"].values()
    )
    results["overall"] = "healthy" if all_healthy else "degraded"

    return jsonify(results)


@system_bp.route("/settings", methods=["GET"])
@token_required
@limiter.limit("30 per minute")
def get_settings():
    """Sistem ayarları (sadece admin)."""
    from flask import g

    user = g.current_user

    if user.get("role") != "admin":
        return error_response("Yetkisiz erişim", 403)

    settings = {
        "app": {
            "debug": current_app.config.get("DEBUG", False),
            "testing": current_app.config.get("TESTING", False),
            "log_level": current_app.config.get("LOG_LEVEL", "INFO"),
        },
        "features": {
            "scheduler_enabled": current_app.config.get("SCHEDULER_ENABLED", True),
            "rate_limiting": current_app.config.get("RATELIMIT_HEADERS_ENABLED", True),
            "cors_origins": current_app.config.get("CORS_ORIGINS", "*"),
        },
        "limits": {
            "max_content_length_mb": current_app.config.get(
                "MAX_CONTENT_LENGTH", 16 * 1024 * 1024
            )
            // (1024 * 1024),
            "jwt_access_hours": current_app.config.get("JWT_ACCESS_HOURS", 2),
            "jwt_refresh_days": current_app.config.get("JWT_REFRESH_DAYS", 30),
        },
    }

    return success_response(data=settings)


@system_bp.route("/info", methods=["GET"])
@limiter.exempt
def system_info():
    """Genel sistem bilgisi (public)."""
    import platform

    info = {
        "name": "TOPRAK Tarım Platformu",
        "version": "1.0.0",
        "python_version": platform.python_version(),
        "timestamp": datetime.now(UTC).isoformat(),
        "endpoints": {
            "health": "/health",
            "docs": "/api/docs",
            "metrics": "/metrics",
        },
    }

    return success_response(data=info)
