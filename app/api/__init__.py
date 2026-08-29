"""API katmanı ortak yardımcıları.

Tüm endpoint'lerde tutarlı JSON hata yanıtı dönülmesini sağlar.
"""
import logging

from flask import jsonify
from werkzeug.exceptions import HTTPException

logger = logging.getLogger(__name__)


def register_error_handlers(app):
    """Flask uygulamasına JSON tabanlı hata yanıtlarını bağlar."""

    @app.errorhandler(404)
    def not_found(err):
        return jsonify({"error": "Kaynak bulunamadı"}), 404

    @app.errorhandler(405)
    def method_not_allowed(err):
        return jsonify({"error": "Bu method bu kaynak üzerinde desteklenmiyor"}), 405

    @app.errorhandler(HTTPException)
    def http_error(err):
        return jsonify({"error": err.description or err.name}), err.code or 500

    @app.errorhandler(Exception)
    def internal_error(err):
        logger.exception("Beklenmeyen sunucu hatası: %s", err)
        return jsonify({"error": "Sunucu hatası"}), 500

    return app
