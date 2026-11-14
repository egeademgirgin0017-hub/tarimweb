"""
Veri Toplama Servisi
====================
Sensör verilerini MongoDB'den toplar ve eğitim verisi hazırlar.
"""

import os
from datetime import UTC
from datetime import datetime
from datetime import timedelta

try:
    from pymongo import MongoClient
    from pymongo.errors import PyMongoError

    HAS_MONGO = True
except ImportError:
    HAS_MONGO = False


class DataCollector:
    """Sensör verisi toplayıcı."""

    def __init__(self):
        self.client = None
        self.db = None
        if HAS_MONGO:
            try:
                uri = os.getenv("MONGO_URI", "mongodb://localhost:27017")
                self.client = MongoClient(uri, serverSelectionTimeoutMS=2000)
                db_name = os.getenv("MONGO_DB_NAME", "tarim_platform")
                self.db = self.client[db_name]
            except (PyMongoError, OSError, TypeError, ValueError):
                pass

    def get_sensor_history(self, device_id: str, hours: int = 24) -> list:
        """
        Cihazın son N saatlik sensör verisini getir.

        Args:
            device_id: Cihaz ID
            hours: Kaç saatlik veri

        Returns:
            Sensör okumaları listesi
        """
        if self.db is None:
            return []

        since = datetime.now(UTC) - timedelta(hours=hours)

        # 9.34: KANONİK şema: `sensor_readings` satırları cihaz kimliğini
        # `metadata.device_id` altında tutar (bkz. app/iot/routes.py:204).
        # Eski hâlde `{"device_id": device_id}` aranıyordu → **hiçbir kayıt
        # bulunamıyordu**, yani tüm ML beslemesi sessizce boş geliyordu.
        readings = self.db.sensor_readings.find(
            {"metadata.device_id": device_id, "timestamp": {"$gte": since}}
        ).sort("timestamp", -1)

        return list(readings)

    def get_all_devices(self) -> list:
        """Tüm cihazları getir.

        9.34: projeksiyon `{"device_id": 1, ...}` istiyordu ama gerçek
        yazıcı (`app/devices/service.py`) `device_id`'yi **`_id` den üretiyor**
        (9.25'te bulunan "aynı koleksiyonda 3 şema" hastalığının devamı).
        Sonuç: dönen belgede `device_id` anahtarı **hiç yoktu** ve
        `ai/api/dashboard.py` `device["device_id"]` okuduğu için **500**
        fırlatıyordu. Artık kimlik `_id`'den kanonik `device_id` alanına
        taşınıyor; eksikse boş string.

        `_id` her zaman dahil edilir: projeksiyon kullanılmasa bile
        kanonik kimlik kaynağıdır.
        """
        if self.db is None:
            return []

        cihazlar = []
        for cihaz in self.db.devices.find({}, {"_id": 1, "name": 1}):
            kimlik = cihaz.get("device_id") or str(cihaz.get("_id", ""))
            cihazlar.append({**cihaz, "device_id": kimlik})
        return cihazlar

    def prepare_training_data(self, days: int = 30) -> dict:
        """
        Eğitim verisi hazırla.

        Args:
            days: Kaç günlük veri kullanılacak

        Returns:
            Eğitim verisi dict'i
        """
        if self.db is None:
            return {"error": "MongoDB bağlantısı yok"}

        since = datetime.now(UTC) - timedelta(days=days)

        pipeline = [
            {"$match": {"timestamp": {"$gte": since}}},
            {
                "$group": {
                    "_id": "$metadata.device_id",
                    "avg_moisture": {"$avg": "$soil_moisture"},
                    "avg_temp": {"$avg": "$temperature"},
                    "avg_humidity": {"$avg": "$humidity"},
                    "readings": {"$sum": 1},
                }
            },
        ]

        results = list(self.db.sensor_readings.aggregate(pipeline))

        return {
            "device_count": len(results),
            "total_readings": sum(r["readings"] for r in results),
            "data": results,
        }

    def export_dataset(self, days: int = 30, format: str = "json") -> dict:
        """Eski tarım verilerinden dataset oluştur ve dışa aktar.

        Args:
            days: Kaç günlük veri kullanılacak
            format: Output format ("json" veya "csv")

        Returns:
            Dict with export status and data summary
        """
        if self.db is None:
            return {"error": "MongoDB bağlantısı yok"}

        since = datetime.now(UTC) - timedelta(days=days)

        # Tüm sensor_readings topla (device_id'li verilere göre grupla)
        pipeline = [
            {"$match": {"timestamp": {"$gte": since}}},
            {
                "$project": {
                    "device_id": "$metadata.device_id",
                    "timestamp": 1,
                    "soil_moisture": 1,
                    "temperature": 1,
                    "humidity": 1,
                    "light": 1,
                    "status": 1,
                }
            },
            {"$sort": {"timestamp": -1}},
        ]

        results = list(self.db.sensor_readings.aggregate(pipeline))

        # Veriyi device_id ve timestamp'e göre organize et
        organized: dict[str, list[dict]] = {}
        for record in results:
            device_id = record.get("device_id", "unknown")
            timestamp = record.get("timestamp")
            if device_id not in organized:
                organized[device_id] = []
            organized[device_id].append(
                {
                    "timestamp": timestamp.isoformat() if timestamp else None,
                    "soil_moisture": record.get("soil_moisture"),
                    "temperature": record.get("temperature"),
                    "humidity": record.get("humidity"),
                    "light": record.get("light"),
                    "status": record.get("status"),
                }
            )

        total_records = sum(len(v) for v in organized.values())

        return {
            "device_count": len(organized),
            "total_records": total_records,
            "period_days": days,
            "format": format,
            "data": organized,
        }

    def save_prediction(self, device_id: str, prediction: dict):
        """Tahmin sonucunu kaydet."""
        if self.db is None:
            return

        record = {
            "device_id": device_id,
            "prediction": prediction,
            "timestamp": datetime.now(UTC),
        }

        self.db.ai_predictions.insert_one(record)

    def get_predictions(self, device_id: str, limit: int = 50) -> list:
        """Tahmin geçmişini getir."""
        if self.db is None:
            return []

        predictions = (
            self.db.ai_predictions.find({"device_id": device_id})
            .sort("timestamp", -1)
            .limit(limit)
        )

        return list(predictions)
