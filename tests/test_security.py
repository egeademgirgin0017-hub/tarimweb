"""Güvenlik (security) modül testleri."""

from datetime import UTC
from datetime import datetime
from datetime import timedelta

import jwt

from app.core.security import decode_token


class TestDecodeToken:
    """JWT token çözme fonksiyonu testleri."""

    def test_decode_valid_token(self, app):
        """Geçerli token çözülmeli."""
        with app.app_context():
            token = jwt.encode(
                {
                    "user_id": "user123",
                    "exp": datetime.now(UTC).replace(tzinfo=None) + timedelta(hours=24),
                },
                app.config["SECRET_KEY"],
                algorithm="HS256",
            )
            payload = decode_token(token)
            assert payload is not None
            assert payload["user_id"] == "user123"

    def test_decode_expired_token(self, app):
        """Süresi dolmuş token None dönmeli."""
        with app.app_context():
            token = jwt.encode(
                {
                    "user_id": "user123",
                    "exp": datetime.now(UTC).replace(tzinfo=None) - timedelta(hours=1),
                },
                app.config["SECRET_KEY"],
                algorithm="HS256",
            )
            assert decode_token(token) is None

    def test_decode_invalid_token(self, app):
        """Geçersiz token None dönmeli."""
        with app.app_context():
            assert decode_token("invalid.token.here") is None
            assert decode_token("") is None
            assert decode_token("not_a_jwt") is None

    def test_decode_token_wrong_secret(self, app):
        """Yanlış secret key ile imzalanmış token None dönmeli."""
        with app.app_context():
            token = jwt.encode(
                {
                    "user_id": "user123",
                    "exp": datetime.now(UTC).replace(tzinfo=None) + timedelta(hours=24),
                },
                "wrong-secret-key",
                algorithm="HS256",
            )
            assert decode_token(token) is None
