"""
ESP32 Haberleşme Yönetimi.
Offline tamponu, haberleşme yöntemi seçimi, senkronizasyon lojisi.
"""

import logging
from datetime import datetime
from datetime import timedelta
from enum import Enum
from typing import Any
from typing import Dict
from typing import List
from typing import Optional
from typing import cast

from pymongo.errors import PyMongoError

from app.database import db
from app.iot.models import CommunicationMethod
from app.iot.models import LocalBufferEntry

logger = logging.getLogger(__name__)


class CommunicationManager:
    """
    Haberleşme yönetim sistemi.
    - Yöntemi seçimi (Wi-Fi > GSM > LoRa > Uydu > Yerel)
    - Offline tamponu
    - Senkronizasyon
    """

    # Varsayılan haberleşme öncelikleri
    DEFAULT_PRIORITY = [
        CommunicationMethod.WIFI,
        CommunicationMethod.GSM,
        CommunicationMethod.LORA,
        CommunicationMethod.SATELLITE,
        CommunicationMethod.LOCAL_STORAGE,
    ]

    @staticmethod
    def get_communication_priority(device_id: str) -> List[CommunicationMethod]:
        """Cihazın haberleşme yöntemi önceliğini getir."""
        try:
            config = db.communication_config.find_one({"device_id": device_id})
            if config:
                return cast(
                    List[CommunicationMethod],
                    config.get("priority_order", CommunicationManager.DEFAULT_PRIORITY),
                )
        except (PyMongoError, TypeError, ValueError, KeyError, AttributeError) as e:
            logger.error(f"Error getting communication priority: {e}")

        return CommunicationManager.DEFAULT_PRIORITY

    @staticmethod
    def select_best_method(
        device_id: str, available_methods: List[CommunicationMethod]
    ) -> Optional[CommunicationMethod]:
        """
        En iyi haberleşme yöntemini seç.
        Cihazın tercih sırasına göre en yüksek öncelikli kullanılabilir yöntemi döndür.
        """
        priority = CommunicationManager.get_communication_priority(device_id)

        for method in priority:
            if method in available_methods:
                logger.info(
                    f"Device {device_id}: Selected communication method {method}"
                )
                return method

        logger.warning(
            f"Device {device_id}: No suitable communication method available"
        )
        return CommunicationMethod.LOCAL_STORAGE

    @staticmethod
    def buffer_offline_data(
        device_id: str,
        farm_id: str,
        data_type: str,
        data: Dict[str, Any],
        priority: int = 0,
    ) -> str:
        """
        İnternet olmadığında veriyi yerel tampona al.

        Args:
            device_id: Cihaz kimliği
            farm_id: Farm kimliği
            data_type: "measurement" veya "event"
            data: Gönderilecek veri
            priority: 0=normal, 1=kritik (acil event)

        Returns:
            Tampon girdisi ID'si
        """
        try:
            buffer_entry = {
                "device_id": device_id,
                "farm_id": farm_id,
                "data_type": data_type,
                "data": data,
                "created_at": datetime.utcnow(),
                "attempted_sync_count": 0,
                "last_sync_attempt": None,
                "priority": priority,
            }

            result = db.local_buffer.insert_one(buffer_entry)
            logger.info(
                f"Device {device_id}: Data buffered locally ({data_type}, priority={priority})"
            )
            return str(result.inserted_id)

        except (PyMongoError, TypeError, ValueError, KeyError, AttributeError) as e:
            logger.error(f"Error buffering offline data: {e}")
            raise

    @staticmethod
    def get_pending_buffer_data(
        device_id: str, limit: int = 100
    ) -> List[Dict[str, Any]]:
        """
        Senkronize edilmemiş tamponda tutulan verileri getir.
        Kritik olaylar önce gelir.
        """
        try:
            pending = list(
                db.local_buffer.find({"device_id": device_id})
                .sort([("priority", -1), ("created_at", 1)])
                .limit(limit)
            )

            for item in pending:
                item["_id"] = str(item["_id"])

            return pending

        except (PyMongoError, TypeError, ValueError, KeyError, AttributeError) as e:
            logger.error(f"Error getting pending buffer data: {e}")
            return []

    @staticmethod
    def mark_buffer_synced(
        buffer_entry_id: str, device_id: str, successfully_synced: bool = True
    ) -> bool:
        """
        Tampon gridsinin senkronizasyon durumunu güncelle.
        """
        try:
            if successfully_synced:
                db.local_buffer.delete_one({"_id": buffer_entry_id})
                logger.info(
                    f"Device {device_id}: Buffer entry {buffer_entry_id} marked synced"
                )
            else:
                db.local_buffer.update_one(
                    {"_id": buffer_entry_id},
                    {
                        "$inc": {"attempted_sync_count": 1},
                        "$set": {"last_sync_attempt": datetime.utcnow()},
                    },
                )
                logger.warning(
                    f"Device {device_id}: Buffer entry {buffer_entry_id} sync failed, retrying..."
                )

            return True

        except (PyMongoError, TypeError, ValueError, KeyError, AttributeError) as e:
            logger.error(f"Error marking buffer synced: {e}")
            return False

    @staticmethod
    def get_buffer_stats(device_id: str) -> Dict[str, Any]:
        """
        Cihazın tamponu istatistikleri.
        Web paneli kaç veri beklediğini görmek için kullanır.
        """
        try:
            buffer_data = db.local_buffer.find({"device_id": device_id})
            total = 0
            critical_count = 0
            normal_count = 0
            oldest_entry = None

            for entry in buffer_data:
                total += 1
                if entry.get("priority", 0) == 1:
                    critical_count += 1
                else:
                    normal_count += 1

                if oldest_entry is None or entry["created_at"] < oldest_entry:
                    oldest_entry = entry["created_at"]

            return {
                "total_pending": total,
                "critical_events": critical_count,
                "normal_measurements": normal_count,
                "oldest_entry_age_hours": (
                    (datetime.utcnow() - oldest_entry).total_seconds() / 3600
                    if oldest_entry
                    else 0
                ),
            }

        except (PyMongoError, TypeError, ValueError, KeyError, AttributeError) as e:
            logger.error(f"Error getting buffer stats: {e}")
            return {
                "total_pending": 0,
                "critical_events": 0,
                "normal_measurements": 0,
            }

    @staticmethod
    def cleanup_old_buffer_entries(device_id: str, retention_days: int = 7) -> int:
        """
        Çok eski tampon verilerini temizle.
        Örn: 7 gün boyunca senkronize edilemeyen veriler silinir.
        """
        try:
            cutoff_date = datetime.utcnow() - timedelta(days=retention_days)
            result = db.local_buffer.delete_many(
                {"device_id": device_id, "created_at": {"$lt": cutoff_date}}
            )

            logger.info(
                f"Device {device_id}: Cleaned up {result.deleted_count} old buffer entries"
            )
            return cast(int, result.deleted_count)

        except (PyMongoError, TypeError, ValueError, KeyError, AttributeError) as e:
            logger.error(f"Error cleaning up buffer entries: {e}")
            return 0


