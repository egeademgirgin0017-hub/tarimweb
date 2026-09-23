"""E-posta/bildirim tercihleri (/api/users/preferences) uçlarının testleri."""

from tests.conftest import auth_headers
from tests.conftest import login_and_token
from tests.conftest import register_user


def setup_user(client):
    register_user(client)
    return login_and_token(client)


def test_preferences_requires_auth(client):
    resp = client.get("/api/users/preferences")
    assert resp.status_code == 401


def test_preferences_defaults(client):
    token = setup_user(client)
    resp = client.get("/api/users/preferences", headers=auth_headers(token))
    assert resp.status_code == 200

    prefs = resp.get_json()["preferences"]
    # Varsayılan değerler
    assert prefs["weekly_email"] is True
    assert prefs["monthly_email"] is False
    assert prefs["email_on_alert"] is True
    assert prefs["push_notifications"] is True


def test_preferences_update(client):
    token = setup_user(client)
    headers = auth_headers(token)

    resp = client.put(
        "/api/users/preferences",
        json={
            "weekly_email": False,
            "email_on_alert": False,
        },
        headers=headers,
    )
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["preferences"]["weekly_email"] is False
    assert body["preferences"]["email_on_alert"] is False
    # Güncellenmeyen alan korunmalı
    assert body["preferences"]["push_notifications"] is True
    assert set(body["updated"]) == {"email_on_alert", "weekly_email"}

    # Kalıcılık: tekrar okunduğunda aynı olmalı
    resp = client.get("/api/users/preferences", headers=headers)
    prefs = resp.get_json()["preferences"]
    assert prefs["weekly_email"] is False
    assert prefs["email_on_alert"] is False


def test_preferences_no_valid_keys_rejected(client):
    token = setup_user(client)
    resp = client.put(
        "/api/users/preferences",
        json={"bilinmeyen_anahtar": True},
        headers=auth_headers(token),
    )
    assert resp.status_code == 400


def test_preferences_partial_merge(client):
    """İki ayrı güncelleme birbirini silmemeli (merge davranışı)."""
    token = setup_user(client)
    headers = auth_headers(token)

    client.put("/api/users/preferences", json={"weekly_email": False}, headers=headers)
    client.put(
        "/api/users/preferences", json={"irrigation_alerts": False}, headers=headers
    )

    resp = client.get("/api/users/preferences", headers=headers)
    prefs = resp.get_json()["preferences"]
    assert prefs["weekly_email"] is False
    assert prefs["irrigation_alerts"] is False
