"""
Session Management - Multi-device session kontrolü
"""

from datetime import datetime
from datetime import timedelta
from typing import Any
from typing import List
from typing import Optional
from typing import cast

from bson import ObjectId
from bson.errors import InvalidId
from flask import request

from app.database import db


def _coerce_user_id(user_id):
    """Return ObjectId for valid ids; otherwise keep the value unchanged.

    Production user ids are 24-char ObjectId strings. Legacy/tests may pass
    other identifiers; those must not crash the session layer with InvalidId.
    """
    if isinstance(user_id, ObjectId):
        return user_id
    try:
        return ObjectId(user_id)
    except (InvalidId, TypeError):
        return user_id


class Session:
    """Oturum modeli"""

    def __init__(
        self, user_id: str, token: str, device_info: dict[str, Any] | None = None
    ):
        self.user_id = user_id
        self.token = token
        self.device_info = device_info or {}
        self.created_at = datetime.now()
        self.last_active = datetime.now()
        self.is_active = True

    def to_dict(self) -> dict:
        return {
            "user_id": _coerce_user_id(self.user_id),
            "token": self.token,
            "device_info": self.device_info,
            "created_at": self.created_at,
            "last_active": self.last_active,
            "is_active": self.is_active,
            "ip_address": self.device_info.get("ip_address", ""),
            "user_agent": self.device_info.get("user_agent", ""),
            "device_id": self.device_info.get("device_id", ""),
        }


class SessionManager:
    """Oturum yönetimi"""

    MAX_SESSIONS_PER_USER = 5  # Kullanıcı başına maksimum oturum
    SESSION_TIMEOUT_HOURS = 24  # Oturum süresi

    @staticmethod
    def create_session(user_id: str, token: str) -> Session:
        """Yeni oturum oluştur"""
        # Maksimum oturum sayısını kontrol et
        active_count = db.sessions.count_documents(
            {"user_id": _coerce_user_id(user_id), "is_active": True}
        )

        # Eski oturumları kapat
        if active_count >= SessionManager.MAX_SESSIONS_PER_USER:
            SessionManager._close_oldest_session(user_id)

        # Device bilgilerini al
        device_info = {
            "ip_address": request.remote_addr,
            "user_agent": request.headers.get("User-Agent", ""),
            "device_id": request.headers.get("X-Device-ID", ""),
        }

        session = Session(user_id, token, device_info)

        # Kaydet
        db.sessions.insert_one(session.to_dict())

        return session

    @staticmethod
    def validate_session(token: str) -> Optional[dict]:
        """Oturumu doğrula"""
        session = db.sessions.find_one({"token": token, "is_active": True})

        if not session:
            return None

        # Süre kontrolü
        timeout = timedelta(hours=SessionManager.SESSION_TIMEOUT_HOURS)
        if datetime.now() - session["created_at"] > timeout:
            SessionManager.close_session(token)
            return None

        # Son aktif zamanını güncelle
        db.sessions.update_one(
            {"_id": session["_id"]}, {"$set": {"last_active": datetime.now()}}
        )

        return cast(Optional[dict], session)

    @staticmethod
    def close_session(token: str):
        """Oturumu kapat"""
        db.sessions.update_one(
            {"token": token},
            {"$set": {"is_active": False, "closed_at": datetime.now()}},
        )

    @staticmethod
    def close_all_sessions(user_id: str, except_token: str | None = None):
        """Kullanıcının tüm oturumlarını kapat"""
        query = {"user_id": _coerce_user_id(user_id), "is_active": True}

        if except_token:
            query["token"] = {"$ne": except_token}

        db.sessions.update_many(
            query, {"$set": {"is_active": False, "closed_at": datetime.now()}}
        )

    @staticmethod
    def get_active_sessions(user_id: str) -> List[dict]:
        """Kullanıcının aktif oturumlarını getir"""
        sessions = list(
            db.sessions.find(
                {"user_id": _coerce_user_id(user_id), "is_active": True}
            ).sort("last_active", -1)
        )

        # Hassas bilgileri çıkar
        for session in sessions:
            session.pop("token", None)
            session["_id"] = str(session["_id"])
            session["user_id"] = str(session["user_id"])

        return sessions

    @staticmethod
    def _close_oldest_session(user_id: str):
        """En eski oturumu kapat.

        MongoDB datetime'i MILISANIYE cozunurlugunde saklar; art arda
        olusturulan oturumlar ayni milisaniyeye duser ve tek basina
        `created_at` siralamasi belirsiz kalir (hangi oturumun "en eski"
        oldugu tie-break'e bagli olur). `_id` ikinci anahtar olunca ayni
        milisaniyedekiler de eklenme sirasiyla deterministik secilir.
        """
        oldest = db.sessions.find_one(
            {"user_id": _coerce_user_id(user_id), "is_active": True},
            sort=[("created_at", 1), ("_id", 1)],
        )

        if oldest:
            SessionManager.close_session(oldest["token"])

    @staticmethod
    def cleanup_expired_sessions():
        """Süresi geçmiş oturumları temizle"""
        timeout = timedelta(hours=SessionManager.SESSION_TIMEOUT_HOURS)
        cutoff = datetime.now() - timeout

        result = db.sessions.update_many(
            {"is_active": True, "created_at": {"$lt": cutoff}},
            {"$set": {"is_active": False, "closed_at": datetime.now()}},
        )

        return result.modified_count


# Token blacklist kontrolü
class TokenBlacklist:
    """Token karaliste yönetimi"""

    @staticmethod
    def add(token: str, expires_at: datetime):
        """Token'ı karalisteye ekle"""
        db.token_blacklist.insert_one(
            {"token": token, "expires_at": expires_at, "created_at": datetime.now()}
        )

    @staticmethod
    def is_blacklisted(token: str) -> bool:
        """Token karalistede mi?"""
        return db.token_blacklist.find_one({"token": token}) is not None

    @staticmethod
    def cleanup():
        """Süresi geçmiş kayıtları temizle"""
        db.token_blacklist.delete_many({"expires_at": {"$lt": datetime.now()}})


# Device fingerprinting
class DeviceFingerprint:
    """Device fingerprinting"""

    @staticmethod
    def generate_fingerprint() -> str:
        """Device fingerprint oluştur"""
        import hashlib

        components = [
            request.headers.get("User-Agent", ""),
            request.headers.get("Accept-Language", ""),
            request.headers.get("Accept-Encoding", ""),
            request.remote_addr or "",
        ]

        fingerprint = hashlib.sha256("|".join(components).encode()).hexdigest()[:16]
        return fingerprint

    @staticmethod
    def is_known_device(user_id: str, device_id: str) -> bool:
        """Tanınan device mı?"""
        return (
            db.sessions.find_one(
                {
                    "user_id": _coerce_user_id(user_id),
                    "device_info.device_id": device_id,
                }
            )
            is not None
        )
