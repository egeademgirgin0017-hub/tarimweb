"""Tests for app/schemas/response.py - API response standardization."""

import pytest

from app.schemas.response import error_response
from app.schemas.response import paginated_response
from app.schemas.response import success_response


@pytest.fixture(autouse=True)
def _app_ctx(app):
    """jsonify() app context gerektirir; tüm testler için otomatik sağla."""
    with app.app_context():
        yield


class TestSuccessResponse:
    """Tests for success_response helper."""

    def test_basic_success(self):
        """Basic success response should have correct structure."""
        resp, status = success_response()
        assert status == 200
        assert resp.json["success"] is True
        assert resp.json["message"] == "İşlem başarılı"
        assert resp.json["data"] is None

    def test_success_with_data(self):
        """Success response with data."""
        data = {"id": 1, "name": "test"}
        resp, status = success_response(data=data)
        assert status == 200
        assert resp.json["data"] == data

    def test_success_with_custom_message(self):
        """Success with custom message."""
        resp, status = success_response(message="Kaydedildi")
        assert resp.json["message"] == "Kaydedildi"

    def test_success_with_custom_status(self):
        """Ozel durum kodu govdeyi de dogru sekilde etiketlemeli."""
        resp, status = success_response(status_code=201)
        assert status == 201
        body = resp.get_json()
        assert body["success"] is True, body
        assert "data" in body, body

    def test_success_with_meta(self):
        """Success response with meta."""
        meta = {"total": 10, "page": 1}
        resp, status = success_response(meta=meta)
        assert resp.json["meta"] == meta

    def test_success_all_params(self):
        """All parameters together."""
        resp, status = success_response(
            data={"id": 1},
            message="Created",
            status_code=201,
            meta={"total": 1},
        )
        assert status == 201
        assert resp.json["data"] == {"id": 1}
        assert resp.json["message"] == "Created"
        assert resp.json["meta"] == {"total": 1}


class TestErrorResponse:
    """Tests for error_response helper."""

    def test_basic_error(self):
        """Basic error response."""
        resp, status = error_response()
        assert status == 400
        assert resp.json["success"] is False
        assert resp.json["message"] == "Bir hata oluştu"

    def test_error_with_custom_message(self):
        """Error with custom message."""
        resp, status = error_response("Geçersiz veri", 422)
        assert status == 422
        assert resp.json["message"] == "Geçersiz veri"

    def test_error_with_errors(self):
        """Error with detailed errors list."""
        errors = ["field1 required", "field2 invalid"]
        resp, status = error_response("Validation failed", 400, errors)
        assert resp.json["errors"] == errors

    def test_error_not_found(self):
        """404 error."""
        resp, status = error_response("Bulunamadı", 404)
        assert status == 404

    def test_error_unauthorized(self):
        """401 error."""
        resp, status = error_response("Yetkisiz", 401)
        assert status == 401

    def test_error_no_errors(self):
        """Error without errors list should not include errors key."""
        resp, status = error_response("Bad request", 400)
        assert "errors" not in resp.json


class TestPaginatedResponse:
    """Tests for paginated_response helper."""

    def test_basic_pagination(self):
        """Basic paginated response."""
        items = [{"id": 1}, {"id": 2}, {"id": 3}]
        resp, status = paginated_response(items, total=10, page=1, per_page=5)
        assert status == 200
        assert resp.json["success"] is True
        assert resp.json["data"] == items
        assert resp.json["meta"]["total"] == 10
        assert resp.json["meta"]["page"] == 1
        assert resp.json["meta"]["per_page"] == 5
        assert resp.json["meta"]["total_pages"] == 2

    def test_pagination_last_page(self):
        """Last page of paginated response."""
        items = [{"id": 9}, {"id": 10}]
        resp, status = paginated_response(items, total=10, page=2, per_page=5)
        assert resp.json["meta"]["page"] == 2

    def test_pagination_single_page(self):
        """Single page result."""
        items = [{"id": 1}]
        resp, status = paginated_response(items, total=1, page=1, per_page=10)
        assert resp.json["meta"]["total_pages"] == 1

    def test_pagination_custom_message(self):
        """Custom message in paginated response."""
        resp, status = paginated_response(
            [], total=0, page=1, per_page=10, message="Veri yok"
        )
        assert resp.json["message"] == "Veri yok"
        assert resp.json["data"] == []

    def test_pagination_total_pages_calculation(self):
        """Total pages calculation edge cases."""
        # 10 items, 3 per page -> 4 pages
        resp, _ = paginated_response([], total=10, page=1, per_page=3)
        assert resp.json["meta"]["total_pages"] == 4

        # 0 items, 5 per page -> 0 pages
        resp, _ = paginated_response([], total=0, page=1, per_page=5)
        assert resp.json["meta"]["total_pages"] == 0
