"""
Notification Intelligence - Smart notification delivery with rate limiting and prioritization.
"""
import logging
from datetime import datetime, timedelta
from typing import Optional
from enum import Enum

from app.database import db

logger = logging.getLogger(__name__)


class NotificationPriority(Enum):
    CRITICAL = 1    # Immediate: device offline, critical alerts
    HIGH = 2        # Within 5 min: irrigation complete, sensor anomalies
    NORMAL = 3      # Within 30 min: daily summary, weather updates
    LOW = 4         # Within 2 hours: tips, recommendations


class NotificationIntelligence:
    """Smart notification delivery with deduplication and rate limiting."""
    
    COOLDOWN_MINUTES = {
        NotificationPriority.CRITICAL: 0,
        NotificationPriority.HIGH: 5,
        NotificationPriority.NORMAL: 30,
        NotificationPriority.LOW: 120,
    }
    
    @classmethod
    def should_send(cls, user_id: str, notification_type: str,
                   priority: NotificationPriority) -> bool:
        """Check if notification should be sent (deduplication and cooldown)."""
        cooldown = cls.COOLDOWN_MINUTES[priority]
        
        if cooldown == 0:
            return True
        
        cutoff = datetime.utcnow() - timedelta(minutes=cooldown)
        
        recent = db.notifications.find_one({
            "user_id": user_id,
            "type": notification_type,
            "created_at": {"$gte": cutoff}
        })
        
        return recent is None
    
    @classmethod
    def create_notification(cls, user_id: str, title: str, message: str,
                           notification_type: str,
                           priority: NotificationPriority = NotificationPriority.NORMAL,
                           data: Optional[dict] = None,
                           force: bool = False) -> Optional[dict]:
        """Create a notification if it passes deduplication rules."""
        if not force and not cls.should_send(user_id, notification_type, priority):
            logger.debug(f"Notification suppressed (cooldown): {notification_type} for user {user_id}")
            return None
        
        notification = {
            "user_id": user_id,
            "title": title,
            "message": message,
            "type": notification_type,
            "priority": priority.name,
            "data": data or {},
            "read": False,
            "created_at": datetime.utcnow(),
        }
        
        result = db.notifications.insert_one(notification)
        notification["_id"] = result.inserted_id
        
        logger.info(f"Notification created: {notification_type} for user {user_id} ({priority.name})")
        return notification
    
    @classmethod
    def get_unread(cls, user_id: str, limit: int = 50) -> list:
        """Get unread notifications for a user."""
        return list(db.notifications.find(
            {"user_id": user_id, "read": False}
        ).sort("created_at", -1).limit(limit))
    
    @classmethod
    def get_all(cls, user_id: str, skip: int = 0, limit: int = 50,
               notification_type: Optional[str] = None) -> list:
        """Get all notifications with pagination."""
        query = {"user_id": user_id}
        if notification_type:
            query["type"] = notification_type
        
        return list(db.notifications.find(query).sort(
            "created_at", -1
        ).skip(skip).limit(limit))
    
    @classmethod
    def mark_read(cls, notification_id: str, user_id: str) -> bool:
        """Mark a notification as read."""
        result = db.notifications.update_one(
            {"_id": notification_id, "user_id": user_id},
            {"$set": {"read": True, "read_at": datetime.utcnow()}}
        )
        return result.modified_count > 0
    
    @classmethod
    def mark_all_read(cls, user_id: str) -> int:
        """Mark all notifications as read."""
        result = db.notifications.update_many(
            {"user_id": user_id, "read": False},
            {"$set": {"read": True, "read_at": datetime.utcnow()}}
        )
        return result.modified_count
    
    @classmethod
    def get_unread_count(cls, user_id: str) -> int:
        """Get count of unread notifications."""
        return db.notifications.count_documents({
            "user_id": user_id, "read": False
        })
    
    @classmethod
    def trim_old_notifications(cls, days: int = 90) -> int:
        """Remove old read notifications."""
        cutoff = datetime.utcnow() - timedelta(days=days)
        result = db.notifications.delete_many({
            "read": True,
            "created_at": {"$lt": cutoff}
        })
        logger.info(f"Trimmed {result.deleted_count} old notifications")
        return result.deleted_count
