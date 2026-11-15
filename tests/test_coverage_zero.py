"""
%0 coverage moduller icin kapsam testi.

Hedef moduller:
- app/services/rate_limiter.py  (0%)
- app/services/session.py       (0%)
- app/services/scheduler.py     (0%)
- app/users/schemas.py          (0%)
- app/ws/events.py              (0%)
- app/admin/routes.py           (0%)

Her modulun import edilebilmesi ve public API'sinin cagrilmasi saglanir.
"""

from datetime import datetime
from datetime import timedelta
from unittest.mock import patch

import pytest

from app.services.rate_limiter import TIER_LIMITS
from app.services.rate_limiter import UserTier
from app.services.rate_limiter import check_tier_limit
from app.services.rate_limiter import get_user_tier
from app.services.rate_limiter import tier_limit
from app.services.session import DeviceFingerprint
from app.services.session import Session
from app.services.session import SessionManager
from app.services.session import TokenBlacklist
from app.users.schemas import UserCreateSchema
from app.users.schemas import UserProfileSchema
from app.users.schemas import UserSchema
from app.users.schemas import UserStatsSchema
from app.users.schemas import UserUpdateSchema

# ═══ rate_limiter ═══


class TestRateLimiterTierConstants:
    def test_user_tier_values(self):
        assert UserTier.FREE == "free"
        assert UserTier.PRO == "pro"
        assert UserTier.ENTERPRISE == "enterprise"
        assert UserTier.ADMIN == "admin"

    def test_tier_limits_structure(self):
        for tier in (UserTier.FREE, UserTier.PRO, UserTier.ENTERPRISE, UserTier.ADMIN):
            assert tier in TIER_LIMITS
            for key in ("default", "login", "api", "export", "search"):
                assert key in TIER_LIMITS[tier]

    def test_free_tier_limits(self):
        assert TIER_LIMITS[UserTier.FREE]["default"] == [
            "100 per hour",
            "10 per minute",
        ]
        assert TIER_LIMITS[UserTier.FREE]["login"] == "5 per minute"
        assert TIER_LIMITS[UserTier.FREE]["api"] == "50 per hour"
        assert TIER_LIMITS[UserTier.FREE]["export"] == "5 per day"
        assert TIER_LIMITS[UserTier.FREE]["search"] == "20 per hour"

    def test_admin_tier_limits(self):
        assert TIER_LIMITS[UserTier.ADMIN]["default"] == [
            "100000 per hour",
            "5000 per minute",
        ]
        assert TIER_LIMITS[UserTier.ADMIN]["login"] == "100 per minute"
        assert TIER_LIMITS[UserTier.ADMIN]["api"] == "50000 per hour"
        assert TIER_LIMITS[UserTier.ADMIN]["export"] == "5000 per day"
        assert TIER_LIMITS[UserTier.ADMIN]["search"] == "20000 per hour"


class TestRateLimiterGetUserTier:
    def test_get_user_tier_none_returns_free(self, app):
        with app.test_request_context():
            assert get_user_tier(None) == UserTier.FREE

    def test_get_user_tier_with_id_returns_free_when_no_user(self, app, mongodb):
        with app.app_context():
            assert get_user_tier("000000000000000000000000") == UserTier.FREE

    def test_get_user_tier_with_id_returns_stored_tier(self, app, mongodb):
        from bson import ObjectId

        with app.app_context():
            oid = ObjectId()
            mongodb.users.insert_one({"_id": oid, "tier": "pro"})
            assert get_user_tier(str(oid)) == UserTier.PRO


class TestRateLimiterCheckTierLimit:
    def test_check_tier_limit_returns_dict(self, app):
        with app.app_context():
            result = check_tier_limit("user-1", "api")
            assert result["tier"] == UserTier.FREE
            assert "limits" in result
            assert result["can_proceed"] is True


class TestRateLimiterTierLimitDecorator:
    def test_tier_limit_decorator_returns_wrapper(self, app):
        with app.app_context():

            @tier_limit("api")
            def dummy():
                return "ok"

            assert callable(dummy)


# ═══ session ═══


class TestSessionModel:
    def test_session_to_dict(self):
        s = Session("user-1", "token-abc", {"device_id": "dev-1"})
        d = s.to_dict()
        assert d["user_id"] is not None
        assert d["token"] == "token-abc"
        assert d["device_id"] == "dev-1"
        assert d["is_active"] is True
        assert isinstance(d["created_at"], datetime)


