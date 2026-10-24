"""Authentication use cases and persistence rules.

HTTP, cookies, rate limits, and Flask request context stay in ``routes.py``.
This service owns authentication, password-reset, email-verification, and 2FA
business rules and returns plain JSON-compatible payloads with HTTP statuses.
"""

import secrets
from datetime import UTC
from datetime import datetime
from datetime import timedelta

import jwt
from bson import ObjectId
from werkzeug.security import check_password_hash
from werkzeug.security import generate_password_hash

from app.authentication import two_factor
from app.core.security import decode_token_strict
from app.core.security import encode_auth_token
from app.core.security import is_token_revoked
from app.core.security import revoke_token
from app.database import db
from app.schemas.validation import login_schema
from app.services.audit import AuditLogger


class AuthenticationService:
    """Stateless application service for authentication resources."""

    @staticmethod
    def _email_from_contact(value):
        contact = (value or "").strip()
        if not contact:
            return ""
        if "@" in contact:
            return contact
        digits = "".join(ch for ch in contact if ch.isdigit())
        return digits + "@phone.local" if digits else ""

    @staticmethod
    def _qr_data_uri(uri):
        """Return a QR PNG data URI, or an empty string if qrcode is absent."""
        try:
            import base64
            import io

            import qrcode
            from qrcode.exceptions import DataOverflowError
        except ImportError:
            return ""
        try:
            buffer = io.BytesIO()
            qrcode.make(uri).save(buffer, format="PNG")
            return (
                "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode()
            )
        except (DataOverflowError, AttributeError, TypeError, ValueError, OSError):
            return ""

    def login(self, data, ip_address, config, failed_attempts, lockouts):
        """Validate credentials, apply 2FA, and return a token pair payload."""
        data = dict(data or {})
        # Kullanıcı girdisi şemaya GİRMEDEN önce normalize ediliyordu:
        # `{"email": {"$ne": null}}` gövdesinde `.strip()` AttributeError
        # fırlatıp 500 döndürüyordu. Yalnız string kabul et, gerisini şemaya
        # bırak (şema `Unknown field` ile 400 döner) — 9.24 / P0-12.
        raw_email = data.get("email")
        email = raw_email.strip().lower() if isinstance(raw_email, str) else ""
        now = datetime.now(UTC).replace(tzinfo=None)

        if email and email in lockouts:
            lock_info = lockouts[email]
            if lock_info["locked_until"] > now:
                remaining = (lock_info["locked_until"] - now).seconds
                AuditLogger.log(
                    action="login_blocked_locked",
                    details={
                        "email": email,
                        "remaining_seconds": remaining,
                        "ip": ip_address,
                    },
                    ip_address=ip_address,
                )
                return (
                    {"error": "Hesap geçici olarak kilitlenmiştir. Lütfen bekleyin."},
                    429,
                )
            lockouts.pop(email, None)
            failed_attempts.pop(email, None)

        if email:
            cutoff = now - timedelta(minutes=30)
            failed_attempts[email] = [
                attempt
                for attempt in failed_attempts.get(email, [])
                if attempt > cutoff
            ]

        totp_code = (data.pop("totp_code", "") or "").strip()
        recovery_code = (data.pop("recovery_code", "") or "").strip()
        errors = login_schema.validate(data)
        if errors:
            return (
                {"success": False, "error": "Dogrulama hatasi", "messages": errors},
                400,
            )

        validated = login_schema.load(data)
        email = validated["email"]
        password = validated["password"]
        user = db.users.find_one({"email": email})

        if not user or not check_password_hash(user["password_hash"], password):
            now = datetime.now(UTC).replace(tzinfo=None)
            failed_attempts.setdefault(email, []).append(now)
            recent = [
                attempt
                for attempt in failed_attempts.get(email, [])
                if attempt > now - timedelta(minutes=15)
            ]
            if len(recent) >= 5:
                lockouts[email] = {"locked_until": now + timedelta(minutes=15)}
                AuditLogger.log(
                    action="login_account_locked",
                    details={
                        "email": email,
                        "failed_attempts": len(recent),
                        "ip": ip_address,
                    },
                    ip_address=ip_address,
                )
                return (
                    {
                        "error": "Hesap güvenlik nedeniyle kilitlenmiştir. 15 dakika bekleyin."
                    },
                    429,
                )
            AuditLogger.log(
                action="user_login_failed",
                details={
                    "email": email,
                    "ip": ip_address,
                    "reason": "invalid_credentials",
                },
                ip_address=ip_address,
            )
            return ({"error": "Geçersiz email veya şifre"}, 401)

        if user.get("twofa_enabled"):
            if not totp_code and not recovery_code:
                return (
                    {
                        "error": "İki adımlı doğrulama kodu gerekli",
                        "requires_2fa": True,
                    },
                    401,
                )
            code_ok = two_factor.verify_code(user.get("twofa_secret", ""), totp_code)
            if not code_ok and recovery_code:
                code_ok = two_factor.consume_recovery_code(
                    str(user["_id"]), recovery_code
                )
            if not code_ok:
                return ({"error": "Geçersiz 2FA kodu", "requires_2fa": True}, 401)

        now = datetime.now(UTC).replace(tzinfo=None)
        db.users.update_one({"_id": user["_id"]}, {"$set": {"last_login": now}})
        access_hours = config.get("JWT_ACCESS_HOURS", 2)
        refresh_days = config.get("JWT_REFRESH_DAYS", 30)
        token = encode_auth_token(user, now + timedelta(hours=access_hours), "access")
        refresh_token = encode_auth_token(
            user, now + timedelta(days=refresh_days), "refresh"
        )
        AuditLogger.log(
            action="user_login",
            user_id=str(user["_id"]),
            details={"ip": ip_address},
            ip_address=ip_address,
        )
        return (
            {
                "token": token,
                "refresh_token": refresh_token,
                "name": user.get("name"),
                "email": user.get("email"),
                "city": user.get("city"),
            },
            200,
        )

    def refresh(self, token, config):
        """Rotate a refresh token and return the new token pair."""
        if not token:
            return ({"error": "refresh_token gerekli"}, 400)
        try:
            payload = decode_token_strict(token)
        except jwt.ExpiredSignatureError:
            return ({"error": "Refresh token süresi dolmuş"}, 401)
        except jwt.InvalidTokenError:
            return ({"error": "Geçersiz refresh token"}, 401)
        if payload.get("type") != "refresh":
            return ({"error": "Token tipi refresh değil"}, 401)
        if is_token_revoked(payload.get("jti")):
            return ({"error": "Token iptal edilmiş"}, 401)
        user = db.users.find_one({"_id": ObjectId(payload["user_id"])})
        if not user:
            return ({"error": "Kullanıcı bulunamadı"}, 404)
        now = datetime.now(UTC).replace(tzinfo=None)
        access_hours = config.get("JWT_ACCESS_HOURS", 2)
        refresh_days = config.get("JWT_REFRESH_DAYS", 30)
        new_token = encode_auth_token(
            user, now + timedelta(hours=access_hours), "access"
        )
        new_refresh = encode_auth_token(
            user, now + timedelta(days=refresh_days), "refresh"
        )
        revoke_token(token)
        return ({"token": new_token, "refresh_token": new_refresh}, 200)

    def logout(self, access_token, refresh_token):
        """Revoke both supplied tokens and return the associated user ID."""
        user_id = None
        if access_token:
            payload = revoke_token(access_token)
            if payload:
                user_id = payload.get("user_id")
        if refresh_token:
            payload = revoke_token(refresh_token)
            if payload and not user_id:
                user_id = payload.get("user_id")
        return user_id

    def forgot_password(self, data, config, logger):
        """Issue a reset code without revealing whether an account exists."""
        email = self._email_from_contact(data.get("email") or data.get("contact"))
        if not email:
            return ({"error": "email veya telefon gerekli"}, 400)
        user = db.users.find_one({"email": email})
        if user:
            code = secrets.randbelow(900000) + 100000
            db.users.update_one(
                {"_id": user["_id"]},
                {
                    "$set": {
                        "reset_code_hash": generate_password_hash(str(code)),
                        "reset_code_expires": datetime.now(UTC).replace(tzinfo=None)
                        + timedelta(minutes=15),
                    }
                },
            )
            try:
                from app.email_templates import send_email_in_background
                from app.email_templates import send_password_reset

                # SMTP yavas/basarisiz olabilir: akis e-postayi beklemez,
                # gonderim arka plan parcacicigina devredilir (app context
                # runner tarafinda kurulur; hata yutulup loglanir).
                send_email_in_background(
                    send_password_reset,
                    email,
                    user.get("name", ""),
                    str(code),
                    label="sifre-sifirlama",
                )
            except (ImportError, AttributeError):
                logger.exception("Şifre sıfırlama e-postası gönderilemedi")
            if config.get("TESTING"):
                return (
                    {
                        "message": "E-posta kayıtlıysa sıfırlama kodu gönderildi",
                        "reset_code": str(code),
                    },
                    200,
                )
        return ({"message": "E-posta kayıtlıysa sıfırlama kodu gönderildi"}, 200)

    def reset_password(self, data):
        """Consume a valid one-time reset code and replace the password hash."""
        email = self._email_from_contact(data.get("email") or data.get("contact"))
        code = str(data.get("code") or "").strip()
        password = data.get("password") or ""
        if not email or not code or not password:
            return ({"error": "email, code ve password zorunludur"}, 400)
        if len(password) < 8:
            return ({"error": "Parola en az 8 karakter olmalı"}, 400)
        user = db.users.find_one({"email": email})
        expires = user.get("reset_code_expires") if user else None
        if (
            not user
            or not user.get("reset_code_hash")
            or not expires
            or expires < datetime.now(UTC).replace(tzinfo=None)
            or not check_password_hash(user["reset_code_hash"], code)
        ):
            return ({"error": "Kod geçersiz veya süresi doldu"}, 400)
        db.users.update_one(
            {"_id": user["_id"]},
            {
                "$set": {"password_hash": generate_password_hash(password)},
                "$unset": {"reset_code_hash": "", "reset_code_expires": ""},
            },
        )
        return ({"message": "Şifre güncellendi"}, 200)

    def issue_email_verification(self, user, config, logger):
        """Create and send an email verification token."""
        token = secrets.token_urlsafe(32)
        now = datetime.now(UTC).replace(tzinfo=None)
        db.email_tokens.insert_one(
            {
                "user_id": str(user["_id"]),
                "token": token,
                "purpose": "email_verify",
                "created_at": now,
                "expires_at": now + timedelta(hours=24),
            }
        )
        base_url = config.get("PUBLIC_BASE_URL", "http://127.0.0.1:5000")
        verify_url = f"{base_url}/api/authentication/verify-email/{token}"
        try:
            from app.email_templates import send_email_verification

            send_email_verification(user["email"], user.get("name", ""), verify_url)
        except (ImportError, AttributeError):
            logger.exception("Dogrulama e-postasi gonderilemedi")
        return token

    def verify_email(self, token):
        """Consume an email verification token."""
        if not token:
            return ({"error": "Token gerekli"}, 400)
        record = db.email_tokens.find_one({"token": token, "purpose": "email_verify"})
        if not record:
            return ({"error": "Gecersiz veya kullanilmis dogrulama linki"}, 400)
        expires = record.get("expires_at")
        if expires and expires < datetime.now(UTC).replace(tzinfo=None):
            return ({"error": "Dogrulama linkinin suresi dolmus"}, 400)
        db.users.update_one(
            {"_id": ObjectId(record["user_id"])},
            {"$set": {"email_verified": True}},
        )
        db.email_tokens.delete_one({"_id": record["_id"]})
        return ({"message": "E-posta dogrulandi"}, 200)

    def current_user(self, user):
        """Serialize the authenticated user for the /me endpoint."""
        if not user:
            return ({"error": "Yetkisiz"}, 401)
        return (
            {
                "id": str(user["_id"]),
                "name": user.get("name"),
                "email": user.get("email"),
                "city": user.get("city"),
                "email_verified": user.get("email_verified", False),
            },
            200,
        )

    def resend_verification(self, data, config, logger):
        """Resend verification only for an unverified account."""
        email = str(data.get("email") or "").strip().lower()
        user = db.users.find_one({"email": email})
        if user and not user.get("email_verified"):
            # SMTP (ozellikle basarisiz baglantida) saniyeler surebilir: akis
            # e-postayi beklemez, gonderim arka plan parcacicigina devredilir.
            # issue_email_verification yalnizca db + config kullandigi icin
            # runner'da ek app context gerekmez.
            from app.email_templates import send_email_in_background

            send_email_in_background(
                self.issue_email_verification,
                user,
                config,
                logger,
                label="dogrulama-yeniden",
            )
        return (
            {"message": "Eger hesap dogrulanmadiysa dogrulama e-postasi gonderildi"},
            200,
        )

    def twofa_status(self, user):
        return ({"twofa_enabled": bool(user.get("twofa_enabled"))}, 200)

    def twofa_setup(self, user):
        if user.get("twofa_enabled"):
            return ({"error": "2FA zaten aktif. Önce devre dışı bırakın."}, 400)
        secret = two_factor.generate_secret()
        db.users.update_one(
            {"_id": user["_id"]}, {"$set": {"pending_2fa_secret": secret}}
        )
        uri = two_factor.provisioning_uri(user.get("email", ""), secret)
        return (
            {
                "secret": secret,
                "otpauth_uri": uri,
                "qr_data_uri": self._qr_data_uri(uri),
                "message": "Kodu authenticator uygulamanıza ekleyin ve /2fa/enable ile onaylayın.",
            },
            200,
        )

    def twofa_enable(self, user, data):
        if user.get("twofa_enabled"):
            return ({"error": "2FA zaten aktif."}, 400)
        secret = user.get("pending_2fa_secret")
        if not secret:
            return ({"error": "Önce /2fa/setup çağırın."}, 400)
        code = str(data.get("code") or "")
        if not two_factor.verify_code(secret, code):
            return ({"error": "Geçersiz doğrulama kodu"}, 401)
        plain_codes, hashed_codes = two_factor.generate_recovery_codes()
        db.users.update_one(
            {"_id": user["_id"]},
            {
                "$set": {
                    "twofa_secret": secret,
                    "twofa_enabled": True,
                    "twofa_recovery": hashed_codes,
                },
                "$unset": {"pending_2fa_secret": ""},  # nosec B105
                # gerekce: B105 - MongoDB $unset sozdizimi, bos string kasitli
            },
        )
        return (
            {
                "message": "2FA etkinleştirildi. Recovery kodlarını güvenli bir yerde saklayın.",
                "recovery_codes": plain_codes,
            },
            200,
        )

    def twofa_disable(self, user, data):
        if not user.get("twofa_enabled"):
            return ({"error": "2FA zaten kapalı."}, 400)
        code = str(data.get("code") or "")
        recovery = str(data.get("recovery_code") or "")
        ok = two_factor.verify_code(user.get("twofa_secret", ""), code)
        if not ok and recovery:
            ok = two_factor.consume_recovery_code(str(user["_id"]), recovery)
        if not ok:
            return ({"error": "Geçersiz kod"}, 401)
        fields = ("twofa_secret", "twofa_enabled", "twofa_recovery")
        db.users.update_one({"_id": user["_id"]}, {"$unset": dict.fromkeys(fields, "")})
        return ({"message": "2FA devre dışı bırakıldı."}, 200)
