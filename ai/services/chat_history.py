"""Kullaniciya bagli kalici AI sohbet gecmisi.

Kurallar:
- Tum kayitlar authenticated kullanici kimligiyle yazilir ve yalnizca ayni
  kullanici tarafindan okunur/silinir.
- Mesaj boyutu ve kullanici basina kayit sayisi sinirlidir.
- Token, API anahtari, parola ve onay tokeni benzeri sirlar kaydedilmeden
  maskelenir.
- Gecmisi temizlemek iki adimli, kullaniciya bagli ve tek kullanimlik onay
  tokeni gerektirir.
"""

from __future__ import annotations

import re
import secrets
from datetime import UTC
from datetime import datetime
from datetime import timedelta
from typing import Any

from ai.services.assistant_tools import ToolError
from ai.services.assistant_tools import confirmation_token_digest

COLLECTION = "ai_chat_history"
CONFIRMATION_COLLECTION = "ai_chat_history_confirmations"
MAX_MESSAGE_LENGTH = 2000
MAX_MESSAGES_PER_USER = 200
DEFAULT_HISTORY_LIMIT = 50
MAX_HISTORY_LIMIT = 100
PURGE_TTL_MINUTES = 5
_VALID_ROLES = {"user", "assistant"}

_SECRET_PATTERNS = (
    (re.compile(r"\bsk-[A-Za-z0-9_-]{16,}\b"), "[gizlendi]"),
    (
        re.compile(r"\bbearer\s+[A-Za-z0-9._~+/=-]{10,}", re.IGNORECASE),
        "Bearer [gizlendi]",
    ),
    (
        re.compile(
            r"\b(api[_-]?key|password|parola|sifre|şifre|secret|token)\b\s*[:=]\s*\S+",
            re.IGNORECASE,
        ),
        r"\1=[gizlendi]",
    ),
    # Uzun URL-safe tokenlar (onay tokeni dahil) duz metin olarak saklanmaz.
    # Yalnizca harflerden olusan uzun Turkce kelimeler maskelenmez; token
    # benzeri dizeler en az bir rakam, alt cizgi veya tire icerir.
    (
        re.compile(
            r"\b(?=[A-Za-z0-9_-]{32,}\b)(?=[A-Za-z0-9_-]*[0-9_-])"
            r"[A-Za-z0-9_-]{32,}\b"
        ),
        "[gizlendi]",
    ),
)


def _now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def _db_handle():
    """``app.database.db_instance``'i calisma zamaninda yukle.

    Ust duzey import ``app`` paketini (modul duzeyindeki ``create_app()`` ile)
    calistirip bu modulun tekrar import edilmesine yol acarak dongu
    olusturuyordu; erisim bu yuzden call-time'a ertelenir.
    """
    from app.database import db_instance

    return db_instance


def _collection():
    handle = _db_handle()
    if handle.db is None:
        raise ToolError("Veritabani baglantisi yok", 503)
    return handle.db[COLLECTION]


def _confirmation_collection():
    handle = _db_handle()
    if handle.db is None:
        raise ToolError("Veritabani baglantisi yok", 503)
    return handle.db[CONFIRMATION_COLLECTION]


def sanitize_text(text: Any) -> str:
    """Sirlari maskeleyip metni uzunluk sinirina getirir."""
    value = "" if text is None else str(text)
    for pattern, replacement in _SECRET_PATTERNS:
        value = pattern.sub(replacement, value)
    value = value.strip()
    if len(value) > MAX_MESSAGE_LENGTH:
        value = value[:MAX_MESSAGE_LENGTH] + "..."
    return value


def save_message(
    user_id: str, role: str, content: Any, tool: str | None = None
) -> None:
    """Tek bir sohbet mesajini kullaniciya bagli olarak kaydeder."""
    if role not in _VALID_ROLES:
        return
    text = sanitize_text(content)
    if not text:
        return
    collection = _collection()
    collection.insert_one(
        {
            "user_id": str(user_id),
            "role": role,
            "content": text,
            "tool": (str(tool)[:64] if tool else None),
            "created_at": _now(),
        }
    )
    count = collection.count_documents({"user_id": str(user_id)})
    if count > MAX_MESSAGES_PER_USER:
        excess = count - MAX_MESSAGES_PER_USER
        oldest = list(
            collection.find({"user_id": str(user_id)})
            .sort("created_at", 1)
            .limit(excess)
        )
        if oldest:
            collection.delete_many({"_id": {"$in": [doc["_id"] for doc in oldest]}})


def list_messages(
    user_id: str, limit: int = DEFAULT_HISTORY_LIMIT
) -> list[dict[str, Any]]:
    """Kullanicinin son mesajlarini eskiden yeniye dondurur."""
    try:
        limit = int(limit)
    except (TypeError, ValueError):
        limit = DEFAULT_HISTORY_LIMIT
    limit = min(max(limit, 1), MAX_HISTORY_LIMIT)

    docs = list(
        _collection()
        .find({"user_id": str(user_id)})
        .sort("created_at", -1)
        .limit(limit)
    )
    docs.reverse()
    return [
        {
            "role": doc.get("role"),
            "content": doc.get("content"),
            "tool": doc.get("tool"),
            "created_at": (
                doc["created_at"].isoformat() + "Z"
                if isinstance(doc.get("created_at"), datetime)
                else None
            ),
        }
        for doc in docs
    ]


def clear_messages(user_id: str) -> int:
    """Kullanicinin tum gecmisini siler; silinen kayit sayisini dondurur."""
    result = _collection().delete_many({"user_id": str(user_id)})
    return int(result.deleted_count)


def create_purge_confirmation(user_id: str) -> str:
    # Ham token yalnizca istemciye doner; DB'de yalnizca SHA-256 ozeti kalir.
    token = secrets.token_urlsafe(32)
    now = _now()
    _confirmation_collection().insert_one(
        {
            "_id": confirmation_token_digest(token),
            "user_id": str(user_id),
            "kind": "purge_history",
            "created_at": now,
            "expires_at": now + timedelta(minutes=PURGE_TTL_MINUTES),
            "used": False,
        }
    )
    return token


def consume_purge_confirmation(user_id: str, token: Any) -> None:
    if not isinstance(token, str) or not 10 <= len(token) <= 200:
        raise ToolError("Gecersiz onay tokeni", 400)
    collection = _confirmation_collection()
    digest = confirmation_token_digest(token)
    doc = collection.find_one({"_id": digest, "user_id": str(user_id)})
    if not doc:
        raise ToolError("Onay istegi bulunamadi", 404)
    if doc.get("used"):
        raise ToolError("Bu onay daha once kullanildi", 400)
    if doc.get("expires_at") and doc["expires_at"] < _now():
        raise ToolError("Onay suresi doldu", 400)
    result = collection.update_one(
        {"_id": digest, "user_id": str(user_id), "used": False},
        {"$set": {"used": True, "used_at": _now()}},
    )
    if result.modified_count != 1:
        raise ToolError("Bu onay daha once kullanildi", 400)
