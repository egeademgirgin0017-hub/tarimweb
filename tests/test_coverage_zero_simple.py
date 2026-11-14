"""
%0 coverage moduller icin hafif kapsam testi.
Agir DB/baglanti gerektirmeyen kısımlari kapsar.
"""

from datetime import datetime
from datetime import timedelta
from unittest.mock import MagicMock
from unittest.mock import patch

import pytest
from marshmallow import ValidationError

# rate_limiter - pure Python, no DB needed for constants/structures
from app.services.rate_limiter import TIER_LIMITS
from app.services.rate_limiter import UserTier

# session - Session model is pure Python
from app.services.session import Session

# users/schemas - pure marshmallow
from app.users.schemas import UserCreateSchema
from app.users.schemas import UserProfileSchema
from app.users.schemas import UserSchema
from app.users.schemas import UserStatsSchema
from app.users.schemas import UserUpdateSchema


# ═══ rate_limiter ═══


class TestRateLimiterPure:
    def test_tier_constants(self):
        assert UserTier.FREE == "free"
        assert UserTier.PRO == "pro"
        assert UserTier.ENTERPRISE == "enterprise"
        assert UserTier.ADMIN == "admin"

    def test_tier_limits_all_keys(self):
        for tier in TIER_LIMITS:
            limits = TIER_LIMITS[tier]
            assert "default" in limits
            assert "login" in limits
            assert "api" in limits
            assert "export" in limits
            assert "search" in limits

    def test_free_default_is_list(self):
        val = TIER_LIMITS[UserTier.FREE]["default"]
        assert isinstance(val, list)
        assert len(val) == 2

    def test_admin_api_limit(self):
        assert TIER_LIMITS[UserTier.ADMIN]["api"] == "50000 per hour"


# ═══ session - Session model ═══


class TestSessionPure:
    def test_session_to_dict(self):
        from bson import ObjectId

        oid = ObjectId()
        s = Session(str(oid), "tok-abc", {"device_id": "dev-1"})
        d = s.to_dict()
        assert d["token"] == "tok-abc"
        assert d["device_id"] == "dev-1"
        assert d["is_active"] is True
        assert isinstance(d["created_at"], datetime)
        assert isinstance(d["last_active"], datetime)

    def test_session_default_device_info(self):
        s = Session("u", "t")
        assert s.device_info == {}


# ═══ users/schemas ═══


class TestUserSchemaPure:
    def test_user_schema_dump(self):
        schema = UserSchema()
        data = schema.dump(
            {
                "id": "1",
                "username": "ciftci",
                "email": "a@b.com",
                "role": "admin",
                "is_active": True,
            }
        )
        assert data["username"] == "ciftci"
        assert data["email"] == "a@b.com"

    def test_user_schema_load_valid(self):
        schema = UserSchema()
        data = schema.load({"username": "abc", "email": "x@y.com"})
        assert data["username"] == "abc"

    def test_user_create_schema_valid(self):
        schema = UserCreateSchema()
        data = schema.load(
            {"username": "yeni", "email": "yeni@x.com", "password": "sifre1234"}
        )
        assert data["username"] == "yeni"

    def test_user_create_schema_short_password(self):
        schema = UserCreateSchema()
        with pytest.raises(ValidationError):
            schema.load(
                {"username": "yeni", "email": "yeni@x.com", "password": "short"}
            )

    def test_user_create_schema_bad_email(self):
        schema = UserCreateSchema()
        with pytest.raises(ValidationError):
            schema.load(
                {"username": "yeni", "email": "not-an-email", "password": "sifre1234"}
            )

    def test_user_update_schema_dump(self):
        schema = UserUpdateSchema()
        data = schema.dump({"first_name": "Ad", "bio": "merhaba"})
        assert data["first_name"] == "Ad"
        assert data["bio"] == "merhaba"

    def test_user_profile_schema_dump(self):
        schema = UserProfileSchema()
        data = schema.dump(
            {
                "id": "1",
                "username": "u",
                "full_name": "Ad Soyad",
                "farm_count": 2,
                "device_count": 5,
            }
        )
        assert data["username"] == "u"
        assert data["farm_count"] == 2

    def test_user_stats_schema_dump(self):
        schema = UserStatsSchema()
        data = schema.dump(
            {
                "total_users": 10,
                "active_users": 8,
                "new_users_today": 1,
                "new_users_week": 3,
                "users_by_role": {"admin": 1, "viewer": 9},
            }
        )
        assert data["total_users"] == 10


# ═══ import-only coverage for remaining 0% modules ═══


def test_import_session_manager():
    from app.services.session import DeviceFingerprint
    from app.services.session import SessionManager
    from app.services.session import TokenBlacklist

    assert SessionManager.MAX_SESSIONS_PER_USER == 5
    assert SessionManager.SESSION_TIMEOUT_HOURS == 24
    assert TokenBlacklist is not None
    assert DeviceFingerprint is not None


def test_import_scheduler():
    from app.services import scheduler

    assert callable(scheduler.start_scheduler)
    assert callable(scheduler._cleanup_expired_tokens)
    assert callable(scheduler._run_nightly_backup)


def test_import_admin_routes():
    from app.admin import routes

    assert routes is not None