"""Tests for app/core/errors.py - global error handling."""

from app.core.errors import register_error_handlers


class TestErrorHandlers:
    """Tests for all registered Flask error handlers."""

    def test_handler_registration(self):
        """`register_error_handlers` **gerçekten handler kaydetmeli**.

        Önce yalnız "hata vermemeli" diye çağrılıyordu — hiçbir şey
        doğrulanmıyordu. Flask handler'ları `app.error_handler_spec`
        söz dict'inde toplar.
        """
        from app import create_app

        app = create_app()
        register_error_handlers(app)

        # Doğrulanması gereken handler'lar: merkezî olarak kaydedilenler.
        # 401/403 **kasıtlı olarak** burada değil: `user_auth_required` ve
        # `_require_admin` bu yanıtları doğrudan route seviyesinde
        # `jsonify(...)` ile döner (security.py: 15 ayrı nokta). Yani
        # 401/403'ün burada olmaması eksiklik değil, tasarımdır.
        spec = app.error_handler_spec[None]
        for code in (400, 404, 405, 429, 500):
            assert code in spec, f"{code} handler'ı kaydedilmemiş"

    def test_400_bad_request(self):
        """400 error should return JSON with success=False."""
        from werkzeug.exceptions import BadRequest

        from app import create_app

        app = create_app()
        register_error_handlers(app)

        @app.route("/__bad_request_test__")
        def bad_request_test():
            raise BadRequest("geçersiz istek")

        client = app.test_client()
        response = client.get("/__bad_request_test__")
        assert response.status_code == 400
        data = response.get_json()
        assert data["success"] is False

    def test_404_not_found_json(self, client):
        """404 on API route should return JSON error."""
        response = client.get("/api/nonexistent-endpoint-404")
        assert response.status_code == 404
        data = response.get_json()
        assert data["success"] is False

    def test_404_not_found_non_api(self, client):
        """404 on non-API route should return JSON error (no template rendering in testing)."""
        response = client.get("/nonexistent-page-12345")
        assert response.status_code == 404

    def test_405_method_not_allowed(self, client):
        """405 error should return JSON error."""
        # /api/authentication/login only accepts POST
        response = client.get("/api/authentication/login")
        assert response.status_code == 405
        data = response.get_json()
        assert data["success"] is False
        assert "izin verilmiyor" in data["error"].lower()

    def test_500_internal_error(self, client):
        """500 error should return JSON error."""
        from werkzeug.exceptions import InternalServerError

        from app import create_app

        app = create_app()
        register_error_handlers(app)

        @app.route("/api/__500_test__")
        def error500():
            # TESTING=True iken ham Exception tekrar firlatilir; HTTPException
            # tabanli InternalServerError 500 handler'ina guvenle yonlendirilir.
            raise InternalServerError("Test exception")

        client = app.test_client()
        response = client.get("/api/__500_test__")
        assert response.status_code == 500
        data = response.get_json()
        assert data["success"] is False
        assert data["error"] == "Sunucu hatası"

    def test_validation_error(self, client):
        """Marshmallow ValidationError should return 400 with messages."""
        from marshmallow import ValidationError

        from app import create_app

        app = create_app()
        register_error_handlers(app)

        @app.route("/__validation_test__")
        def validation_test():
            raise ValidationError({"field": ["required"]})

        client = app.test_client()
        response = client.get("/__validation_test__")
        assert response.status_code == 400
        data = response.get_json()
        assert "messages" in data

    def test_invalid_object_id_error(self, client):
        """bson InvalidId should return 400."""
        from bson.errors import InvalidId

        from app import create_app

        app = create_app()
        register_error_handlers(app)

        @app.route("/__invalid_id_test__")
        def invalid_id_test():
            raise InvalidId("bad id")

        client = app.test_client()
        response = client.get("/__invalid_id_test__")
        assert response.status_code == 400
        data = response.get_json()
        assert data["error"] == "Geçersiz ID"

    def test_mongo_error_handler(self, client):
        """PyMongoError should return 503."""
        from pymongo.errors import PyMongoError

        from app import create_app

        app = create_app()
        register_error_handlers(app)

        @app.route("/__mongo_test__")
        def mongo_test():
            raise PyMongoError("connection failed")

        client = app.test_client()
        response = client.get("/__mongo_test__")
        assert response.status_code == 503
        data = response.get_json()
        assert data["error"] == "Veritabanı hatası"

    def test_redis_error_handler(self, client):
        """RedisError should return 503."""
        from redis.exceptions import RedisError

        from app import create_app

        app = create_app()
        register_error_handlers(app)

        @app.route("/__redis_test__")
        def redis_test():
            raise RedisError("redis down")

        client = app.test_client()
        response = client.get("/__redis_test__")
        assert response.status_code == 503
        data = response.get_json()
        assert data["error"] == "Cache hatası"

    def test_429_rate_limit(self, client):
        """429 should return JSON with retry info."""
        from werkzeug.exceptions import TooManyRequests

        from app import create_app

        app = create_app()
        register_error_handlers(app)

        @app.route("/__rate_limit_test__")
        def rate_limit_test():
            raise TooManyRequests("rate limited")

        client = app.test_client()
        response = client.get("/__rate_limit_test__")
        assert response.status_code == 429
