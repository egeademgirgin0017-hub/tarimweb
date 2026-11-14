"""Authentication and authorization tests."""

import pytest

from app import create_app


@pytest.fixture
def client():
    """Test client fixture with app factory."""
    app = create_app()
    app.config["TESTING"] = True

    with app.test_client() as client:
        yield client


def register_user(client, email="test@ciftci.com", password="12345678"):
    """Kullanıcı kaydeder ve yanıtı döndürür."""
    resp = client.post(
        "/api/users/register",
        json={
            "name": "Test Kullanıcı",
            "email": email,
            "password": password,
            "city": "Konya",
        },
    )
    return resp


def login_and_token(client, email="test@ciftci.com", password="12345678"):
    """Önce kaydeder, sonra giriş yapar ve JWT token döndürür."""
    register_user(client, email=email, password=password)
    resp = client.post(
        "/api/authentication/login",
        json={"email": email, "password": password},
    )
    return resp.get_json()["token"]


class TestLogin:
    """Test login functionality."""

    def test_login_post_success(self, client):
        """POST /api/authentication/login with valid credentials."""
        register_user(client)
        response = client.post(
            "/api/authentication/login",
            json={"email": "test@ciftci.com", "password": "12345678"},
        )
        assert response.status_code == 200
        data = response.get_json()
        assert "token" in data or "access_token" in data


class TestLogout:
    """Test logout functionality."""

    def test_logout_post(self, client):
        """POST /api/authentication/logout."""
        token = login_and_token(client)
        response = client.post(
            "/api/authentication/logout",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 200
        assert response.get_json()["message"]


class TestRegister:
    """Test registration functionality."""

    def test_register_post_valid(self, client):
        """POST /api/users/register with valid data."""
        response = client.post(
            "/api/users/register",
            json={
                "name": "Yeni Kullanıcı",
                "email": "newuser@example.com",
                "password": "securepass123",
                "city": "İzmir",
            },
        )
        assert response.status_code in [200, 201]
        data = response.get_json()
        assert "user_id" in data or data is not None


class TestForgotPassword:
    """Test forgot password functionality."""

    def test_forgot_password_request(self, client):
        """POST /api/authentication/forgot with existing email."""
        register_user(client)
        response = client.post(
            "/api/authentication/forgot",
            json={"email": "test@ciftci.com"},
        )
        assert response.status_code in [200, 202]
        assert isinstance(response.get_json(), dict)


class TestTokenValidation:
    """Test token validation and middleware."""

    def test_unauthorized_without_token(self, client):
        """Unauthenticated access to protected route."""
        response = client.get("/api/users/profile")
        assert response.status_code == 401

    def test_unauthorized_invalid_token(self, client):
        """Access with invalid token."""
        response = client.get(
            "/api/users/profile",
            headers={"Authorization": "Bearer invalid-token"},
        )
        assert response.status_code == 401

    def test_authorized_access(self, client):
        """Authenticated access to protected route."""
        token = login_and_token(client)
        response = client.get(
            "/api/users/profile",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 200
        assert response.get_json()["email"] == "test@ciftci.com"
