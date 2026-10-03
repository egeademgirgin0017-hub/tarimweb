"""Refresh token ve oturum akışı testleri."""

from tests.conftest import auth_headers
from tests.conftest import register_user
from tests.conftest import uuid_suffix


def _login(client):
    """Kayıt + giriş; ikisi aynı benzersiz kullanıcıya bağlı olmalı.

    Sabit `test@ciftci.com` kullanılırsa ikinci testte E11000 (duplicate
    key) alınır ve giriş 401 döner.
    """
    email = f"refresh_{uuid_suffix()}@ciftci.com"
    register_user(client, email=email)
    return client.post(
        "/api/authentication/login",
        json={"email": email, "password": "12345678"},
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


def test_logout_revokes_refresh_token(client):
    """Logout sonrası refresh token sunucu tarafında geçersiz olur."""
    refresh = _login(client).get_json()["refresh_token"]

    out = client.post("/api/authentication/logout", json={"refresh_token": refresh})
    assert out.status_code == 200

    again = client.post("/api/authentication/refresh", json={"refresh_token": refresh})
    assert again.status_code == 401
    assert "iptal" in again.get_json()["error"].lower()


def test_refresh_rotation_blocks_reuse(client):
    """Kullanılan (rotate edilmiş) refresh token tekrar kullanılamaz."""
    refresh = _login(client).get_json()["refresh_token"]

    first = client.post("/api/authentication/refresh", json={"refresh_token": refresh})
    assert first.status_code == 200

    reuse = client.post("/api/authentication/refresh", json={"refresh_token": refresh})
    assert reuse.status_code == 401


def test_refreshed_token_works_after_rotation(client):
    """Rotation sonrası verilen yeni refresh token geçerlidir."""
    refresh = _login(client).get_json()["refresh_token"]
    new_refresh = client.post(
        "/api/authentication/refresh", json={"refresh_token": refresh}
    ).get_json()["refresh_token"]

    second = client.post(
        "/api/authentication/refresh", json={"refresh_token": new_refresh}
    )
    assert second.status_code == 200
    assert second.get_json()["token"]


def test_forgot_password_returns_code_in_testing(client):
    """Testing modunda kod yanıtta döner (SMTP'siz ortam için)."""
    register_user(client, email="reset@test.com")
    resp = client.post("/api/authentication/forgot", json={"email": "reset@test.com"})
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["reset_code"]
    assert len(body["reset_code"]) == 6


def test_forgot_password_unknown_email_404(client):
    # User enumeration engeli: bilinmeyen e-posta da 200 döner, kod sızmaz.
    resp = client.post("/api/authentication/forgot", json={"email": "yok@test.com"})
    assert resp.status_code == 200
    assert "reset_code" not in resp.get_json()


def test_reset_password_full_flow(client):
    """Kod ile şifre sıfırlama çalışır ve yeni şifreyle giriş yapılabilir."""
    register_user(client, email="reset2@test.com")
    code = client.post(
        "/api/authentication/forgot", json={"email": "reset2@test.com"}
    ).get_json()["reset_code"]

    resp = client.post(
        "/api/authentication/reset",
        json={
            "email": "reset2@test.com",
            "code": code,
            "password": "yenisifre123",
        },
    )
    assert resp.status_code == 200

    login = client.post(
        "/api/authentication/login",
        json={"email": "reset2@test.com", "password": "yenisifre123"},
    )
    assert login.status_code == 200


def test_reset_password_wrong_code_rejected(client):
    register_user(client, email="reset3@test.com")
    client.post("/api/authentication/forgot", json={"email": "reset3@test.com"})

    resp = client.post(
        "/api/authentication/reset",
        json={
            "email": "reset3@test.com",
            "code": "000000",
            "password": "yenisifre123",
        },
    )
    assert resp.status_code == 400


def test_reset_password_code_single_use(client):
    """Kod tek kullanımlıktır; ikinci kullanım reddedilir."""
    register_user(client, email="reset4@test.com")
    code = client.post(
        "/api/authentication/forgot", json={"email": "reset4@test.com"}
    ).get_json()["reset_code"]

    first = client.post(
        "/api/authentication/reset",
        json={
            "email": "reset4@test.com",
            "code": code,
            "password": "sifre12345",
        },
    )
    assert first.status_code == 200

    second = client.post(
        "/api/authentication/reset",
        json={
            "email": "reset4@test.com",
            "code": code,
            "password": "sifre67890",
        },
    )
    assert second.status_code == 400


def test_reset_password_short_password_rejected(client):
    register_user(client, email="reset5@test.com")
    code = client.post(
        "/api/authentication/forgot", json={"email": "reset5@test.com"}
    ).get_json()["reset_code"]

    resp = client.post(
        "/api/authentication/reset",
        json={
            "email": "reset5@test.com",
            "code": code,
            "password": "123",
        },
    )
    assert resp.status_code == 400
    assert "8 karakter" in resp.get_json()["error"]
