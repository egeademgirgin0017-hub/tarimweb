"""
System Settings & Health Check - Sistem ayarları ve dış API kontrolü.
"""

from datetime import UTC
from datetime import datetime
from urllib.error import URLError

import jwt
from flask import Blueprint
from flask import current_app
from flask import g
from flask import jsonify
from flask import request
from pymongo.errors import PyMongoError

from app import limiter
from app.core.auth import token_required
from app.core.security import verify_token
from app.schemas.response import error_response
from app.schemas.response import success_response

system_bp = Blueprint("system", __name__, url_prefix="/api/system")


def _gecerli_token_var():
    """İstekte geçerli bir erişim jetonu var mı?

    9.60: `external_health` `@token_required` kullanmıyor; dolayısıyla
    `g.current_user` **doldurulmaz**. Ayrıntılı sağlık haritasını yalnız
    oturum açmış istemcilere vermek için token burada doğrulanır.
    """
    baslik = request.headers.get("Authorization", "")
    if not baslik.startswith("Bearer "):
        return False
    jeton = baslik[7:].strip()
    if not jeton:
        return False
    try:
        return verify_token(jeton) is not None
    except (jwt.PyJWTError, TypeError, ValueError, AttributeError):
        # 9.60: geniş `except Exception` proje kuralına aykırıdır
        # (`tests/test_error_boundaries.py` bunu reddeder) ve geçersiz
        # jeton ayrıntı sızdırmamalıdır. JWT kütüphanesinin hata
        # tabanı + güvenli tür hataları yeterlidir.
        return False


@system_bp.route("/health/external", methods=["GET"])
@limiter.exempt
def external_health():
    """Dış servislerin sağlık durumu.

    9.60 GÜVENLİK: bu uç `limiter.exempt` ve kimlik doğrulaması istemiyor.
    Canlı doğrulama: kimliksiz istek 200 dönüyor ve tum altyapi haritasini
    acik ediyordu (mongodb/redis/websocket saglik durumu + weather API).
    Daha kotusu, bir servis coktugunde **`str(e)[:100]`** ile ham hata
    mesaji yayimlaniyordu:
        {"weather_api": {"status": "unhealthy",
                         "error": "HTTP Error 401: Unauthorized"}}
    Bu, saldiriga kurumsal altyapi hakkinda bilgi verir.

    Duzeltme:
      * Hata mesajlari **cevaba tasinmaz** (yalnizca sunucu loguna).
      * Kimliksiz cagrilara yalnizca **genel saglık** doner; ayrintili
        servis haritasi icin `?detailed=1` + gecersiz token gerekli.
    """
    # `g.current_user` yalnız `@token_required` ile dolar; bu uç o
    # decorator'ı kullanmadığı için orada kullanıcı YOKTUR. Ayrıntılı
    # görünüm için token'i kendimiz doğrularız (kimlik zorunlu DEĞİL:
    # kimliksiz çağrılar genel durumu alır).
    ayrintili = request.args.get("detailed") == "1" and _gecerli_token_var()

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
            # 9.60: ham hata mesaji cevaba TASINMAZ (altyapi bilgisi
            # sizdirir). Yalniz sunucu loguna yazilir.
            current_app.logger.warning("Weather API saglik kontrolu basarisiz: %s", e)
            results["services"]["weather_api"] = {"status": "unhealthy"}
    else:
        results["services"]["weather_api"] = {"status": "not_configured"}

    # Redis kontrol
    try:
        from app.services.cache import cache

        results["services"]["redis"] = {
            "status": "healthy" if cache._enabled else "disabled",
        }
    except (ImportError, AttributeError) as e:
        current_app.logger.warning("Redis saglik kontrolu basarisiz: %s", e)
        results["services"]["redis"] = {"status": "unhealthy"}

    # MongoDB kontrol
    try:
        from app.database import db_instance

        db_instance.command("ping")
        results["services"]["mongodb"] = {"status": "healthy"}
    except PyMongoError as e:
        current_app.logger.warning("MongoDB saglik kontrolu basarisiz: %s", e)
        results["services"]["mongodb"] = {"status": "unhealthy"}

    # WebSocket kontrol
    try:
        from app.services.websocket import socketio

        results["services"]["websocket"] = {
            "status": "healthy" if socketio.server else "inactive",
        }
    except (ImportError, AttributeError) as e:
        # 9.60: ham hata mesaji cevaba TASINMAZ.
        current_app.logger.warning("WebSocket saglik kontrolu basarisiz: %s", e)
        results["services"]["websocket"] = {"status": "unhealthy"}

    # Genel durum
    all_healthy = all(
        s.get("status") in ("healthy", "not_configured", "disabled")
        for s in results["services"].values()
    )
    results["overall"] = "healthy" if all_healthy else "degraded"

    if not ayrintili:
        # Kimliksiz çağrı: yalnız genel durum. Servis haritası kurumsal
        # altyapıyı (hangi servislerin açık olduğunu) ele verir.
        return success_response(
            data={
                "timestamp": results["timestamp"],
                "overall": results["overall"],
            }
        )

    return success_response(data=results)


@system_bp.route("/settings", methods=["GET"])
@token_required
@limiter.limit("30 per minute")
def get_settings():
    """Sistem ayarları (sadece admin)."""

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


@system_bp.route("/stats", methods=["GET"])
@limiter.exempt
def system_stats():
    """Sistem istatistikleri (public, token gerektirmez)."""
    from app.database import db_instance

    db = db_instance.db

    # Cihaz sayısı
    try:
        device_count = db.devices.count_documents({})
    except PyMongoError:
        device_count = 0

    # Farm sayısı
    try:
        farm_count = db.farms.count_documents({})
    except PyMongoError:
        farm_count = 0

    # Kullanıcı sayısı
    try:
        user_count = db.users.count_documents({})
    except PyMongoError:
        user_count = 0

    stats = {
        "timestamp": datetime.now(UTC).isoformat(),
        "statistics": {
            "total_devices": device_count,
            "total_farms": farm_count,
            "total_users": user_count,
        },
    }

    return success_response(data=stats)
