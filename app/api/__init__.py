"""API katmanı ortak yardımcıları.

Tüm endpoint'lerde tutarlı JSON hata yanıtı dönülmesini sağlar.
"""
import logging

from flask import jsonify, render_template_string
from werkzeug.exceptions import HTTPException

logger = logging.getLogger(__name__)

SWAGGER_HTML = """
<!DOCTYPE html>
<html lang="tr">
<head>
    <meta charset="UTF-8">
    <title>Tarım Platformu API Dokümantasyonu</title>
    <link rel="stylesheet" href="https://unpkg.com/swagger-ui-dist@5.10.0/swagger-ui.css">
</head>
<body>
    <div id="swagger-ui"></div>
    <script src="https://unpkg.com/swagger-ui-dist@5.10.0/swagger-ui-bundle.js"></script>
    <script>
        SwaggerUIBundle({
            url: "/api/docs/spec",
            dom_id: '#swagger-ui',
            presets: [SwaggerUIBundle.presets.apis],
            layout: "BaseLayout"
        });
    </script>
</body>
</html>
"""

API_SPEC = {
    "openapi": "3.0.0",
    "info": {
        "title": "Tarım Platformu API",
        "version": "1.0.0",
        "description": "Akıllı tarım platformu REST API dokümantasyonu"
    },
    "servers": [{"url": "/", "description": "Mevcut sunucu"}],
    "paths": {}
}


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


def register_docs_routes(app):
    """API dokümantasyon route'larını kaydet."""
    
    @app.route("/api/docs/spec", methods=["GET"])
    def api_spec():
        return jsonify(API_SPEC)
    
    @app.route("/api/docs", methods=["GET"])
    def api_docs():
        return render_template_string(SWAGGER_HTML)
