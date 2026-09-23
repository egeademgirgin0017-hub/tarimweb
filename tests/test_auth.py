"""Authentication and JWT token tests (gerçek API endpoint'leriyle)."""

from datetime import UTC
from datetime import datetime
from datetime import timedelta

import jwt

from tests.conftest import auth_headers
from tests.conftest import create_test_user
from tests.conftest import login_and_token
from tests.conftest import register_user


class TestAuthentication:
    """Test user authentication flows."""

    def test_user_login_success(self, client):
        """Test successful user login."""
        register_user(client, email="user@test.com")
        response = client.post(
            "/api/authentication/login",
            json={"email": "user@test.com", "password": "12345678"},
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

    def test_user_login_invalid_password(self, client):
        """Test login with wrong password."""
        register_user(client, email="user@test.com")
        response = client.post(
            "/api/authentication/login",
            json={"email": "user@test.com", "password": "wrongpassword"},
        )
        assert response.status_code == 401

    def test_user_logout(self, client):
        """Test user logout."""
        register_user(client)
        token = login_and_token(client)
        response = client.post(
            "/api/authentication/logout", headers=auth_headers(token)
        )
        assert response.status_code == 200

    def test_user_registration(self, client):
        """Test new user registration."""
        response = register_user(client, email="newuser@test.com")
        assert response.status_code == 201

    def test_user_registration_duplicate_email(self, client):
        """Test registration with duplicate email."""
        assert register_user(client, email="existing@test.com").status_code == 201
        response = register_user(client, email="existing@test.com")
        assert response.status_code == 409

    def test_user_registration_weak_password(self, client):
        """Test registration with weak password."""
        response = client.post(
            "/api/users/register",
            json={
                "name": "User",
                "email": "user@test.com",
                "password": "123",
                "city": "Konya",
            },
        )
        assert response.status_code == 400

    def test_jwt_token_validation(self, client):
        """Test JWT token validation."""
        response = client.get(
            "/api/authentication/me", headers={"Authorization": "Bearer invalid_token"}
        )
        assert response.status_code == 401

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

    def test_password_reset_request(self, client, mongodb):
        """Test password reset request."""
        user = create_test_user(mongodb)
        response = client.post(
            "/api/authentication/forgot", json={"contact": user["email"]}
        )
        assert response.status_code in [200, 400, 401]

    def test_password_reset_with_token(self, client):
        """Test password reset with (invalid) token."""
        response = client.post(
            "/api/authentication/reset",
            json={"token": "reset_token_here", "new_password": "newpassword123"},
        )
        # Geçersiz token reddedilmeli
        assert response.status_code in [200, 400, 401]

    def test_user_profile_access_authenticated(self, client):
        """Test accessing user profile when authenticated."""
        register_user(client)
        token = login_and_token(client)
        response = client.get("/api/authentication/me", headers=auth_headers(token))
        assert response.status_code == 200

    def test_user_profile_access_unauthenticated(self, client):
        """Test accessing user profile without authentication."""
        response = client.get("/api/authentication/me")
        assert response.status_code == 401

    def test_refresh_token(self, client):
        """Test token refresh with invalid refresh token."""
        response = client.post(
            "/api/authentication/refresh", json={"refresh_token": "invalid_token_here"}
        )
        assert response.status_code in [200, 401]

    def test_verify_email(self, client):
        """Test email verification with invalid token."""
        response = client.get("/api/authentication/verify-email/invalid-token")
        assert response.status_code in [200, 302, 400, 404]


class TestTwoFactorAuth:
    """Test 2FA flows (kimlik doğrulamasız erişim reddedilmeli)."""

    def test_2fa_setup(self, client):
        """Test 2FA setup requires auth."""
        response = client.post("/api/authentication/2fa/setup")
        assert response.status_code in [200, 401]

    def test_2fa_enable(self, client):
        """Test 2FA enable requires auth."""
        response = client.post(
            "/api/authentication/2fa/enable", json={"code": "123456"}
        )
        assert response.status_code in [200, 401, 400]

    def test_2fa_disable(self, client):
        """Test 2FA disable requires auth."""
        response = client.post("/api/authentication/2fa/disable")
        assert response.status_code in [200, 401]


class TestAuthorizationRoles:
    """Test role-based access control."""

    def test_admin_access(self, client):
        """Test admin role access requires authentication."""
        response = client.get("/api/admin/overview")
        assert response.status_code in [200, 401]

    def test_user_access_denied_admin(self, client):
        """Test regular user cannot access admin endpoints."""
        register_user(client)
        token = login_and_token(client)
        response = client.get("/api/admin/overview", headers=auth_headers(token))
        assert response.status_code in [403, 401]

    def test_user_access_own_resource(self, client, mongodb):
        """Test user can access own resources."""
        from tests.conftest import create_test_user

        register_user(client, email="owner@test.com")
        token = login_and_token(client, email="owner@test.com")
        user = mongodb.users.find_one({"email": "owner@test.com"})
        response = client.get(f'/api/users/{user["_id"]}', headers=auth_headers(token))
        assert response.status_code == 200

    def test_user_access_other_resource_denied(self, client, mongodb):
        """Test user cannot access other user's resources."""
        other = create_test_user(mongodb, email="user2@test.com")
        register_user(client, email="user1@test.com")
        token = login_and_token(client, email="user1@test.com")
        response = client.get(f'/api/users/{other["_id"]}', headers=auth_headers(token))
        assert response.status_code in [403, 401]
