"""Kullanıcı ve kimlik doğrulama uçlarının testleri."""

import io

from conftest import auth_headers
from conftest import register_and_login
from conftest import register_user


def test_health_check(client):
    resp = client.get("/health")
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["status"] in ("healthy", "degraded", "critical")
    assert body["mongo"]["status"] == "healthy"
    assert "redis" in body
    assert body["websocket"] is True


def test_index_redirects_to_login_page(client):
    resp = client.get("/")
    assert resp.status_code == 200
    assert b"TOPRAK" in resp.data or b"toprak" in resp.data.lower()


def test_register_validation(client):
    """Kısa şifre ve geçersiz e-posta reddedilmeli.

    9.52: eskiden yalnız `status_code == 400` deniyordu — 400'ün gövdesi
    boş olsa da yeşildi. Artık **hangi alanın** reddedildiğini ve
    kullanıcının gerçekten oluşmadığını da doğruluyoruz.
    """
    # 7 karakterlik şifre → 400
    resp = client.post(
        "/api/users/register",
        json={
            "name": "Ali",
            "email": "kisa@sifre.com",
            "password": "1234567",
        },
    )
    assert resp.status_code == 400
    kisa_sifre_govde = resp.get_json()
    assert kisa_sifre_govde.get("success") is False, kisa_sifre_govde
    assert "password" in kisa_sifre_govde.get(
        "messages", {}
    ), f"hata şifre alanını işaret etmiyor: {kisa_sifre_govde}"
    assert "8-128" in " ".join(
        kisa_sifre_govde["messages"]["password"]
    ), f"hata beklenen uzunluğu söylemiyor: {kisa_sifre_govde['messages']}"

    # Geçersiz e-posta → 400
    resp = client.post(
        "/api/users/register",
        json={
            "name": "Ali",
            "email": "gecersiz-eposta",
            "password": "12345678",
        },
    )
    assert resp.status_code == 400
    hatali_eposta_govde = resp.get_json()
    assert "email" in hatali_eposta_govde.get(
        "messages", {}
    ), f"hata e-posta alanını işaret etmiyor: {hatali_eposta_govde}"

    # Reddedilen kayıt gerçekten tabloya düşmemeli (yan etki doğrulaması)
    from app.database import db

    assert (
        db.users.count_documents(
            {"email": {"$in": ["kisa@sifre.com", "gecersiz-eposta"]}}
        )
        == 0
    ), "400 dönen kayıtlar veritabanına yazıldı — doğrulama başarısız"
    # Büyük harfli e-posta normalize edilir → aynı email ile ikinci kayıt 409
    r1 = client.post(
        "/api/users/register",
        json={
            "name": "Ali",
            "email": "Buyuk@Ciftci.COM",
            "password": "12345678",
        },
    )
    assert r1.status_code == 201
    r2 = client.post(
        "/api/users/register",
        json={
            "name": "Veli",
            "email": "buyuk@ciftci.com",
            "password": "12345678",
        },
    )
    assert r2.status_code == 409


def test_image_upload_validation(client):
    """Resim yükleme kuralları: uzantı, içerik türü ve yetki."""
    token = register_and_login(client)
    headers = auth_headers(token)

    # Geçersiz uzantı (.html) → 400 (XSS engeli)
    resp = client.post(
        "/api/images/upload",
        data={"file": (io.BytesIO(b"<h1>x</h1>"), "kotu.html")},
        headers=headers,
        content_type="multipart/form-data",
    )
    assert resp.status_code == 400

    # image/ olmayan içerik türü → 400
    resp = client.post(
        "/api/images/upload",
        data={"file": (io.BytesIO(b"txt"), "notlar.txt")},
        headers=headers,
        content_type="multipart/form-data",
    )
    assert resp.status_code == 400

    # dosya yok → 400
    resp = client.post("/api/images/upload", data={}, headers=headers)
    assert resp.status_code == 400


def test_register_and_login(client):
    # Duplicate register 409'unu dogrulayabilmek icin ayni e-posta
    # IKI KEZ kaydedilmek zorunda; o yuzden burada sabit adres verilir.
    resp = register_user(client, email="dup@test.com")
    assert resp.status_code == 201
    assert resp.get_json()["user_id"]

    # Duplicate register
    resp = register_user(client, email="dup@test.com")
    assert resp.status_code == 409

    # Wrong password
    resp = client.post(
        "/api/authentication/login",
        json={"email": "dup@test.com", "password": "wrong"},
    )
    assert resp.status_code == 401

    # Correct login
    resp = client.post(
        "/api/authentication/login",
        json={"email": "dup@test.com", "password": "12345678"},
    )
    assert resp.status_code == 200
    assert resp.get_json()["token"]


def test_login_requires_fields(client):
    resp = client.post("/api/authentication/login", json={"email": "x@y.com"})
    assert resp.status_code == 400


def test_forgot_password_and_reset(client):
    register_user(client, email="forgot@test.com")
    resp = client.post("/api/authentication/forgot", json={"email": "forgot@test.com"})
    assert resp.status_code == 200
    code = resp.get_json().get("reset_code")

    if code:
        # Yanlış kod reddedilir
        bad = client.post(
            "/api/authentication/reset",
            json={
                "email": "forgot@test.com",
                "code": "000000",
                "password": "yenisifre99",
            },
        )
        assert bad.status_code == 400

        good = client.post(
            "/api/authentication/reset",
            json={"email": "forgot@test.com", "code": code, "password": "yenisifre99"},
        )
        assert good.status_code == 200

        # Eski şifreyle giriş başarısız, yeni şifreyle başarılı
        old = client.post(
            "/api/authentication/login",
            json={"email": "forgot@test.com", "password": "12345678"},
        )
        assert old.status_code == 401
        new = client.post(
            "/api/authentication/login",
            json={"email": "forgot@test.com", "password": "yenisifre99"},
        )
        assert new.status_code == 200


def test_me_requires_auth(client):
    resp = client.get("/api/users/me")
    assert resp.status_code == 401


def test_me_and_update(client):
    from tests.conftest import auth_headers

    token = register_and_login(client)
    resp = client.get("/api/users/me", headers=auth_headers(token))
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["name"] == "Test Çiftçi"
    assert body["settings"]["alert_soil_low"] is True

    resp = client.patch(
        "/api/users/me",
        json={"name": "Yeni İsim", "settings": {"alert_soil_low": False}},
        headers=auth_headers(token),
    )
    assert resp.status_code == 200
    assert resp.get_json()["name"] == "Yeni İsim"
    assert resp.get_json()["settings"]["alert_soil_low"] is False
