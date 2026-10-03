"""Authentication and JWT token tests (gerçek API endpoint'leriyle).

9.52: Bu dosyadaki testler gerçek uçları çağırıyordu ama çoğu yalnız HTTP
kodunu denetliyordu (`assert r.status_code in [200, 401]`). Liste, HANGİ
yanıtın kabul edileceğini belirtmediği için "uç çalışmıyor ama 401 dönüyor"
durumlarını da yeşile çeviriyordu. Artık her test:
  * gerçek şemaya uygun payload gönderir,
  * HTTP kodunun yanında GÖVDEYİ de doğrular.
"""

from datetime import UTC
from datetime import datetime
from datetime import timedelta

import jwt
import pytest
from conftest import auth_headers
from conftest import register_and_login

from tests.conftest import create_test_user
from tests.conftest import register_user
from tests.conftest import uuid_suffix

AUTH_ERR = (401, 403)


def _uniq(prefix):
    return f"{prefix}_{uuid_suffix()}@ciftci.com"


class TestAuthentication:
    """Test user authentication flows."""

    def test_user_login_success(self, client):
        """Test successful user login."""
        email = _uniq("login")
        register_user(client, email=email)
        response = client.post(
            "/api/authentication/login",
            json={"email": email, "password": "12345678"},
        )
        assert response.status_code == 200
        data = response.get_json()
        assert "token" in data or "access_token" in data

    def test_user_login_invalid_email(self, client):
        """Test login with non-existent email."""
        response = client.post(
            "/api/authentication/login",
            json={"email": "nonexistent@test.com", "password": "12345678"},
        )
        assert response.status_code in [401, 404]
        assert response.get_json().get("error"), "hata mesajı dönmeli"

    def test_user_login_invalid_password(self, client):
        """Test login with wrong password."""
        email = _uniq("wrongpw")
        register_user(client, email=email)
        response = client.post(
            "/api/authentication/login",
            json={"email": email, "password": "wrongpassword"},
        )
        assert response.status_code == 401
        assert response.get_json().get("error"), "hata mesajı dönmeli"

    def test_user_logout(self, client):
        """Çıkış token'ı GERÇEKTEN iptal etmeli (kalıcılık doğrulaması).

        Yalnız 200 demek yetmez: logout sonrası aynı token ile profil alınabiliyorsa
        iptal uygulanmamış demektir.
        """
        token = register_and_login(client)
        headers = auth_headers(token)

        before = client.get("/api/authentication/me", headers=headers)
        assert before.status_code == 200, before.get_data(as_text=True)
        assert before.get_json()["id"], "profil kimliği dönmeli"

        logout = client.post("/api/authentication/logout", headers=headers)
        assert logout.status_code == 200, logout.get_data(as_text=True)
        assert logout.get_json().get("message"), "iptal mesajı dönmeli"

        after = client.get("/api/authentication/me", headers=headers)
        assert (
            after.status_code in AUTH_ERR
        ), f"iptal edilen token hâlâ geçerli: {after.status_code}"

    def test_user_registration(self, client):
        """Kayıt kullanıcı kimliği dönmeli."""
        email = _uniq("newuser")
        response = register_user(client, email=email)
        assert response.status_code == 201, response.get_data(as_text=True)
        body = response.get_json()
        assert body.get("user_id"), "kayıt kimliği boş"

    def test_user_registration_duplicate_email(self, client):
        """Aynı e-posta ikinci kez kaydedilememeli."""
        email = _uniq("existing")
        assert register_user(client, email=email).status_code == 201
        response = register_user(client, email=email)
        assert response.status_code == 409, response.get_data(as_text=True)
        assert response.get_json().get("error"), "çakışma hatası bildirilmeli"

    def test_user_registration_weak_password(self, client):
        """Test registration with weak password."""
        response = client.post(
            "/api/users/register",
            json={
                "name": "User",
                "email": _uniq("weak"),
                "password": "123",
                "city": "Konya",
            },
        )
        assert response.status_code == 400
        assert response.get_json().get("error"), "hata mesajı dönmeli"

    def test_jwt_token_validation(self, client):
        """Geçersiz token reddedilmeli ve hata mesajı dönmeli."""
        response = client.get(
            "/api/authentication/me", headers={"Authorization": "Bearer invalid_token"}
        )
        assert response.status_code == 401
        assert response.get_json().get("error"), "hata mesajı dönmeli"

    def test_jwt_token_expiration(self, client, mongodb):
        """Test expired JWT token."""
        user = create_test_user(mongodb)
        expired_token = jwt.encode(
            {
                "user_id": str(user["_id"]),
                "type": "access",
                "jti": "expired-jti",
                "exp": datetime.now(UTC) - timedelta(hours=1),
            },
            "test-secret-key-that-is-32-bytes!",
            algorithm="HS256",
        )
        response = client.get(
            "/api/authentication/me", headers=auth_headers(expired_token)
        )
        assert response.status_code == 401
        assert response.get_json().get("error"), "hata mesajı dönmeli"

    def test_password_reset_request(self, client, mongodb):
        """Sıfırlama talebi kullanıcı varlığını SIZDIRMAMALI.

        Servis "kayıtlıysa gönderildi" mesajı döner; bu, e-posta numaralandırma
        (user enumeration) saldırısına karşı kasıtlıdır ve test bunu doğrular.
        """
        user = create_test_user(mongodb)
        response = client.post(
            "/api/authentication/forgot", json={"email": user["email"]}
        )
        assert response.status_code == 200, response.get_data(as_text=True)
        assert "gönderildi" in response.get_json()["message"], response.get_json()

        # Var olmayan adres için AYNI yanıt döner
        yok = client.post(
            "/api/authentication/forgot", json={"email": "yok@boyle.bir.adres"}
        )
        assert yok.status_code == yok.status_code == 200
        assert (
            yok.get_json()["message"] == response.get_json()["message"]
        ), "olmayan/var olan kullanıcı ayrımı yapılıyor (enumeration riski)"

    def test_password_reset_with_token(self, client):
        """Eksik alanlı sıfırlama reddedilmeli, hata mesajı dönmeli."""
        response = client.post(
            "/api/authentication/reset",
            json={"token": "reset_token_here", "new_password": "newpassword123"},
        )
        # Eksik alan -> 400; geçersiz kod -> 400. İkisi de red.
        assert response.status_code in (400, 401), response.get_data(as_text=True)
        assert response.get_json().get("error"), "hata mesajı dönmeli"

        # Tam alanlar + yanlış kod da reddedilmeli
        full = client.post(
            "/api/authentication/reset",
            json={"email": "x@y.com", "code": "000000", "password": "yenisifre99"},
        )
        assert full.status_code == 400, full.get_data(as_text=True)
        assert full.get_json().get("error"), "hata mesajı dönmeli"

    def test_user_profile_access_authenticated(self, client):
        """Profil gövdesi gerçek kullanıcı verisini taşımalı."""
        token = register_and_login(client)
        response = client.get("/api/authentication/me", headers=auth_headers(token))
        assert response.status_code == 200, response.get_data(as_text=True)
        body = response.get_json()
        assert body["id"], "profil kimliği boş"
        assert body["email"], "profil e-postası boş"
        assert body["name"], "profil adı boş"

    def test_user_profile_access_unauthenticated(self, anon_client):
        """Test accessing user profile without authentication."""
        response = anon_client.get("/api/authentication/me")
        assert response.status_code == 401
        assert response.get_json().get("error"), "hata mesajı dönmeli"

    def test_refresh_token(self, client):
        """Geçersiz refresh token reddedilmeli."""
        response = client.post(
            "/api/authentication/refresh", json={"refresh_token": "invalid_token_here"}
        )
        assert response.status_code == 401, response.get_data(as_text=True)
        assert response.get_json().get("error"), "hata mesajı dönmeli"

    def test_verify_email(self, client):
        """Geçersiz doğrulama jetonu reddedilmeli."""
        response = client.get("/api/authentication/verify-email/invalid-token")
        assert response.status_code == 400, response.get_data(as_text=True)
        assert response.get_json().get("error"), "hata mesajı dönmeli"


