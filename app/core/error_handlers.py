"""
Merkezi Hata Yönetimi - Tüm exception'ları tek noktadan yönet.
"""

from functools import wraps
import logging
import traceback

from bson.errors import InvalidId
from flask import current_app, jsonify
import jwt
from pymongo.errors import DuplicateKeyError, PyMongoError
from werkzeug.exceptions import HTTPException

logger = logging.getLogger(__name__)


class APIError(Exception):
    """API için özel hata sınıfı."""

    def __init__(self, message: str, status_code: int = 400, details: dict = None):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.details = details or {}


class ValidationError(APIError):
    """Veri doğrulama hatası."""

    def __init__(self, message: str, details: dict = None):
        super().__init__(message, status_code=400, details=details)


class NotFoundError(APIError):
    """Kaynak bulunamadı hatası."""

    def __init__(self, message: str = "Kaynak bulunamadı"):
        super().__init__(message, status_code=404)


class UnauthorizedError(APIError):
    """Yetkisiz erişim hatası."""

    def __init__(self, message: str = "Yetkisiz erişim"):
        super().__init__(message, status_code=401)


class ForbiddenError(APIError):
    """Yasak erişim hatası."""

    def __init__(self, message: str = "Bu işlem için yetkiniz yok"):
        super().__init__(message, status_code=403)


class RateLimitError(APIError):
    """Rate limit aşımı hatası."""

    def __init__(self, message: str = "Çok fazla istek gönderildi, lütfen bekleyin"):
        super().__init__(message, status_code=429)


class ConflictError(APIError):
    """Çakışma/mükerrer kayıt hatası."""

    def __init__(self, message: str = "Bu kayıt zaten mevcut"):
        super().__init__(message, status_code=409)


def register_error_handlers(app):
    """Tüm hata handler'larını Flask app'e kaydet."""

    @app.errorhandler(APIError)
    def handle_api_error(error):
        """Özel API hatalarını yakala."""
        response = {
            "error": error.message,
            "status_code": error.status_code,
        }
        if error.details:
            response["details"] = error.details

        if error.status_code >= 500:
            logger.error("API Error: %s", error.message, exc_info=True)

        return jsonify(response), error.status_code

    @app.errorhandler(HTTPException)
    def handle_http_error(error):
        """Werkzeug HTTP hatalarını yakala."""
        response = {
            "error": error.description,
            "status_code": error.code,
        }
        return jsonify(response), error.code

    @app.errorhandler(DuplicateKeyError)
    def handle_duplicate_key_error(error):
        """MongoDB duplicate key hatası."""
        logger.warning("Duplicate key error: %s", error)
        return (
            jsonify(
                {
                    "error": "Bu kayıt zaten mevcut",
                    "status_code": 409,
                }
            ),
            409,
        )

    @app.errorhandler(InvalidId)
    def handle_invalid_id_error(error):
        """Geçersiz ObjectId hatası."""
        return (
            jsonify(
                {
                    "error": "Geçersiz ID formatı",
                    "status_code": 400,
                }
            ),
            400,
        )

    @app.errorhandler(jwt.ExpiredSignatureError)
    def handle_expired_token(error):
        """Süresi dolmuş JWT hatası."""
        return (
            jsonify(
                {
                    "error": "Oturum süresi dolmuş, lütfen tekrar giriş yapın",
                    "status_code": 401,
                }
            ),
            401,
        )

    @app.errorhandler(jwt.InvalidTokenError)
    def handle_invalid_token(error):
        """Geçersiz JWT hatası."""
        return (
            jsonify(
                {
                    "error": "Geçersiz kimlik doğrulama bilgisi",
                    "status_code": 401,
                }
            ),
            401,
        )

    @app.errorhandler(PyMongoError)
    def handle_mongo_error(error):
        """MongoDB genel hataları."""
        logger.error("MongoDB error: %s", error, exc_info=True)
        return (
            jsonify(
                {
                    "error": "Veritabanı hatası, lütfen daha sonra tekrar deneyin",
                    "status_code": 503,
                }
            ),
            503,
        )

    @app.errorhandler(Exception)
    def handle_generic_error(error):
        """Beklenmeyen tüm hatalar."""
        logger.error("Unhandled error: %s", error, exc_info=True)

        # Development modunda detaylı hata göster
        if app.config.get("DEBUG"):
            return (
                jsonify(
                    {
                        "error": str(error),
                        "traceback": traceback.format_exc(),
                        "status_code": 500,
                    }
                ),
                500,
            )

        return (
            jsonify(
                {
                    "error": "Sunucu hatası, lütfen daha sonra tekrar deneyin",
                    "status_code": 500,
                }
            ),
            500,
        )


def handle_exceptions(f):
    """Decorator: Route'larda exception yakalamak için."""

    @wraps(f)
    def wrapper(*args, **kwargs):
        try:
            return f(*args, **kwargs)
        except APIError:
            raise
        except ValueError as e:
            raise ValidationError(str(e))
        except KeyError as e:
            raise ValidationError(f"Eksik alan: {e}")
        except PyMongoError as e:
            logger.error("MongoDB error in %s: %s", f.__name__, e)
            raise APIError("Veritabanı hatası", status_code=503)
        except Exception as e:
            logger.error("Unexpected error in %s: %s", f.__name__, e, exc_info=True)
            raise APIError("Sunucu hatası", status_code=500)

    return wrapper
