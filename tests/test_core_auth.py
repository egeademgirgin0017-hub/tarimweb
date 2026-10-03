"""``app/core/auth.py`` — token doğrulama ve yetkilendirme testleri.

``token_required`` / ``admin_required`` dekoratörleri, ``verify_token``,
``get_current_user`` ve ``_get_token_payload`` davranışları burada doğrulanır.
Korumalı uç olarak ``/api/excel/*`` (token_required) ve
``/api/monitoring/metrics`` (admin_required) kullanılır.
"""

import uuid
from datetime import UTC, datetime, timedelta

import jwt

from app.core.auth import (
    _get_token_payload,
    get_current_user,
    verify_token,
)
from app.database import db
from tests.conftest import auth_headers, login_and_token, register_user

PROTECTED_HEADER = "/api/excel/devices"
PROTECTED_COOKIE = "/api/excel/farms"
ADMIN_ENDPOINT = "/api/monitoring/metrics"


def _register_and_token(client, email="core-auth@ciftci.com"):
    register_user(client, email=email)
    return login_and_token(client, email=email)


def _user_doc(email="core-auth@ciftci.com"):
    return db.users.find_one({"email": email})


def _make_token(app, user_id, token_type="access", jti=None, expires_in=3600):
    """Verilen kullanıcı için imzalı JWT üret."""
    payload = {
        "user_id": str(user_id),
        "type": token_type,
        "iat": datetime.now(UTC),
        "exp": datetime.now(UTC) + timedelta(seconds=expires_in),
    }
    if jti is not None:
        payload["jti"] = jti
    return jwt.encode(payload, app.config["SECRET_KEY"], algorithm="HS256")


class TestTokenRequired:
    def test_missing_token_returns_401(self, client):
        resp = client.get(PROTECTED_HEADER)
        assert resp.status_code == 401
        assert "eksik" in resp.get_json()["error"]

    def test_non_bearer_header_is_ignored(self, client):
        resp = client.get(PROTECTED_HEADER, headers={"Authorization": "Token abc"})
        assert resp.status_code == 401

    def test_invalid_token_returns_401(self, client):
        resp = client.get(PROTECTED_HEADER, headers=auth_headers("bu-bir-token-degil"))
        assert resp.status_code == 401
        assert resp.get_json()["error"] == "Geçersiz token"

    def test_expired_token_returns_401(self, client, app):
        _register_and_token(client, "expired@ciftci.com")
        user_id = _user_doc("expired@ciftci.com")["_id"]

        expired = _make_token(app, user_id, expires_in=-5)
        resp = client.get(PROTECTED_HEADER, headers=auth_headers(expired))
        assert resp.status_code == 401
        assert resp.get_json()["error"] == "Token süresi doldu"

    def test_refresh_token_type_is_rejected(self, client, app):
        _register_and_token(client, "refresh-type@ciftci.com")
        user_id = _user_doc("refresh-type@ciftci.com")["_id"]

        refresh_token = _make_token(app, user_id, token_type="refresh")
        resp = client.get(PROTECTED_HEADER, headers=auth_headers(refresh_token))
        assert resp.status_code == 401
        assert resp.get_json()["error"] == "Geçersiz token tipi"

    def test_revoked_jti_is_rejected(self, client, app):
        _register_and_token(client, "revoked@ciftci.com")
        user_id = _user_doc("revoked@ciftci.com")["_id"]

        jti = uuid.uuid4().hex
        db.revoked_tokens.insert_one({"jti": jti})
        token = _make_token(app, user_id, jti=jti)

        resp = client.get(PROTECTED_HEADER, headers=auth_headers(token))
        assert resp.status_code == 401
        assert resp.get_json()["error"] == "Token iptal edilmiş"

    def test_unknown_user_returns_404(self, client, app):
        token = _make_token(app, "0" * 24)
        resp = client.get(PROTECTED_HEADER, headers=auth_headers(token))
        assert resp.status_code == 404
        assert resp.get_json()["error"] == "Kullanıcı bulunamadı"

    def test_cookie_token_is_accepted(self, client):
        """Login Set-Cookie bırakır; header olmadan cookie ile erişilebilmeli."""
        _register_and_token(client, "cookie@ciftci.com")

        resp = client.get(PROTECTED_COOKIE)
        assert resp.status_code == 200
        assert resp.data[:2] == b"PK"

    def test_valid_bearer_token_is_accepted(self, client):
        token = _register_and_token(client, "valid@ciftci.com")
        resp = client.get(PROTECTED_HEADER, headers=auth_headers(token))
        assert resp.status_code == 200
        assert resp.data[:2] == b"PK"

    def test_token_required_sets_current_user(self, client):
        """Korunan uc calistiginda g.current_user dolu ve GOVDE dogru olmali."""

        token = _register_and_token(client, "guser@ciftci.com")
        resp = client.get("/api/farms", headers=auth_headers(token))
        assert resp.status_code == 200, resp.get_data(as_text=True)
        body = resp.get_json()
        assert "farms" in body, body
        assert body["count"] == len(body["farms"]), body


