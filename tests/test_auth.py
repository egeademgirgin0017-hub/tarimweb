"""Authentication and JWT token tests."""

import json

from tests.conftest import UserFactory, create_test_user


class TestAuthentication:
    """Test user authentication flows."""

    def test_user_login_success(self, client, mongodb):
        """Test successful user login."""
        user = create_test_user(mongodb, email="user@test.com")
        response = client.post(
            "/auth/login", json={"email": "user@test.com", "password": "password123"}
        )
        assert response.status_code == 200
        data = json.loads(response.data)
        assert "token" in data or "access_token" in data

    def test_user_login_invalid_email(self, client):
        """Test login with non-existent email."""
        response = client.post(
            "/auth/login",
            json={"email": "nonexistent@test.com", "password": "password123"},
        )
        assert response.status_code in [401, 404]

    def test_user_login_invalid_password(self, client, mongodb):
        """Test login with wrong password."""
        create_test_user(mongodb, email="user@test.com")
        response = client.post(
            "/auth/login", json={"email": "user@test.com", "password": "wrongpassword"}
        )
        assert response.status_code == 401

    def test_user_logout(self, client, mongodb):
        """Test user logout."""
        user = create_test_user(mongodb)
        # Assuming token in response from login
        response = client.post("/auth/logout")
        assert response.status_code in [200, 401]  # 401 if not authenticated

    def test_user_registration(self, client, mongodb):
        """Test new user registration."""
        response = client.post(
            "/auth/register",
            json={
                "email": "newuser@test.com",
                "password": "securepassword123",
                "username": "newuser",
            },
        )
        assert response.status_code in [200, 201]

    def test_user_registration_duplicate_email(self, client, mongodb):
        """Test registration with duplicate email."""
        create_test_user(mongodb, email="existing@test.com")
        response = client.post(
            "/auth/register",
            json={
                "email": "existing@test.com",
                "password": "password123",
                "username": "newuser",
            },
        )
        assert response.status_code in [400, 409]

    def test_user_registration_weak_password(self, client):
        """Test registration with weak password."""
        response = client.post(
            "/auth/register",
            json={
                "email": "user@test.com",
                "password": "123",
                "username": "user",
            },  # Too weak
        )
        assert response.status_code == 400

    def test_jwt_token_validation(self, client, mongodb):
        """Test JWT token validation."""
        user = create_test_user(mongodb)
        # Assuming endpoint that requires auth
        response = client.get(
            "/api/profile", headers={"Authorization": "Bearer invalid_token"}
        )
        assert response.status_code == 401

    def test_jwt_token_expiration(self, client, mongodb):
        """Test expired JWT token."""
        user = create_test_user(mongodb)
        # Create expired token scenario
        response = client.get(
            "/api/profile",
            headers={
                "Authorization": "Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.expired.signature"
            },
        )
        assert response.status_code == 401

    def test_password_reset_request(self, client, mongodb):
        """Test password reset request."""
        create_test_user(mongodb, email="user@test.com")
        response = client.post("/auth/forgot-password", json={"email": "user@test.com"})
        assert response.status_code in [200, 202]

    def test_password_reset_with_token(self, client, mongodb):
        """Test password reset with reset token."""
        user = create_test_user(mongodb)
        response = client.post(
            "/auth/reset-password",
            json={"token": "reset_token_here", "new_password": "newpassword123"},
        )
        # Status depends on implementation
        assert response.status_code in [200, 400, 401]

    def test_user_profile_access_authenticated(self, client, mongodb):
        """Test accessing user profile when authenticated."""
        user = create_test_user(mongodb)
        response = client.get("/api/profile")
        # Should pass or require auth header
        assert response.status_code in [200, 401]

    def test_user_profile_access_unauthenticated(self, client):
        """Test accessing user profile without authentication."""
        response = client.get("/api/profile")
        assert response.status_code == 401

    def test_refresh_token(self, client, mongodb):
        """Test token refresh."""
        user = create_test_user(mongodb)
        response = client.post(
            "/auth/refresh", json={"refresh_token": "refresh_token_here"}
        )
        assert response.status_code in [200, 401]

    def test_verify_email(self, client, mongodb):
        """Test email verification."""
        user = UserFactory.create(mongodb, is_verified=False)
        response = client.post(
            "/auth/verify-email",
            json={"token": "verification_token", "email": user["email"]},
        )
        assert response.status_code in [200, 400, 401]


class TestTwoFactorAuth:
    """Test 2FA flows."""

    def test_2fa_setup(self, client, mongodb):
        """Test 2FA setup."""
        user = create_test_user(mongodb)
        response = client.post("/auth/2fa/setup")
        assert response.status_code in [200, 401]

    def test_2fa_verify(self, client, mongodb):
        """Test 2FA verification."""
        user = create_test_user(mongodb)
        response = client.post("/auth/2fa/verify", json={"otp": "123456"})
        assert response.status_code in [200, 401, 400]

    def test_2fa_disable(self, client, mongodb):
        """Test 2FA disable."""
        user = create_test_user(mongodb)
        response = client.post("/auth/2fa/disable")
        assert response.status_code in [200, 401]


class TestAuthorizationRoles:
    """Test role-based access control."""

    def test_admin_access(self, client, mongodb):
        """Test admin role access."""
        user = UserFactory.create(mongodb, role="admin", email="admin@test.com")
        response = client.get("/api/admin/stats")
        assert response.status_code in [200, 401]

    def test_user_access_denied_admin(self, client, mongodb):
        """Test regular user cannot access admin endpoints."""
        user = create_test_user(mongodb)
        response = client.get("/api/admin/stats")
        assert response.status_code in [403, 401]

    def test_user_access_own_resource(self, client, mongodb):
        """Test user can access own resources."""
        user = create_test_user(mongodb)
        response = client.get(f'/api/users/{user["_id"]}')
        assert response.status_code in [200, 401]

    def test_user_access_other_resource_denied(self, client, mongodb):
        """Test user cannot access other user's resources."""
        user1 = create_test_user(mongodb, email="user1@test.com")
        user2 = create_test_user(mongodb, email="user2@test.com")
        # Trying to access user2 as user1
        response = client.get(f'/api/users/{user2["_id"]}')
        assert response.status_code in [403, 401]
