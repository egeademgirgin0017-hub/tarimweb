"""
TOPRAK - TOTP tabanlı İki Adımlı Doğrulama (2FA) servisi.

Google Authenticator / Authy vb. uyumlu. Kullanım akışı:
  1) POST /2fa/setup    -> secret üretilir (pending), otpauth URI dönülür
  2) POST /2fa/enable   -> ilk kod doğrulanır, hesap aktifleşir + recovery kodlar
  3) Login              -> twofa_enabled kullanıcıdan totp_code veya recovery_code istenir
  4) POST /2fa/disable  -> mevcut kod ile devre dışı bırakılır
"""

import hashlib
import secrets
from typing import Optional

import pyotp
from bson import ObjectId
from bson.errors import InvalidId

from app.database import db

RECOVERY_CODE_COUNT = 8
ISSUER_NAME = "TOPRAK"


def generate_secret() -> str:
    """Yeni TOTP secret üretir."""
    return pyotp.random_base32()


def provisioning_uri(email: str, secret: str) -> str:
    """Authenticator uygulaması için otpauth:// URI üretir."""
    totp = pyotp.TOTP(secret)
    return totp.provisioning_uri(name=email, issuer_name=ISSUER_NAME)


def verify_code(secret: str, code: str, valid_window: int = 1) -> bool:
    """TOTP kodunu doğrular (±30sn tolerans)."""
    if not secret or not code:
        return False
    clean = code.strip().replace(" ", "")
    if not clean.isdigit() or len(clean) != 6:
        return False
    return bool(pyotp.TOTP(secret).verify(clean, valid_window=valid_window))


# --- Recovery kodları -------------------------------------------------------


def _hash_recovery(code: str) -> str:
    return hashlib.sha256(code.strip().lower().encode("utf-8")).hexdigest()


def generate_recovery_codes() -> tuple[list[str], list[str]]:
    """Recovery kodları üretir; (açık liste, hash'li liste) döner."""
    plain = [
        "-".join(secrets.token_hex(2) for _ in range(2))
        for _ in range(RECOVERY_CODE_COUNT)
    ]
    return plain, [_hash_recovery(c) for c in plain]


def consume_recovery_code(user_id: str, code: str) -> bool:
    """Recovery kodunu doğrular ve kullanıldıysa listeden çıkarır (tek kullanım)."""
    if not code:
        return False
    hashed = _hash_recovery(code)
    # JWT payload'lardaki user_id string gelir; DB'de ObjectId aranır.
    query_id: object
    try:
        query_id = ObjectId(user_id)
    except (InvalidId, TypeError):
        query_id = user_id
    result = db.users.update_one(
        {"_id": query_id, "twofa_recovery": hashed},
        {"$pull": {"twofa_recovery": hashed}},
    )
    return bool(result.modified_count == 1)


def pending_secret_for(user_id: str) -> Optional[str]:
    projection = ("pending_2fa_secret",)
    user = db.users.find_one({"_id": user_id}, projection=projection)
    return user.get("pending_2fa_secret") if user else None
