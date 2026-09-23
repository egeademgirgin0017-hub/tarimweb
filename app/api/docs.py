"""
API Documentation - OpenAPI 3.0 spec ve Swagger UI.
Flasgger yerine lightweight alternatif.
"""

from flask import Blueprint
from flask import jsonify
from flask import render_template_string

from app import limiter

docs_bp = Blueprint("docs", __name__, url_prefix="/api/docs")

SWAGGER_UI_HTML = """
<!DOCTYPE html>
<html lang="tr">
<head>
    <meta charset="UTF-8">
    <title>TOPRAK API Documentation</title>
    <link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/swagger-ui-dist@5/swagger-ui.css">
    <style>
        body { margin: 0; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; }
        .topbar { background: #8dc63f; padding: 1rem 2rem; color: white; }
        .topbar h1 { margin: 0; font-size: 1.5rem; }
        .topbar p { margin: 0.5rem 0 0; opacity: 0.9; }
    </style>
</head>
<body>
    <div class="topbar">
        <h1>TOPRAK Tarım Platformu</h1>
        <p>API Dokümantasyonu - OpenAPI 3.0</p>
    </div>
    <div id="swagger-ui"></div>
    <script src="https://cdn.jsdelivr.net/npm/swagger-ui-dist@5/swagger-ui-bundle.js"></script>
    <script>
        SwaggerUIBundle({
            url: "/api/docs/openapi.json",
            dom_id: '#swagger-ui',
            deepLinking: true,
            presets: [SwaggerUIBundle.presets.apis, SwaggerUIBundle.SwaggerUIStandalonePreset],
        });
    </script>
</body>
</html>
"""


@docs_bp.route("")
@limiter.exempt
def swagger_ui():
    """Swagger UI sayfası."""
    return render_template_string(SWAGGER_UI_HTML)


@docs_bp.route("/openapi.json")
@limiter.exempt
def openapi_spec():
    """OpenAPI 3.0 specification."""
    spec = {
        "openapi": "3.0.3",
        "info": {
            "title": "TOPRAK Tarım Platformu API",
            "version": "1.0.0",
            "description": "Modern tarım yönetim platformu REST API",
            "contact": {"email": "info@toprak.example"},
        },
        "servers": [{"url": "/", "description": "Mevcut sunucu"}],
        "paths": _get_paths(),
        "components": {
            "securitySchemes": {
                "bearerAuth": {
                    "type": "http",
                    "scheme": "bearer",
                    "bearerFormat": "JWT",
                },
                "cookieAuth": {"type": "apiKey", "in": "cookie", "name": "token"},
            }
        },
    }
    return jsonify(spec)


def _get_paths():
    """Tüm endpoint'leri otomatik listele."""
    from flask import current_app as app

    paths = {}
    for rule in app.url_map.iter_rules():
        if rule.endpoint == "static":
            continue
        path = str(rule.rule)
        methods = {}
        for method in rule.methods - {"HEAD", "OPTIONS"}:
            methods[method.lower()] = {
                "summary": f"{method} {path}",
                "responses": {"200": {"description": "Success"}},
            }
        if path not in paths:
            paths[path] = {}
        paths[path].update(methods)
    return paths
