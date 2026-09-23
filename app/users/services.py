"""
Kullanıcı Servisi
=================
"""

from datetime import UTC
from datetime import datetime
from typing import Any
from typing import Dict
from typing import Optional
from typing import cast


class UserService:
    """Kullanıcı işlemlerini yöneten servis."""

    def __init__(self):
        self.users = {}

    def create_user(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """Kullanıcı oluştur."""
        user_id = str(len(self.users) + 1)
        now = datetime.now(UTC).replace(tzinfo=None)
        user = {
            "id": user_id,
            "username": data.get("username"),
            "email": data.get("email"),
            "first_name": data.get("first_name", ""),
            "last_name": data.get("last_name", ""),
            "phone": data.get("phone", ""),
            "role": data.get("role", "viewer"),
            "is_active": True,
            "is_verified": False,
            "two_factor_enabled": False,
            "created_at": now.isoformat(),
            "updated_at": now.isoformat(),
        }
        self.users[user_id] = user
        return user

    def get_user(self, user_id: str) -> Optional[Dict[str, Any]]:
        """Kullanıcı getir."""
        return cast(Optional[Dict[str, Any]], self.users.get(user_id))

    def get_user_by_email(self, email: str) -> Optional[Dict[str, Any]]:
        """E-posta ile kullanıcı getir."""
        for user in self.users.values():
            if user.get("email") == email:
                return cast(Dict[str, Any], user)
        return None

    def get_user_by_username(self, username: str) -> Optional[Dict[str, Any]]:
        """Kullanıcı adı ile kullanıcı getir."""
        for user in self.users.values():
            if user.get("username") == username:
                return cast(Dict[str, Any], user)
        return None

    def update_user(
        self, user_id: str, data: Dict[str, Any]
    ) -> Optional[Dict[str, Any]]:
        """Kullanıcı güncelle."""
        user = self.users.get(user_id)
        if not user:
            return None

        for key, value in data.items():
            if key in [
                "first_name",
                "last_name",
                "phone",
                "bio",
                "location",
                "avatar_url",
            ]:
                user[key] = value

        user["updated_at"] = datetime.now(UTC).replace(tzinfo=None).isoformat()
        return cast(Dict[str, Any], user)

    def delete_user(self, user_id: str) -> bool:
        """Kullanıcı sil."""
        if user_id in self.users:
            del self.users[user_id]
            return True
        return False

    def list_users(
        self,
        role: str | None = None,
        is_active: bool | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> Dict[str, Any]:
        """Kullanıcı listele."""
        users = list(self.users.values())

        if role:
            users = [u for u in users if u.get("role") == role]
        if is_active is not None:
            users = [u for u in users if u.get("is_active") == is_active]

        total = len(users)
        users = users[offset : offset + limit]

        return {"users": users, "total": total, "limit": limit, "offset": offset}

    def get_stats(self) -> Dict[str, Any]:
        """Kullanıcı istatistikleri."""
        users = list(self.users.values())
        return {
            "total_users": len(users),
            "active_users": sum(1 for u in users if u.get("is_active")),
            "new_users_today": 0,
            "new_users_week": 0,
            "users_by_role": {},
        }


user_service = UserService()
