"""Kullanıcı ve kimlik doğrulama uçlarının testleri."""
from tests.conftest import register_user


def test_health_check(client):
    resp = client.get("/health")
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["status"] == "ok"
    assert body["mongo"] == "connected"


def test_index_redirects_to_login_page(client):
    resp = client.get("/")
    assert resp.status_code == 200
    assert b"TOPRAK" in resp.data or b"toprak" in resp.data.lower()


def test_register_and_login(client):
    resp = register_user(client)
    assert resp.status_code == 201
    assert resp.get_json()["user_id"]

    # Duplicate register
    resp = register_user(client)
    assert resp.status_code == 409

    # Wrong password
    resp = client.post("/api/authentication/login", json={"email": "test@ciftci.com", "password": "wrong"})
    assert resp.status_code == 401

    # Correct login
    resp = client.post("/api/authentication/login", json={"email": "test@ciftci.com", "password": "12345678"})
    assert resp.status_code == 200
    assert resp.get_json()["token"]


def test_login_requires_fields(client):
    resp = client.post("/api/authentication/login", json={"email": "x@y.com"})
    assert resp.status_code == 400


def test_forgot_password_and_reset(client):
    register_user(client)
    resp = client.post("/api/authentication/forgot", json={"email": "test@ciftci.com"})
    assert resp.status_code == 200
    code = resp.get_json().get("reset_code")

    if code:
        # Yanlış kod reddedilir
        bad = client.post("/api/authentication/reset", json={
            "email": "test@ciftci.com", "code": "000000", "password": "yenisifre99"
        })
        assert bad.status_code == 400

        good = client.post("/api/authentication/reset", json={
            "email": "test@ciftci.com", "code": code, "password": "yenisifre99"
        })
        assert good.status_code == 200

        # Eski şifreyle giriş başarısız, yeni şifreyle başarılı
        old = client.post("/api/authentication/login", json={"email": "test@ciftci.com", "password": "12345678"})
        assert old.status_code == 401
        new = client.post("/api/authentication/login", json={"email": "test@ciftci.com", "password": "yenisifre99"})
        assert new.status_code == 200


def test_me_requires_auth(client):
    resp = client.get("/api/users/me")
    assert resp.status_code == 401


def test_me_and_update(client):
    register_user(client)
    from tests.conftest import login_and_token, auth_headers
    token = login_and_token(client)
    resp = client.get("/api/users/me", headers=auth_headers(token))
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["name"] == "Test Çiftçi"
    assert body["settings"]["alert_soil_low"] is True

    resp = client.patch("/api/users/me", json={"name": "Yeni İsim", "settings": {"alert_soil_low": False}}, headers=auth_headers(token))
    assert resp.status_code == 200
    assert resp.get_json()["name"] == "Yeni İsim"
    assert resp.get_json()["settings"]["alert_soil_low"] is False