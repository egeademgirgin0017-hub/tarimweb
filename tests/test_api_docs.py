"""`app/api/docs.py` — OpenAPI spec + Swagger UI route testleri.

Modül önceki kapsamda branch=0'dı: `swagger_ui` (HTML), `openapi_spec`
(JSON spec) ve `_get_paths` (route tarama — `static` atlama dalı, method
döngüsü, paths birleştirme) hiç doğrudan çağrılmamıştı.

Burada gerçek Flask test client ile her route ve her dal doğrulanır.
"""


class TestSwaggerUi:
    """GET /api/docs — Swagger UI HTML sayfası."""

    def test_returns_html_page(self, client):
        resp = client.get("/api/docs")

        assert resp.status_code == 200
        assert resp.content_type.startswith("text/html")

    def test_contains_swagger_bootstrap(self, client):
        body = client.get("/api/docs").get_data(as_text=True)

        # Sayfa Swagger UI'ı kuracak temel işaretleri içermeli.
        assert "swagger-ui" in body
        assert "TOPRAK Tarım Platformu" in body
        # Spec URL'i doğru endpoint'i gösterir.
        assert "/api/docs/openapi.json" in body

    def test_trailing_slash_also_serves(self, client):
        # Blueprint url_prefix + route("") → hem /api/docs hem /api/docs/ çalışır.
        resp = client.get("/api/docs/")
        assert resp.status_code == 200
        assert "swagger-ui" in resp.get_data(as_text=True)


class TestOpenApiSpec:
    """GET /api/docs/openapi.json — OpenAPI 3.0 spec."""

    def test_returns_valid_json(self, client):
        resp = client.get("/api/docs/openapi.json")

        assert resp.status_code == 200
        assert resp.content_type.startswith("application/json")
        spec = resp.get_json()
        assert spec["openapi"] == "3.0.3"

    def test_info_block(self, client):
        spec = client.get("/api/docs/openapi.json").get_json()

        info = spec["info"]
        assert info["title"] == "TOPRAK Tarım Platformu API"
        assert info["version"] == "1.0.0"
        assert "email" in info["contact"]

    def test_security_schemes(self, client):
        spec = client.get("/api/docs/openapi.json").get_json()

        schemes = spec["components"]["securitySchemes"]
        assert schemes["bearerAuth"]["scheme"] == "bearer"
        assert schemes["bearerAuth"]["bearerFormat"] == "JWT"
        # cookieAuth apiKey türünde ve cookie'de.
        assert schemes["cookieAuth"]["type"] == "apiKey"
        assert schemes["cookieAuth"]["in"] == "cookie"
        assert schemes["cookieAuth"]["name"] == "token"

    def test_servers_present(self, client):
        spec = client.get("/api/docs/openapi.json").get_json()
        assert spec["servers"] == [{"url": "/", "description": "Mevcut sunucu"}]


class TestGetPaths:
    """_get_paths — route haritası üretimi (dallar)."""

    def test_paths_dict_is_populated(self, client):
        spec = client.get("/api/docs/openapi.json").get_json()
        paths = spec["paths"]

        # Uygulama kayıtlı route'ları tarar; boş olamaz.
        assert isinstance(paths, dict)
        assert len(paths) > 0

    def test_known_endpoint_present_with_methods(self, client):
        paths = client.get("/api/docs/openapi.json").get_json()["paths"]

        # Kayıtlı bir endpoint (docs'un kendisi de olabilir) ve metotları.
        assert "/api/docs/openapi.json" in paths
        methods = paths["/api/docs/openapi.json"]
        assert "get" in methods

    def test_static_endpoint_excluded(self, client, app):
        # `_get_paths` yalnız `rule.endpoint == "static"` olanı atlar (Flask'ın
        # yerleşik static route'u). Endpoint adı 'static' olan hiçbir path
        # listelenmez. (Adında 'static' geçen ama farklı endpoint'e ait
        # route'lar — örn. /flasgger_static/... — listede kalır; bu doğru.)
        with app.test_request_context():
            from flask import current_app as cur

            static_rules = [
                str(r.rule) for r in cur.url_map.iter_rules() if r.endpoint == "static"
            ]

        paths = client.get("/api/docs/openapi.json").get_json()["paths"]
        for rule in static_rules:
            assert rule not in paths

    def test_method_entries_have_summary_and_response(self, client):
        paths = client.get("/api/docs/openapi.json").get_json()["paths"]

        sample_path = "/api/docs/openapi.json"
        entry = paths[sample_path]["get"]
        assert "summary" in entry
        assert "responses" in entry
        assert "200" in entry["responses"]