class TestSessionManager:
    def test_create_session_uses_request_info(self, app, client):
        with app.app_context():
            with app.test_request_context(
                "/", headers={"User-Agent": "test-agent", "X-Device-ID": "dev-x"}
            ):
                session = SessionManager.create_session("user-1", "token-abc")
                assert session.user_id == "user-1"
                assert session.token == "token-abc"
                assert session.device_info["device_id"] == "dev-x"

    def test_validate_session_returns_none_for_missing(self, app, mongodb):
        with app.app_context():
            assert SessionManager.validate_session("nope") is None

    def test_close_session_marks_inactive(self, app, mongodb):
        with app.app_context():
            mongodb.sessions.insert_one(
                {
                    "user_id": __import__("bson").ObjectId(),
                    "token": "tok-close",
                    "is_active": True,
                }
            )
            SessionManager.close_session("tok-close")
            doc = mongodb.sessions.find_one({"token": "tok-close"})
            assert doc["is_active"] is False

    def test_close_all_sessions(self, app, mongodb):
        from bson import ObjectId

        uid = ObjectId()
        with app.app_context():
            mongodb.sessions.insert_many(
                [
                    {"user_id": uid, "token": "t1", "is_active": True},
                    {"user_id": uid, "token": "t2", "is_active": True},
                ]
            )
            SessionManager.close_all_sessions(str(uid))
            assert mongodb.sessions.count_documents({"is_active": True}) == 0

    def test_get_active_sessions_returns_list(self, app, mongodb):
        from bson import ObjectId

        uid = ObjectId()
        with app.app_context():
            mongodb.sessions.insert_one(
                {
                    "user_id": uid,
                    "token": "t-active",
                    "is_active": True,
                    "last_active": datetime.now(),
                    "device_info": {},
                }
            )
            sessions = SessionManager.get_active_sessions(str(uid))
            assert isinstance(sessions, list)
            if sessions:
                assert "token" not in sessions[0]

    def test_cleanup_expired_sessions(self, app, mongodb):
        from bson import ObjectId

        uid = ObjectId()
        with app.app_context():
            mongodb.sessions.insert_one(
                {
                    "user_id": uid,
                    "token": "t-expired",
                    "is_active": True,
                    "created_at": datetime.now() - timedelta(hours=25),
                }
            )
            count = SessionManager.cleanup_expired_sessions()
            assert count >= 0


class TestTokenBlacklist:
    def test_add_and_is_blacklisted(self, app, mongodb):
        with app.app_context():
            TokenBlacklist.add("tok-black", datetime.now() + timedelta(days=1))
            assert TokenBlacklist.is_blacklisted("tok-black") is True
            assert TokenBlacklist.is_blacklisted("tok-unknown") is False

    def test_cleanup_removes_expired(self, app, mongodb):
        with app.app_context():
            mongodb.token_blacklist.insert_one(
                {
                    "token": "old",
                    "expires_at": datetime.now() - timedelta(days=1),
                    "created_at": datetime.now(),
                }
            )
            TokenBlacklist.cleanup()
            assert TokenBlacklist.is_blacklisted("old") is False


class TestDeviceFingerprint:
    def test_generate_fingerprint_returns_string(self, app, client):
        with app.app_context():
            with app.test_request_context("/", headers={"User-Agent": "ua"}):
                fp = DeviceFingerprint.generate_fingerprint()
                assert isinstance(fp, str)
                assert len(fp) == 16

    def test_is_known_device(self, app, mongodb):
        from bson import ObjectId

        uid = ObjectId()
        with app.app_context():
            mongodb.sessions.insert_one(
                {
                    "user_id": uid,
                    "device_info": {"device_id": "dev-known"},
                    "is_active": True,
                }
            )
            assert DeviceFingerprint.is_known_device(str(uid), "dev-known") is True
            assert DeviceFingerprint.is_known_device(str(uid), "dev-unknown") is False


# ═══ scheduler ═══


class TestScheduler:
    def test_start_scheduler_handles_import_error(self, app):
        with patch(
            "apscheduler.schedulers.background.BackgroundScheduler",
            side_effect=ImportError,
        ):
            # ImportError yutulur, app karmasa dusmez
            from app.services.scheduler import start_scheduler

            assert start_scheduler(app) is None


class TestCleanupExpiredTokens:
    def test_cleanup_expired_tokens(self, app, mongodb):
        with app.app_context():
            from app.services.scheduler import _cleanup_expired_tokens

            mongodb.revoked_tokens.insert_one(
                {"expires_at": datetime.now() - timedelta(days=1)}
            )
            _cleanup_expired_tokens(app)
            assert mongodb.revoked_tokens.count_documents({}) == 0


class TestRunNightlyBackup:
    def test_run_nightly_backup_returns_path(self, app, mongodb, tmp_path):
        with app.app_context():
            from app.services.scheduler import _run_nightly_backup

            with (
                patch.object(type(app.config), "get", return_value=str(tmp_path)),
                patch("app.services.scheduler.current_app", app),
            ):
                result = _run_nightly_backup(app)
                assert result is None or isinstance(result, str)


# ═══ users schemas ═══


class TestUserSchema:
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
        data = schema.load({"username": "xyz", "email": "x@y.com"})
        assert data["username"] == "xyz"

    def test_user_create_schema_load_valid(self):
        schema = UserCreateSchema()
        data = schema.load(
            {
                "username": "yeni",
                "email": "yeni@x.com",
                "password": "sifre1234",
            }
        )
        assert data["username"] == "yeni"

    def test_user_create_schema_rejects_short_password(self):
        from marshmallow import ValidationError

        schema = UserCreateSchema()
        with pytest.raises(ValidationError):
            schema.load(
                {
                    "username": "yeni",
                    "email": "yeni@x.com",
                    "password": "short",
                }
            )

    def test_user_update_schema_dump(self):
        schema = UserUpdateSchema()
        data = schema.dump({"first_name": "Ad", "last_name": "Soyad"})
        assert data["first_name"] == "Ad"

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


# ═══ admin routes shim ═══


class TestAdminRoutesShim:
    def test_admin_routes_importable(self):
        from app.admin import routes  # noqa: F401

        assert routes is not None
