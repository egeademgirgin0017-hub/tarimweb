"""Refresh token ve oturum akışı testleri."""
from tests.conftest import register_user, auth_headers


def _login(client):
    register_user(client)
    return client.post(
        "/api/authentication/login",
        json={"email": "test@ciftci.com", "password": "12345678"},
    )


def test_login_returns_refresh_token(client):
    """Login artık access + refresh token ikilisi döndürür."""
    resp = _login(client)
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["token"]
    assert body["refresh_token"]
    assert body["refresh_token"] != body["token"]


def test_refresh_token_rejected_as_access(client):
    """Refresh token API erişimi için kullanılamaz (yetki ayrımı)."""
    refresh = _login(client).get_json()["refresh_token"]
    resp = client.get("/api/users/me", headers=auth_headers(refresh))
    assert resp.status_code == 401


def test_refresh_flow(client):
    """Refresh token ile yeni access token alınır ve çalışır."""
    refresh = _login(client).get_json()["refresh_token"]

    resp = client.post("/api/authentication/refresh", json={"refresh_token": refresh})
    assert resp.status_code == 200

    new_access = resp.get_json()["token"]
    assert resp.get_json()["refresh_token"]  # rotation: yeni refresh de gelir

    me = client.get("/api/users/me", headers=auth_headers(new_access))
    assert me.status_code == 200


def test_refresh_requires_token(client):
    """refresh_token olmadan istek reddedilir."""
    resp = client.post("/api/authentication/refresh", json={})
    assert resp.status_code == 400


def test_access_token_rejected_as_refresh(client):
    """Access token, refresh ucunda kabul edilmez."""
    access = _login(client).get_json()["token"]
    resp = client.post("/api/authentication/refresh", json={"refresh_token": access})
    assert resp.status_code == 401


def test_logout_clears_both_cookies(client):
    """Logout access ve refresh cookie'lerini birlikte temizler."""
    _login(client)
    resp = client.post("/api/authentication/logout")
    assert resp.status_code == 200
    set_cookies = resp.headers.getlist("Set-Cookie")
    assert any("refresh_token=" in c for c in set_cookies), set_cookies
