"""Authentication and authorization tests."""
import pytest
from app import create_app


@pytest.fixture
def client():
    """Test client fixture with app factory."""
    # Create app with TESTING config enabled
    app = create_app()
    app.config["TESTING"] = True

    with app.test_client() as client:
        yield client


@pytest.fixture
def auth_headers():
    """Default auth headers for protected routes."""
    # Mock login - in real scenario would POST /login
    return {"Authorization": "Bearer mock-token-12345"}


class TestLogin:
    """Test login functionality."""

    def test_login_post_success(self, client):
        """POST /login with valid credentials."""
        response = client.post(
            "/auth/login",
            json={"username": "testuser", "password": "testpass123"}
        )
        assert response.status_code == 200
        data = response.get_json()
        assert "access_token" in data
        assert data["token_type"] == "bearer"


class TestLogout:
    """Test logout functionality."""

    def test_logout_post(self, client, auth_headers):
        """POST /auth/logout."""
        response = client.post("/auth/logout", headers=auth_headers)
        assert response.status_code == 200


class TestRegister:
    """Test registration functionality."""

    def test_register_post_valid(self, client):
        """POST /auth/register with valid data."""
        response = client.post(
            "/auth/register",
            json={
                "username": "newuser",
                "email": "newuser@example.com",
                "password": "securepass123"
            }
        )
        assert response.status_code in [200, 201]
        data = response.get_json()
        assert "user_id" in data


class TestPasswordReset:
    """Test password reset functionality."""

    def test_password_reset_request(self, client):
        """POST /auth/password-reset with existing email."""
        response = client.post(
            "/auth/password-reset",
            json={"email": "existing@example.com"}
        )
        assert response.status_code in [200, 400]  # 400 if email not exists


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
            headers={"Authorization": "Bearer invalid-token"}
        )
        assert response.status_code == 401


    def test_authorized_access(self, client, auth_headers):
        """Authenticated access to protected route."""
        response = client.get("/api/users/profile", headers=auth_headers)
        assert response.status_code == 200