class TestAdminRequired:
    def _admin_token(self, client, email="admin-core@ciftci.com", is_admin=True):
        token = _register_and_token(client, email)
        db.users.update_one({"email": email}, {"$set": {"is_admin": is_admin}})
        return login_and_token(client, email)

    def test_admin_endpoint_requires_token(self, client):
        resp = client.get(ADMIN_ENDPOINT)
        assert resp.status_code == 401

    def test_admin_endpoint_rejects_invalid_token(self, client):
        resp = client.get(ADMIN_ENDPOINT, headers=auth_headers("bozuk"))
        assert resp.status_code == 401

    def test_admin_endpoint_rejects_refresh_token(self, client, app):
        self._admin_token(client, "admin-refresh@ciftci.com")
        user_id = _user_doc("admin-refresh@ciftci.com")["_id"]

        token = _make_token(app, user_id, token_type="refresh")
        resp = client.get(ADMIN_ENDPOINT, headers=auth_headers(token))
        assert resp.status_code == 401
        assert resp.get_json()["error"] == "Geçersiz token tipi"

    def test_admin_endpoint_rejects_unknown_user(self, client, app):
        resp = client.get(
            ADMIN_ENDPOINT, headers=auth_headers(_make_token(app, "1" * 24))
        )
        assert resp.status_code == 404

    def test_non_admin_user_is_forbidden(self, client):
        token = self._admin_token(client, "nonadmin@ciftci.com", is_admin=False)
        resp = client.get(ADMIN_ENDPOINT, headers=auth_headers(token))
        assert resp.status_code == 403
        assert "admin yetkisi" in resp.get_json()["error"]

    def test_admin_user_is_allowed(self, client):
        token = self._admin_token(client, "realadmin@ciftci.com")
        resp = client.get(ADMIN_ENDPOINT, headers=auth_headers(token))
        assert resp.status_code == 200
        assert "application" in resp.get_json()

    def test_admin_endpoint_works_with_cookie_only(self, client):
        """Cookie ile giris detayli saglik ucunu acmali (Authorization yok)."""
        self._admin_token(client, "admincookie@ciftci.com")
        resp = client.get("/api/monitoring/health/detailed")
        assert resp.status_code == 200, resp.get_data(as_text=True)
        body = resp.get_json()
        assert body, "saglik govdesi bos"
        assert (
            "mongo" in body or "mongodb" in body
        ), f"beklenmeyen anahtarlar: {sorted(body)}"


