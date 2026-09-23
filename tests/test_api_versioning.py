"""Tests for app/api/versioning.py - API versioning logic."""

from flask import Flask

from app.api.versioning import APIVersion
from app.api.versioning import version_response


class TestAPIVersionDetection:
    """Tests for APIVersion.get_version()."""

    def test_default_version(self):
        """Default version should be v1 when no version info provided."""
        app = Flask(__name__)
        with app.test_request_context("/", headers={}, query_string={}):
            version = APIVersion.get_version()
            assert version == "v1"

    def test_version_from_header(self):
        """Version should be read from X-API-Version header."""
        app = Flask(__name__)
        with app.test_request_context("/", headers={"X-API-Version": "v2"}):
            version = APIVersion.get_version()
            assert version == "v2"

    def test_version_from_query_param(self):
        """Version should be read from api_version query param."""
        app = Flask(__name__)
        with app.test_request_context(
            "/", query_string={"api_version": "v2"}, headers={}
        ):
            version = APIVersion.get_version()
            assert version == "v2"

    def test_version_from_path(self):
        """Version should be read from URL path prefix."""
        app = Flask(__name__)
        with app.test_request_context("/api/v2/users", headers={}, query_string={}):
            version = APIVersion.get_version()
            assert version == "v2"

    def test_unsupported_version_falls_back(self):
        """Unsupported version should fall back to default."""
        app = Flask(__name__)
        with app.test_request_context(
            "/", headers={"X-API-Version": "v3"}, query_string={}
        ):
            version = APIVersion.get_version()
            assert version == "v1"

    def test_header_takes_precedence_over_path(self):
        """X-API-Version header takes precedence over path."""
        app = Flask(__name__)
        with app.test_request_context("/api/v2/data", headers={"X-API-Version": "v2"}):
            version = APIVersion.get_version()
            assert version == "v2"

    def test_header_tallback_to_query(self):
        """When header empty, query param should be used."""
        app = Flask(__name__)
        with app.test_request_context(
            "/", headers={"X-API-Version": ""}, query_string={"api_version": "v2"}
        ):
            version = APIVersion.get_version()
            assert version == "v2"

    def test_case_insensitive_header(self):
        """Version should be case-insensitive."""
        app = Flask(__name__)
        with app.test_request_context("/", headers={"X-API-Version": "V2"}):
            version = APIVersion.get_version()
            assert version == "v2"


class TestVersionDecorator:
    """Tests for APIVersion.versioned decorator."""

    def test_versioned_attaches_v1(self):
        """Decorator should set api_version on request."""
        app = Flask(__name__)

        @app.route("/api/v1/test")
        @APIVersion.versioned
        def view():
            from flask import request

            return {"version": request.api_version}

        with app.test_client() as client:
            response = client.get("/api/v1/test")
            assert response.json["version"] == "v1"

    def test_versioned_attaches_v2(self):
        """Decorator should set v2 metadata attributes when v2."""
        app = Flask(__name__)

        @app.route("/api/data")
        @APIVersion.versioned
        def view():
            from flask import request

            return {
                "version": request.api_version,
                "metadata": hasattr(request, "include_metadata"),
                "stats": hasattr(request, "include_statistics"),
            }

        with app.test_client() as client:
            response = client.get("/api/data", headers={"X-API-Version": "v2"})
            data = response.json
            assert data["version"] == "v2"
            assert data["metadata"] is True
            assert data["stats"] is True

    def test_versioned_v1_no_extra_attrs(self):
        """v1 should NOT set include_metadata/include_statistics."""
        app = Flask(__name__)

        @app.route("/api/data")
        @APIVersion.versioned
        def view():
            from flask import request

            return {
                "version": request.api_version,
                "has_metadata": hasattr(request, "include_metadata"),
            }

        with app.test_client() as client:
            response = client.get("/api/data")
            data = response.json
            assert data["version"] == "v1"
            assert data["has_metadata"] is False


class TestVersionResponse:
    """Tests for version_response helper."""

    def test_v1_returns_raw_data(self):
        """v1 should return data as-is."""
        app = Flask(__name__)
        with app.test_request_context("/", headers={}, query_string={}):
            data = {"key": "value"}
            result = version_response(data)
            assert result == data

    def test_v2_wraps_data_with_meta(self):
        """v2 should wrap data with metadata."""
        app = Flask(__name__)
        with app.test_request_context(
            "/", headers={"X-API-Version": "v2"}, query_string={}
        ):
            data = {"key": "value"}
            result = version_response(data)
            assert isinstance(result, dict)
            assert "data" in result
            assert "meta" in result
            assert result["data"] == data
            assert result["meta"]["api_version"] == "v2"
            assert "timestamp" in result["meta"]

    def test_v2_includes_request_id(self):
        """v2 should include X-Request-ID if present."""
        app = Flask(__name__)
        with app.test_request_context(
            "/", headers={"X-API-Version": "v2", "X-Request-ID": "req-123"}
        ):
            result = version_response({"a": 1})
            assert result["meta"]["request_id"] == "req-123"

    def test_v2_includes_query_stats(self):
        """v2 should include query_stats if on request."""
        app = Flask(__name__)
        with app.test_request_context("/", headers={"X-API-Version": "v2"}):
            from flask import request

            request.query_stats = {"rows": 42}
            result = version_response({"a": 1})
            assert result["meta"]["query_stats"] == {"rows": 42}

    def test_v2_non_dict_data(self):
        """v2 with non-dict data should return as-is."""
        app = Flask(__name__)
        with app.test_request_context("/", headers={"X-API-Version": "v2"}):
            result = version_response(["list", "data"])
            assert result == ["list", "data"]

    def test_v2_explicit_version(self):
        """Explicit version param should override detection."""
        app = Flask(__name__)
        with app.test_request_context("/", headers={}, query_string={}):
            # Force v2
            result = version_response({"a": 1}, version="v2")
            assert "meta" in result
            assert result["meta"]["api_version"] == "v2"

    def test_v1_explicit_version(self):
        """Explicit v1 should return raw data even if header says v2."""
        app = Flask(__name__)
        with app.test_request_context("/", headers={"X-API-Version": "v2"}):
            result = version_response({"a": 1}, version="v1")
            assert result == {"a": 1}

    def test_supported_versions(self):
        """APIVersion should define expected supported versions."""
        assert APIVersion.SUPPORTED_VERSIONS == ["v1", "v2"]
        assert APIVersion.DEFAULT_VERSION == "v1"
