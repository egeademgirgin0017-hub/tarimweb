"""Notification endpoints must use the authenticated identity (g.current_user).

Regression guard for Round 10.4: ``app/api/notification_send.py`` used to read
``request.user`` (never set by Flask) and crashed with 500. Identity must come
only from the validated JWT, never from the JSON body/query.
"""

import app.api.notification_send as ns
from app.database import db
from tests.conftest import auth_headers
from tests.conftest import login_and_token
from tests.conftest import register_and_login
from tests.conftest import register_and_login_email

EMAIL_URL = "/api/notifications/send-email"
SMS_URL = "/api/notifications/send-sms"


def _sent(monkeypatch):
    calls = []

    def fake_send_email(to, template, context, locale):
        calls.append(("email", to, template, context, locale))
        return {"success": True, "channel": "email"}

    def fake_send_sms(to, template, context, locale):
        calls.append(("sms", to, template, context, locale))
        return {"success": True, "channel": "sms"}

    monkeypatch.setattr(ns, "send_email", fake_send_email)
    monkeypatch.setattr(ns, "send_sms", fake_send_sms)
    return calls


def _make_admin(email):
    db.users.update_one(
        {"email": email}, {"$set": {"is_admin": True, "role": "admin"}}
    )


def test_send_email_requires_authentication(client):
    response = client.post(EMAIL_URL, json={"to": "a@b.com", "template": "x"})
    assert response.status_code == 401


def test_send_sms_requires_authentication(client):
    response = client.post(SMS_URL, json={"to": "+905551112233", "template": "x"})
    assert response.status_code == 401


def test_normal_user_sends_to_own_address(client, monkeypatch):
    calls = _sent(monkeypatch)
    token, email = register_and_login_email(client)
    response = client.post(
        EMAIL_URL,
        json={"to": email, "template": "soil_moisture_low", "context": {}},
        headers=auth_headers(token),
    )
    assert response.status_code == 200
    assert calls == [("email", email, "soil_moisture_low", {}, "tr")]


def test_normal_user_cannot_send_to_other_address(client, monkeypatch):
    _sent(monkeypatch)
    token = register_and_login(client)
    response = client.post(
        EMAIL_URL,
        json={"to": "someone-else@example.com", "template": "soil_moisture_low"},
        headers=auth_headers(token),
    )
    assert response.status_code == 403


def test_admin_can_send_to_other_address(client, monkeypatch):
    calls = _sent(monkeypatch)
    token, email = register_and_login_email(client)
    _make_admin(email)
    token = login_and_token(client, email=email)
    response = client.post(
        EMAIL_URL,
        json={"to": "field-worker@example.com", "template": "soil_moisture_low"},
        headers=auth_headers(token),
    )
    assert response.status_code == 200
    assert calls[0][1] == "field-worker@example.com"


def test_body_identity_fields_cannot_spoof_sender(client, monkeypatch):
    _sent(monkeypatch)
    token = register_and_login(client)
    response = client.post(
        EMAIL_URL,
        json={
            "to": "target@example.com",
            "template": "soil_moisture_low",
            "user_id": "000000000000000000000000",
            "email": "target@example.com",
            "is_admin": True,
            "role": "admin",
        },
        headers=auth_headers(token),
    )
    assert response.status_code == 403


def test_normal_user_sms_without_phone_is_forbidden(client, monkeypatch):
    _sent(monkeypatch)
    token = register_and_login(client)
    response = client.post(
        SMS_URL,
        json={"to": "+905551112233", "template": "soil_moisture_low"},
        headers=auth_headers(token),
    )
    assert response.status_code == 403


def test_normal_user_sms_to_own_phone_allowed(client, monkeypatch):
    calls = _sent(monkeypatch)
    token, email = register_and_login_email(client)
    db.users.update_one({"email": email}, {"$set": {"phone": "+905551112233"}})
    token = login_and_token(client, email=email)
    response = client.post(
        SMS_URL,
        json={"to": "+905551112233", "template": "soil_moisture_low"},
        headers=auth_headers(token),
    )
    assert response.status_code == 200
    assert calls[0][0] == "sms"


def test_normal_user_sms_to_other_phone_forbidden(client, monkeypatch):
    _sent(monkeypatch)
    token, email = register_and_login_email(client)
    db.users.update_one({"email": email}, {"$set": {"phone": "+905551112233"}})
    token = login_and_token(client, email=email)
    response = client.post(
        SMS_URL,
        json={"to": "+905559998877", "template": "soil_moisture_low"},
        headers=auth_headers(token),
    )
    assert response.status_code == 403


def test_send_failure_does_not_leak_exception_text(client, monkeypatch):
    token, email = register_and_login_email(client)

    def boom(*_a, **_kw):
        raise ConnectionError("smtp://user:secret@mail.example.com refused")

    monkeypatch.setattr(ns, "send_email", boom)
    response = client.post(
        EMAIL_URL,
        json={"to": email, "template": "soil_moisture_low"},
        headers=auth_headers(token),
    )
    assert response.status_code == 500
    body = response.get_json()
    assert "secret" not in body["error"].lower()
    assert "smtp://" not in body["error"].lower()
