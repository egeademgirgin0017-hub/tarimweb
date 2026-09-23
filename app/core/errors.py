"""
Global Error Handling - Merkezi hata yönetimi.
"""

import logging

from bson.errors import InvalidId
from flask import jsonify
from flask import render_template
from flask import request
from marshmallow import ValidationError
from pymongo.errors import PyMongoError
from redis.exceptions import RedisError

logger = logging.getLogger(__name__)


def register_error_handlers(app):
    """Tüm error handler'ları Flask app'a kaydet."""

    @app.errorhandler(400)
    def bad_request(e):
        return (
            jsonify(
                {
                    "success": False,
                    "error": "Geçersiz istek",
                    "message": (
                        str(e.description) if hasattr(e, "description") else str(e)
                    ),
                }
            ),
            400,
        )

    @app.errorhandler(404)
    def not_found(e):
        if request.path.startswith("/api/"):
            return (
                jsonify(
                    {
                        "success": False,
                        "error": "Kaynak bulunamadı",
                        "message": "İstenen kaynak mevcut değil",
                    }
                ),
                404,
            )
        return render_template("404.html"), 404

    @app.errorhandler(405)
    def method_not_allowed(e):
        return (
            jsonify(
                {
                    "success": False,
                    "error": "Method izin verilmiyor",
                    "message": "Bu endpoint için istenen method desteklenmiyor",
                }
            ),
            405,
        )

    @app.errorhandler(429)
    def rate_limit_exceeded(e):
        return (
            jsonify(
                {
                    "success": False,
                    "error": "Çok fazla istek",
                    "message": "Rate limit aşıldı, lütfen bekleyin",
                    "retry_after": e.description if hasattr(e, "description") else None,
                }
            ),
            429,
        )

    @app.errorhandler(500)
    def internal_error(e):
        logger.error(f"Sunucu hatasi: {e}", exc_info=True)
        # API istekleri için tutarlı JSON; sayfa istekleri de JSON alır çünkü
        # 500.html şablonu repo'da bulunmuyor (eskiden render hatası riski vardı).
        return (
            jsonify(
                {
                    "success": False,
                    "error": "Sunucu hatası",
                    "message": "Beklenmeyen bir hata oluştu",
                }
            ),
            500,
        )

    @app.errorhandler(ValidationError)
    def validation_error(e):
        return (
            jsonify(
                {"success": False, "error": "Doğrulama hatası", "messages": e.messages}
            ),
            400,
        )

    @app.errorhandler(InvalidId)
    def invalid_object_id(e):
        return (
            jsonify(
                {
                    "success": False,
                    "error": "Geçersiz ID",
                    "message": "Verilen ID formatı geçersiz",
                }
            ),
            400,
        )

    @app.errorhandler(PyMongoError)
    def mongo_error(e):
        logger.error(f"MongoDB hatasi: {e}", exc_info=True)
        return (
            jsonify(
                {
                    "success": False,
                    "error": "Veritabanı hatası",
                    "message": "Veritabanı işlemi başarısız",
                }
            ),
            503,
        )

    @app.errorhandler(RedisError)
    def redis_error(e):
        logger.error(f"Redis hatasi: {e}", exc_info=True)
        return (
            jsonify(
                {
                    "success": False,
                    "error": "Cache hatası",
                    "message": "Cache servisi kullanılamıyor",
                }
            ),
            503,
        )
