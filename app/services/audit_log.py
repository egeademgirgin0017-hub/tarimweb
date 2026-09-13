"""Audit Log Service - Kritik islemleri kaydet."""

import logging
from datetime import UTC, datetime
from typing import Optional

logger = logging.getLogger(__name__)


class AuditLogger:
    """Kritik islemleri audit log olarak kaydeder."""

    @staticmethod
    def log(
        user_id: Optional[str],
        action: str,
        resource: str,
        resource_id: Optional[str] = None,
        details: Optional[dict] = None,
        ip_address: Optional[str] = None,
    ) -> dict:
        """Audit log kaydi olusturur.

        Args:
            user_id: Kullanici ID'si (Anonymous icin None)
            action: Aksiyon tipi (login, create, update, delete, etc.)
            resource: Kaynak tipi (farms, devices, sensors, etc.)
            resource_id: Kaynak ID'si (opsiyonel)
            details: Ekstra detaylar (opsiyonel)
            ip_address: IP adresi (opsiyonel)

        Returns:
            Log kaydi sozlugu
        """
        entry = {
            "user_id": str(user_id) if user_id else "anonymous",
            "action": action,
            "resource": resource,
            "resource_id": str(resource_id) if resource_id else None,
            "details": details or {},
            "ip_address": ip_address,
            "timestamp": datetime.now(UTC).isoformat(),
        }

        # Log level sec
        level = logging.INFO
        if action in ("delete", "admin_action"):
            level = logging.WARNING

        logger.log(level, "AUDIT: %s %s by %s", action, resource, entry["user_id"])

        # MongoDB'ye kaydet (asenkron)
        try:
            from app.database import db

            db.audit_logs.insert_one(entry)
        except Exception:
            # Audit log DB hatasi asil islemi engellemez
            pass

        return entry

    @staticmethod
    def get_user_logs(user_id: str, limit: int = 50) -> list:
        """Kullanicinin audit loglarini getir."""
        try:
            from app.database import db

            return list(
                db.audit_logs.find({"user_id": str(user_id)})
                .sort("timestamp", -1)
                .limit(limit)
            )
        except Exception:
            return []