class TestTwoFactorAuth:
    """Test 2FA flows (kurulum/etkinleştirme/devre dışı bırakma)."""

    def test_2fa_setup(self, client):
        """Kurulum gizli anahtar + otpauth URI dönmeli."""
        token = register_and_login(client)
        response = client.post(
            "/api/authentication/2fa/setup", headers=auth_headers(token)
        )
        assert response.status_code == 200, response.get_data(as_text=True)
        body = response.get_json()
        assert body["otpauth_uri"].startswith("otpauth://totp/"), body
        assert "secret=" in body["otpauth_uri"], "gizli anahtar URI'de olmalı"
        assert body.get("message"), "yönlendirme mesajı dönmeli"

    def test_2fa_enable(self, client):
        """Kurulum yapılmadan etkinleştirme reddedilmeli (hata mesajıyla)."""
        token = register_and_login(client)
        response = client.post(
            "/api/authentication/2fa/enable",
            json={"code": "123456"},
            headers=auth_headers(token),
        )
        # Önce /2fa/setup çağrılmadı -> 400 + açıklayıcı hata
        assert response.status_code == 400, response.get_data(as_text=True)
        assert "/2fa/setup" in response.get_json()["error"], response.get_json()

    def test_2fa_disable(self, client):
        """2FA etkin değilken kapatma reddedilmeli."""
        token = register_and_login(client)
        response = client.post(
            "/api/authentication/2fa/disable",
            json={"code": "123456"},
            headers=auth_headers(token),
        )
        assert response.status_code == 400, response.get_data(as_text=True)
        assert response.get_json().get("error"), "hata mesajı dönmeli"


class TestTwoFactorAuthGuard:
    """2FA uçları kimliksiz çağrıda reddedilmeli."""

    @pytest.mark.parametrize(
        "method,path",
        [
            ("post", "/api/authentication/2fa/setup"),
            ("post", "/api/authentication/2fa/enable"),
            ("post", "/api/authentication/2fa/disable"),
            ("get", "/api/authentication/2fa/status"),
        ],
    )
    def test_kimliksiz_2fa_reddedilir(self, anon_client, method, path):
        resp = getattr(anon_client, method)(path, json={})
        assert (
            resp.status_code in AUTH_ERR
        ), f"{path} kimliksiz {resp.status_code} döndü"
        assert resp.get_json().get("error"), f"{path} hata mesajı dönmüyor"