class SyncManager:
    """
    Senkronizasyon yönetimi.
    Duplicate kayıtları önleme, batch işleme, state tracking.
    """

    @staticmethod
    def check_duplicate(
        device_id: str, packet_id: str, data_type: str = "measurement"
    ) -> bool:
        """
        Aynı packet_id'nin daha önce senkronize edilip edilmediğini kontrol et.
        Tekrar gönderilen paketleri tespit eder.
        """
        try:
            if data_type == "measurement":
                exists = db.sensor_data.find_one(
                    {"device_id": device_id, "packet_id": packet_id}
                )
            elif data_type == "event":
                exists = db.critical_events.find_one(
                    {"device_id": device_id, "event_id": packet_id}
                )
            else:
                return False

            return exists is not None

        except (PyMongoError, TypeError, ValueError, KeyError, AttributeError) as e:
            logger.error(f"Error checking duplicate: {e}")
            return False

    @staticmethod
    def record_sync_attempt(
        device_id: str,
        farm_id: str,
        sync_id: str,
        measurements_count: int,
        events_count: int,
        status: str,
        failed_ids: List[str] | None = None,
    ) -> bool:
        """
        Senkronizasyon denemesini kayıt et.
        Başarılı/başarısız senkronizasyonları trace et.
        """
        try:
            sync_record = {
                "sync_id": sync_id,
                "device_id": device_id,
                "farm_id": farm_id,
                "measurements_count": measurements_count,
                "events_count": events_count,
                "status": status,  # "success", "partial", "failed"
                "failed_ids": failed_ids or [],
                "timestamp": datetime.utcnow(),
            }

            db.sync_history.insert_one(sync_record)
            logger.info(
                f"Device {device_id}: Sync attempt recorded (status={status}, measurements={measurements_count}, events={events_count})"
            )
            return True

        except (PyMongoError, TypeError, ValueError, KeyError, AttributeError) as e:
            logger.error(f"Error recording sync attempt: {e}")
            return False

    @staticmethod
    def get_sync_status(device_id: str) -> Dict[str, Any]:
        """
        Cihazın senkronizasyon durumunu getir.
        Web paneli cihazın eşitleme halini görmek için kullanır.
        """
        try:
            # Son senkronizasyon denemesi
            last_sync = db.sync_history.find_one(
                {"device_id": device_id}, sort=[("timestamp", -1)]
            )

            # Bekleyen veriler
            pending_count = db.local_buffer.count_documents({"device_id": device_id})

            return {
                "device_id": device_id,
                "last_sync": last_sync,
                "pending_data_count": pending_count,
                "needs_sync": pending_count > 0,
            }

        except (PyMongoError, TypeError, ValueError, KeyError, AttributeError) as e:
            logger.error(f"Error getting sync status: {e}")
            return {
                "device_id": device_id,
                "last_sync": None,
                "pending_data_count": 0,
            }
