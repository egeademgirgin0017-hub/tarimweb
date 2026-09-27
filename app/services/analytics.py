"""
Advanced Analytics - Time-series aggregation ve custom reports
"""

from datetime import datetime
from datetime import timedelta
from typing import Optional

from bson import ObjectId

from app.database import db
from app.utilities import parse_object_id


class AnalyticsService:
    """Gelişmiş analitik servisi"""

    @staticmethod
    def _audit_user_filter(user_id) -> dict:
        """`audit_logs.user_id` filtresi — yazıcı **ObjectId** kullanıyor.

        `AuditLogger.log` (services/audit.py:39) `ObjectId(user_id)` yazıyor;
        filtre string yazınca **her zaman 0 sonuç** dönüyordu (sessiz boş).
        Geçersiz kimlikte string denenir (test fabrikaları böyle yazıyor).
        """
        oid = parse_object_id(user_id)
        return {"user_id": oid if oid is not None else str(user_id)}

    @staticmethod
    def get_user_activity(user_id: str, days: int = 30) -> dict:
        """Kullanıcı aktivite özeti"""
        start_date = datetime.now() - timedelta(days=days)

        pipeline = [
            {
                "$match": {
                    **AnalyticsService._audit_user_filter(user_id),
                    "timestamp": {"$gte": start_date},
                }
            },
            {
                "$group": {
                    "_id": {
                        "date": {
                            "$dateToString": {
                                "format": "%Y-%m-%d",
                                "date": "$timestamp",
                            }
                        },
                        "action": "$action",
                    },
                    "count": {"$sum": 1},
                }
            },
            {"$sort": {"_id.date": 1}},
        ]

        results = list(db.audit_logs.aggregate(pipeline))

        # Günlük toplam
        daily_totals: dict[str, int] = {}
        for r in results:
            date = r["_id"]["date"]
            daily_totals[date] = daily_totals.get(date, 0) + r["count"]

        return {
            "period": f"{days} days",
            "total_actions": sum(daily_totals.values()),
            "daily_average": sum(daily_totals.values()) / days if days > 0 else 0,
            "daily_breakdown": daily_totals,
            "top_actions": AnalyticsService._get_top_actions(user_id, days, limit=10),
        }

    @staticmethod
    def _get_top_actions(user_id: str, days: int, limit: int = 10) -> list:
        """En çok yapılan aksiyonlar"""
        start_date = datetime.now() - timedelta(days=days)

        pipeline = [
            {
                "$match": {
                    **AnalyticsService._audit_user_filter(user_id),
                    "timestamp": {"$gte": start_date},
                }
            },
            {"$group": {"_id": "$action", "count": {"$sum": 1}}},
            {"$sort": {"count": -1}},
            {"$limit": limit},
        ]

        return list(db.audit_logs.aggregate(pipeline))

    @staticmethod
    def get_farm_analytics(farm_id: str, metric: str = "all") -> dict:
        """Çiftlik analitikleri"""
        farm_oid = parse_object_id(farm_id)
        if not farm_oid:
            return {"error": "Invalid farm_id"}
        farm = db.farms.find_one({"_id": farm_oid})
        if not farm:
            return {"error": "Farm not found"}

        analytics = {
            "farm_id": farm_id,
            "farm_name": farm.get("name", "Unknown"),
            "period": "30 days",
        }

        # Sensör verileri özeti
        if metric in ("all", "sensors"):
            analytics["sensors"] = AnalyticsService._get_sensor_summary(farm_id)

        # Sulama istatistikleri
        if metric in ("all", "irrigation"):
            analytics["irrigation"] = AnalyticsService._get_irrigation_stats(farm_id)

        # Verim analizi
        if metric in ("all", "yield"):
            analytics["yield"] = AnalyticsService._get_yield_analysis(farm_id)

        return analytics

    @staticmethod
    def _get_sensor_summary(farm_id: str) -> dict:
        """Sensör verileri özeti"""
        # Okumalar `sensor_readings`te ve cihaz bazlıdır; `sensor_data`da
        # sensor_type/value satırları hiç oluşmuyor. Çiftlik → cihaz köprüsü
        # kurulup gerçek geniş alanlar üzerinden özetlenir.
        farm_oid = parse_object_id(farm_id)
        if not farm_oid:
            return {}

        device_ids = [
            d["device_id"]
            for d in db.devices.find(
                {"farm_id": str(farm_oid), "device_id": {"$type": "string"}}
            )
            if d.get("device_id")
        ]
        if not device_ids:
            return {}

        pipeline = [
            {"$match": {"metadata.device_id": {"$in": device_ids}}},
            {
                "$group": {
                    "_id": None,
                    "avg_value": {"$avg": "$soil_moisture"},
                    "min_value": {"$min": "$soil_moisture"},
                    "max_value": {"$max": "$soil_moisture"},
                    "count": {"$sum": 1},
                }
            },
        ]

        results = list(db.sensor_readings.aggregate(pipeline))
        return {"soil_moisture": results[0]} if results else {}

    @staticmethod
    def _get_irrigation_stats(farm_id: str) -> dict:
        """Sulama istatistikleri"""
        # `farm_id` dışarıdan string gelir; doğrudan ObjectId() çevirmek
        # geçersiz değerde InvalidId -> 500 fırlatıyordu. Ayrıca kayıtlar
        # kimliği STRING saklıyor (irrigation/service.py:164).
        farm_oid = parse_object_id(farm_id)
        if not farm_oid:
            return {}
        start_date = datetime.now() - timedelta(days=30)

        pipeline = [
            {
                "$match": {
                    "farm_id": str(farm_oid),
                    "timestamp": {"$gte": start_date},
                }
            },
            {
                "$group": {
                    "_id": None,
                    "total_water": {"$sum": "$water_amount"},
                    "total_duration": {"$sum": "$duration"},
                    "session_count": {"$sum": 1},
                    "avg_water_per_session": {"$avg": "$water_amount"},
                }
            },
        ]

        results = list(db.irrigation_logs.aggregate(pipeline))
        return results[0] if results else {}

    @staticmethod
    def _get_yield_analysis(farm_id: str) -> dict:
        """Verim analizi"""
        farm_oid = parse_object_id(farm_id)
        if not farm_oid:
            return {}
        pipeline = [
            {"$match": {"farm_id": str(farm_oid)}},
            {
                "$group": {
                    "_id": "$crop_type",
                    "total_yield": {"$sum": "$yield_amount"},
                    "avg_yield_per_hectare": {"$avg": "$yield_per_hectare"},
                    "harvest_count": {"$sum": 1},
                }
            },
        ]

        results = list(db.harvests.aggregate(pipeline))
        return {r["_id"]: r for r in results}

    @staticmethod
    def get_time_series_data(
        collection: str,
        field: str,
        start_date: datetime,
        end_date: datetime,
        interval: str = "day",
        filters: Optional[dict] = None,
    ) -> list:
        """Time-series veri toplama"""
        date_format = {
            "hour": "%Y-%m-%d-%H",
            "day": "%Y-%m-%d",
            "week": "%Y-%W",
            "month": "%Y-%m",
        }.get(interval, "%Y-%m-%d")

        match_stage = {"timestamp": {"$gte": start_date, "$lte": end_date}}

        if filters:
            match_stage.update(filters)

        pipeline = [
            {"$match": match_stage},
            {
                "$group": {
                    "_id": {
                        "$dateToString": {"format": date_format, "date": "$timestamp"}
                    },
                    "value": {"$avg": f"${field}"},
                    "count": {"$sum": 1},
                }
            },
            {"$sort": {"_id": 1}},
        ]

        return list(db[collection].aggregate(pipeline))  # type: ignore[index]

    @staticmethod
    def generate_report(user_id: str, report_type: str = "summary") -> dict:
        """Özel rapor oluştur"""
        user = db.users.find_one({"_id": ObjectId(user_id)})
        if not user:
            return {"error": "User not found"}

        farms = list(db.farms.find({"user_id": str(user_id)}))

        report = {
            "user_id": user_id,
            "user_name": user.get("name", "Unknown"),
            "report_type": report_type,
            "generated_at": datetime.now().isoformat(),
            "farm_count": len(farms),
            "farms": [],
        }

        for farm in farms:
            farm_report = {
                "farm_id": str(farm["_id"]),
                "farm_name": farm.get("name", "Unknown"),
                "analytics": AnalyticsService.get_farm_analytics(str(farm["_id"])),
            }
            report["farms"].append(farm_report)

        return report
