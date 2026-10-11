"""Kapsam bosluklari: kimlik dogrulama servisi (lockout, refresh, 2FA, e-posta)."""

import sys
from datetime import datetime
from datetime import timedelta
from unittest.mock import MagicMock
from unittest.mock import patch

import jwt as pyjwt
from bson import ObjectId

from app.authentication.service import AuthenticationService

# --------------------------------------------------------------- helpers


def test_auth_email_from_contact():
    assert AuthenticationService._email_from_contact("") == ""
    assert AuthenticationService._email_from_contact("a@b.com") == "a@b.com"
    assert (
        AuthenticationService._email_from_contact("+90 555 111 22 33")
        == "905551112233@phone.local"
    )
    assert AuthenticationService._email_from_contact("yok") == ""


def test_auth_qr_data_uri_without_qrcode():
    with patch.dict(sys.modules, {"qrcode": None}):
        assert AuthenticationService._qr_data_uri("otpauth://x") == ""


# ----------------------------------------------------------------- login


@patch("app.authentication.service.db")
@patch("app.authentication.service.AuditLogger")
def test_auth_login_lockout_paths(mock_audit, mock_db):
    service = AuthenticationService()
    now = datetime.utcnow()

    locked = {"a@b.com": {"locked_until": now + timedelta(seconds=60)}}
    body, status = service.login({"email": "A@B.com"}, "1.2.3.4", {}, {}, locked)
    assert status == 429
    assert "kilitlen" in body["error"]
    assert mock_audit.log.called

    expired = {"a@b.com": {"locked_until": now - timedelta(seconds=60)}}
    failed = {"a@b.com": [now - timedelta(days=1)]}
    mock_db.users.find_one.return_value = None
    body, status = service.login(
        {"email": "a@b.com", "password": "yanlis"}, "1.2.3.4", {}, failed, expired
    )
    assert status == 401
    assert "a@b.com" not in expired
    # Bayat deneme budandi, yalnizca yeni basarisiz deneme kaldi
    assert len(failed["a@b.com"]) == 1


# --------------------------------------------------------------- refresh


@patch("app.authentication.service.db")
@patch("app.authentication.service.decode_token_strict")
def test_auth_refresh_paths(mock_decode, mock_db):
    service = AuthenticationService()
    assert service.refresh(None, {})[1] == 400

    mock_decode.side_effect = pyjwt.ExpiredSignatureError()
    assert service.refresh("tok", {})[1] == 401

    mock_decode.side_effect = pyjwt.InvalidTokenError()
    assert service.refresh("tok", {})[1] == 401

    mock_decode.side_effect = None
    mock_decode.return_value = {
        "type": "refresh",
        "user_id": str(ObjectId()),
        "jti": "j1",
    }
    with patch("app.authentication.service.is_token_revoked", return_value=False):
        mock_db.users.find_one.return_value = None
        assert service.refresh("tok", {})[1] == 404


# -------------------------------------------------------- forgot password


@patch("app.authentication.service.db")
def test_auth_forgot_password_paths(mock_db):
    service = AuthenticationService()
    assert service.forgot_password({}, {}, MagicMock())[1] == 400

    mock_db.users.find_one.return_value = {"_id": ObjectId()}
    body, status = service.forgot_password(
        {"contact": "+90 555 111 22 33"}, {}, MagicMock()
    )
    assert status == 200


# ------------------------------------------------------ e-mail verification


@patch("app.authentication.service.db")
def test_auth_verify_email_paths(mock_db):
    service = AuthenticationService()
    assert service.verify_email(None)[1] == 400

    mock_db.email_tokens.find_one.return_value = None
    assert service.verify_email("tok")[1] == 400

    mock_db.email_tokens.find_one.return_value = {
        "_id": ObjectId(),
        "user_id": str(ObjectId()),
        "expires_at": datetime.utcnow() - timedelta(hours=1),
    }
    assert service.verify_email("tok")[1] == 400

    mock_db.email_tokens.find_one.return_value = {
        "_id": ObjectId(),
        "user_id": str(ObjectId()),
        "expires_at": datetime.utcnow() + timedelta(hours=1),
    }
    assert service.verify_email("tok")[1] == 200
    assert mock_db.email_tokens.delete_one.called


@patch("app.authentication.service.db")
def test_auth_issue_and_resend_verification(mock_db):
    service = AuthenticationService()
    user = {"_id": ObjectId(), "email": "a@b.com", "name": "Ali"}

    with patch(
        "app.email_templates.send_email_verification",
        side_effect=AttributeError("smtp yok"),
    ):
        token = service.issue_email_verification(user, {}, MagicMock())
    assert token
    assert mock_db.email_tokens.insert_one.called

    mock_db.users.find_one.return_value = {**user, "email_verified": False}
    with patch("app.email_templates.send_email_in_background") as bg:
        assert (
            service.resend_verification({"email": "a@b.com"}, {}, MagicMock())[1] == 200
        )
        assert bg.called

    mock_db.users.find_one.return_value = None
    assert service.resend_verification({}, {}, MagicMock())[1] == 200


# ------------------------------------------------------------------- 2FA


@patch("app.authentication.service.db")
def test_auth_twofa_paths(mock_db):
    service = AuthenticationService()
    user = {"_id": ObjectId(), "email": "a@b.com"}

    assert service.twofa_status(user)[0]["twofa_enabled"] is False
    assert service.twofa_setup({**user, "twofa_enabled": True})[1] == 400

    with (
        patch(
            "app.authentication.service.two_factor.generate_secret",
            return_value="SECRET",
        ),
        patch(
            "app.authentication.service.two_factor.provisioning_uri",
            return_value="otpauth://x",
        ),
    ):
        body, status = service.twofa_setup(user)
    assert status == 200
    assert body["secret"] == "SECRET"

    assert service.twofa_enable({**user, "twofa_enabled": True}, {})[1] == 400
    assert service.twofa_enable(user, {})[1] == 400

    pending = {**user, "pending_2fa_secret": "SECRET"}
    with patch("app.authentication.service.two_factor.verify_code", return_value=False):
        assert service.twofa_enable(pending, {"code": "000000"})[1] == 401

    with (
        patch("app.authentication.service.two_factor.verify_code", return_value=True),
        patch(
            "app.authentication.service.two_factor.generate_recovery_codes",
            return_value=(["a"], ["h"]),
        ),
    ):
        body, status = service.twofa_enable(pending, {"code": "123456"})
    assert status == 200
    assert body["recovery_codes"] == ["a"]

    assert service.twofa_disable(user, {})[1] == 400
    enabled = {**user, "twofa_enabled": True, "twofa_secret": "SECRET"}
    with patch("app.authentication.service.two_factor.verify_code", return_value=False):
        assert service.twofa_disable(enabled, {"code": "x"})[1] == 401

    with (
        patch("app.authentication.service.two_factor.verify_code", return_value=False),
        patch(
            "app.authentication.service.two_factor.consume_recovery_code",
            return_value=True,
        ),
    ):
        assert service.twofa_disable(enabled, {"recovery_code": "rec"})[1] == 200