class TestVerifyToken:
    def test_valid_token_returns_payload(self, app, client):
        _register_and_token(client, "verify@ciftci.com")
        user_id = _user_doc("verify@ciftci.com")["_id"]

        with app.test_request_context():
            payload = verify_token(_make_token(app, user_id))

        assert payload is not None
        assert payload["user_id"] == str(user_id)

    def test_invalid_token_returns_none(self, app):
        with app.test_request_context():
            assert verify_token("sacma-sacma") is None

    def test_refresh_type_returns_none(self, app, client):
        _register_and_token(client, "verify-refresh@ciftci.com")
        user_id = _user_doc("verify-refresh@ciftci.com")["_id"]

        with app.test_request_context():
            assert verify_token(_make_token(app, user_id, token_type="refresh")) is None

    def test_revoked_token_returns_none(self, app, client):
        _register_and_token(client, "verify-revoked@ciftci.com")
        user_id = _user_doc("verify-revoked@ciftci.com")["_id"]

        jti = uuid.uuid4().hex
        db.revoked_tokens.insert_one({"jti": jti})

        with app.test_request_context():
            assert verify_token(_make_token(app, user_id, jti=jti)) is None

    def test_expired_token_returns_none(self, app, client):
        _register_and_token(client, "verify-expired@ciftci.com")
        user_id = _user_doc("verify-expired@ciftci.com")["_id"]

        with app.test_request_context():
            assert verify_token(_make_token(app, user_id, expires_in=-10)) is None


class TestGetCurrentUser:
    """``get_current_user`` header/cookie çözümü ve DB doğrulaması."""

    def test_no_header_no_cookie_returns_none(self, app):
        with app.test_request_context():
            assert get_current_user() is None

    def test_bearer_header_returns_user_doc(self, app, client):
        _register_and_token(client, "current-user@ciftci.com")
        user = _user_doc("current-user@ciftci.com")

        with app.test_request_context(
            headers=auth_headers(_make_token(app, user["_id"]))
        ):
            assert get_current_user()["_id"] == user["_id"]

    def test_cookie_token_returns_user_doc(self, app, client):
        _register_and_token(client, "current-user-cookie@ciftci.com")
        user = _user_doc("current-user-cookie@ciftci.com")
        cookie_name = app.config.get("JWT_COOKIE_NAME", "token")
        token = _make_token(app, user["_id"])

        with app.test_request_context(headers={"Cookie": f"{cookie_name}={token}"}):
            assert get_current_user()["_id"] == user["_id"]

    def test_invalid_token_returns_none(self, app):
        with app.test_request_context(headers=auth_headers("sacma-sacma")):
            assert get_current_user() is None

    def test_non_bearer_scheme_is_ignored(self, app):
        with app.test_request_context(headers={"Authorization": "Basic abc123"}):
            assert get_current_user() is None


class TestGetTokenPayload:
    """``_get_token_payload`` decode + ``verify_exp`` seçeneği."""

    def test_valid_token_returns_payload(self, app, client):
        _register_and_token(client, "payload@ciftci.com")
        user_id = _user_doc("payload@ciftci.com")["_id"]

        with app.test_request_context():
            payload = _get_token_payload(_make_token(app, user_id))

        assert payload is not None
        assert payload["user_id"] == str(user_id)

    def test_invalid_token_returns_none(self, app):
        with app.test_request_context():
            assert _get_token_payload("bozuk-token") is None

    def test_expired_token_returns_none_by_default(self, app, client):
        _register_and_token(client, "payload-expired@ciftci.com")
        user_id = _user_doc("payload-expired@ciftci.com")["_id"]

        with app.test_request_context():
            assert _get_token_payload(_make_token(app, user_id, expires_in=-10)) is None

    def test_verify_exp_false_returns_expired_payload(self, app, client):
        """Süresi dolmuş token ``verify_exp=False`` ile okunabilmeli (refresh akışı)."""
        _register_and_token(client, "payload-refresh@ciftci.com")
        user_id = _user_doc("payload-refresh@ciftci.com")["_id"]

        with app.test_request_context():
            payload = _get_token_payload(
                _make_token(app, user_id, expires_in=-10), verify_exp=False
            )

        assert payload is not None
        assert payload["user_id"] == str(user_id)
