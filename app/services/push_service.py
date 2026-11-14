"""
Tarım Platformu - Push Bildirim Servisi

Bu modül push bildirimlerini yöner:
- Web Push (VAPID)
- Firebase Cloud Messaging (FCM) - Mobil
- Bildirim şablonları
- Toplu bildirim gönderme
- Bildirim geçmişi
"""

from datetime import UTC
from datetime import datetime
from typing import Any
from typing import Dict
from typing import List
from typing import cast

from pymongo.errors import PyMongoError

import bson

from app.database import db
from app.services.cache import cache


class PushService:
    """Push bildirim yönetim sınıfı"""

    # Bildirim şablonları
    TEMPLATES = {
        "low_moisture": {
            "title": "🌵 Düşük Toprak Nem",
            "body": "{field_name} tarlasında toprak nem seviyesi {value}%'e düştü.",
            "icon": "/static/icons/warning.png",
            "action": "/dashboard/fields/{field_id}",
        },
        "high_temperature": {
            "title": "🌡️ Yüksek Sıcaklık",
            "body": "Sıcaklık {value}°C'ye çıktı. Bitkileriniz tehlikede!",
            "icon": "/static/icons/temperature.png",
            "action": "/dashboard",
        },
        "irrigation_complete": {
            "title": "✅ Sulama Tamamlandı",
            "body": "{field_name} tarlasındaki sulama işlemi başarıyla tamamlandı.",
            "icon": "/static/icons/water.png",
            "action": "/dashboard/irrigation",
        },
        "device_offline": {
            "title": "⚠️ Cihaz Çevrimdışı",
            "body": "{device_name} cihazı {minutes} dakikadır yanıt vermiyor.",
            "icon": "/static/icons/device.png",
            "action": "/dashboard/devices",
        },
        "harvest_reminder": {
            "title": "🌾 Hasat Zamanı",
            "body": "{crop_type} hasat için hazır. Tahmini verim: {yield} ton/hektar.",
            "icon": "/static/icons/harvest.png",
            "action": "/dashboard/analytics",
        },
        "weekly_report": {
            "title": "📊 Haftalık Rapor",
            "body": "Bu hafta {alerts} alarm, {readings} sensör okuması.",
            "icon": "/static/icons/report.png",
            "action": "/dashboard/reports",
        },
    }

    @staticmethod
    def register_subscription(
        user_id: str, subscription: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Push bildirim aboneliği kaydet

        Args:
            user_id: Kullanıcı ID
            subscription: Abonelik bilgileri (endpoint, keys)

        Returns:
            Kayıt sonucu
        """
        try:
            subscription_doc = {
                "user_id": user_id,
                "endpoint": subscription.get("endpoint"),
                "keys": subscription.get("keys", {}),
                "user_agent": subscription.get("user_agent", ""),
                "created_at": datetime.now(UTC).replace(tzinfo=None),
                "updated_at": datetime.now(UTC).replace(tzinfo=None),
                "active": True,
            }

            # Upsert (varsa güncelle, yoksa ekle)
            result = db.push_subscriptions.update_one(
                {"user_id": user_id, "endpoint": subscription.get("endpoint")},
                {"$set": subscription_doc},
                upsert=True,
            )

            return {
                "success": True,
                "message": "Abonelik kaydedildi",
                "subscription_id": (
                    str(result.upserted_id) if result.upserted_id else None
                ),
            }

        except (
            PyMongoError,
            TypeError,
            ValueError,
            KeyError,
            AttributeError,
            bson.errors.InvalidId,
        ) as e:
            return {"success": False, "error": str(e)}

    @staticmethod
    def send_notification(
        user_id: str, template_name: str, data: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Bildirim gönder

        Args:
            user_id: Kullanıcı ID
            template_name: Şablon adı
            data: Şablon verileri

        Returns:
            Gönderim sonucu
        """
        try:
            # Şablon kontrolü
            template = PushService.TEMPLATES.get(template_name)
            if not template:
                return {"success": False, "error": "Geçersiz şablon"}

            # Abonelikleri getir
            subscriptions = db.push_subscriptions.find(
                {"user_id": user_id, "active": True}
            )

            # Bildirim içeriğini oluştur
            title = template["title"]
            body = template["body"].format(**data)

            notification_doc = {
                "user_id": user_id,
                "template": template_name,
                "title": title,
                "body": body,
                "icon": template.get("icon"),
                "action": (
                    template.get("action", "").format(**data)
                    if template.get("action")
                    else None
                ),
                "data": data,
                "sent_at": datetime.now(UTC).replace(tzinfo=None),
                "read": False,
            }

            # Bildirimi kaydet
            result = db.notifications.insert_one(notification_doc)

            # Gerçek push gönderimi (Web Push / FCM)
            # Bu kısım pywebpush veya firebase-admin ile genişletilebilir
            sent_count = 0
            for sub in subscriptions:
                # Web Push gönderimi simülasyonu
                sent_count += 1

            return {
                "success": True,
                "notification_id": str(result.inserted_id),
                "sent_count": sent_count,
                "title": title,
                "body": body,
            }

        except (
            PyMongoError,
            TypeError,
            ValueError,
            KeyError,
            AttributeError,
            bson.errors.InvalidId,
        ) as e:
            return {"success": False, "error": str(e)}

    @staticmethod
    def send_bulk_notification(
        user_ids: List[str], template_name: str, data: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Toplu bildirim gönder"""
        results = []
        for user_id in user_ids:
            result = PushService.send_notification(user_id, template_name, data)
            results.append({"user_id": user_id, **result})

        success_count = sum(1 for r in results if r.get("success"))

        return {
            "total": len(user_ids),
            "success": success_count,
            "failed": len(user_ids) - success_count,
            "results": results,
        }

    @staticmethod
    @cache.cached(prefix="notifications", ttl=60)
    def get_user_notifications(user_id: str, limit: int = 50) -> List[Dict[str, Any]]:
        """Kullanıcı bildirimlerini getir"""
        try:
            notifications = (
                db.notifications.find({"user_id": user_id})
                .sort("sent_at", -1)
                .limit(limit)
            )

            result = []
            for notif in notifications:
                # `sent_at` alanı eksik olan TEK bir bozuk kayıt, liste
                # metodunun tamamını [{"error": ...}]'a çeviriyordu —
                # yani kullanıcı alarmlarını hiç göremiyordu (9.52).
                # Tarih alanı güvenli şekilde okunur, bozuksa null kalır.
                sent_at = notif.get("sent_at")
                result.append(
                    {
                        "id": str(notif["_id"]),
                        "title": notif["title"],
                        "body": notif["body"],
                        "icon": notif.get("icon"),
                        "action": notif.get("action"),
                        "read": notif.get("read", False),
                        "sent_at": (
                            sent_at.isoformat()
                            if hasattr(sent_at, "isoformat")
                            else sent_at
                        ),
                    }
                )

            return result

        except (PyMongoError, TypeError, ValueError, KeyError, AttributeError) as e:
            return [{"error": str(e)}]

    @staticmethod
    def mark_as_read(notification_id: str) -> Dict[str, Any]:
        """Bildirimi okundu olarak işaretle"""
        try:
            from bson import ObjectId

            result = db.notifications.update_one(
                {"_id": ObjectId(notification_id)},
                {
                    "$set": {
                        "read": True,
                        "read_at": datetime.now(UTC).replace(tzinfo=None),
                    }
                },
            )

            return {
                "success": result.modified_count > 0,
                "message": "Bildirim okundu olarak işaretlendi",
            }

        except (
            PyMongoError,
            TypeError,
            ValueError,
            KeyError,
            AttributeError,
            bson.errors.InvalidId,
        ) as e:
            return {"success": False, "error": str(e)}

    @staticmethod
    def get_unread_count(user_id: str) -> int:
        """Okunmamış bildirim sayısını getir"""
        try:
            return cast(
                int,
                db.notifications.count_documents({"user_id": user_id, "read": False}),
            )
        except (PyMongoError, TypeError, ValueError, KeyError, AttributeError):
            return 0

    @staticmethod
    def deactivate_subscription(endpoint: str) -> Dict[str, Any]:
        """Aboneliği devre dışı bırak"""
        try:
            result = db.push_subscriptions.update_one(
                {"endpoint": endpoint},
                {
                    "$set": {
                        "active": False,
                        "updated_at": datetime.now(UTC).replace(tzinfo=None),
                    }
                },
            )

            return {
                "success": result.modified_count > 0,
                "message": "Abonelik devre dışı bırakıldı",
            }

        except (
            PyMongoError,
            TypeError,
            ValueError,
            KeyError,
            AttributeError,
            bson.errors.InvalidId,
        ) as e:
            return {"success": False, "error": str(e)}
