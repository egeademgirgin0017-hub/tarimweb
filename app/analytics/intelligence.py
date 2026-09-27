"""
Analytics Intelligence - Smart insights and recommendations for farming.
"""

import logging
from datetime import UTC
from datetime import datetime
from datetime import timedelta

from app.database import db
from app.utilities import parse_object_id

logger = logging.getLogger(__name__)


class AnalyticsIntelligence:
    """Generate smart farming insights from collected data."""

    @staticmethod
    def get_yield_prediction(farm_id: str) -> dict:
        """Predict crop yield based on historical data and current conditions."""
        # Get historical yield data
        pipeline = [
            {"$match": {"farm_id": farm_id, "status": "harvested"}},
            {
                "$group": {
                    "_id": "$crop_type",
                    "avg_yield": {"$avg": "$yield_per_hectare"},
                    "count": {"$sum": 1},
                    "last_yield": {"$last": "$yield_per_hectare"},
                }
            },
        ]

        historical = list(db.crops.aggregate(pipeline))

        # Get current crop status
        current_crops = list(
            db.crops.find(
                {"farm_id": farm_id, "status": {"$in": ["planted", "growing"]}}
            )
        )

        predictions = []
        for crop in current_crops:
            crop_type = crop.get("crop_type")
            hist = next((h for h in historical if h["_id"] == crop_type), None)

            if hist:
                predictions.append(
                    {
                        "crop_type": crop_type,
                        "predicted_yield_per_hectare": round(hist["avg_yield"], 2),
                        "confidence": min(0.9, hist["count"] * 0.1),
                        "hectares": crop.get("hectares", 0),
                        "estimated_total": round(
                            hist["avg_yield"] * crop.get("hectares", 0), 2
                        ),
                    }
                )

        return {
            "farm_id": farm_id,
            "predictions": predictions,
            "generated_at": datetime.now(UTC).replace(tzinfo=None),
        }

    @staticmethod
    def get_resource_efficiency(farm_id: str, days: int = 30) -> dict:
        """Calculate water and fertilizer efficiency."""
        cutoff = datetime.now(UTC).replace(tzinfo=None) - timedelta(days=days)

        # Water usage
        water_pipeline = [
            {"$match": {"farm_id": farm_id, "timestamp": {"$gte": cutoff}}},
            {
                "$group": {
                    "_id": None,
                    "total_water_liters": {"$sum": "$water_used_liters"},
                    "irrigation_count": {"$sum": 1},
                    "avg_per_session": {"$avg": "$water_used_liters"},
                }
            },
        ]
        water_stats = list(db.irrigation_logs.aggregate(water_pipeline))

        # Get total hectares — `farm_id` string gelir, `_id` ise ObjectId;
        # dönüştürmeden aramak her zaman None döndürüyordu (9.20/P0-8).
        farm_oid = parse_object_id(farm_id)
        farm = db.farms.find_one({"_id": farm_oid}) if farm_oid else None
        total_hectares = farm.get("total_hectares", 1) if farm else 1

        water = water_stats[0] if water_stats else {}

        return {
            "farm_id": farm_id,
            "period_days": days,
            "water": {
                "total_liters": water.get("total_water_liters", 0),
                "irrigation_sessions": water.get("irrigation_count", 0),
                "avg_per_session_liters": round(water.get("avg_per_session", 0), 1),
                "liters_per_hectare": round(
                    water.get("total_water_liters", 0) / total_hectares, 1
                ),
            },
        }

    @staticmethod
    def get_sensor_trends(farm_id: str, hours: int = 24) -> dict:
        """Get sensor reading trends (temperature, humidity, soil moisture)."""
        cutoff = datetime.now(UTC).replace(tzinfo=None) - timedelta(hours=hours)

        pipeline = [
            {"$match": {"farm_id": farm_id, "timestamp": {"$gte": cutoff}}},
            {
                "$group": {
                    "_id": "$sensor_type",
                    "avg": {"$avg": "$value"},
                    "min": {"$min": "$value"},
                    "max": {"$max": "$value"},
                    "count": {"$sum": 1},
                    "latest": {"$last": "$value"},
                }
            },
        ]

        trends = list(db.sensor_readings.aggregate(pipeline))

        return {
            "farm_id": farm_id,
            "period_hours": hours,
            "trends": {
                t["_id"]: {
                    "average": round(t["avg"], 2),
                    "minimum": round(t["min"], 2),
                    "maximum": round(t["max"], 2),
                    "latest": round(t["latest"], 2),
                    "readings": t["count"],
                }
                for t in trends
            },
        }

    @staticmethod
    def get_dashboard_summary(user_id: str) -> dict:
        """Get a comprehensive dashboard summary for a user."""
        farms = list(db.farms.find({"user_id": user_id}))
        farm_ids = [str(f["_id"]) for f in farms]

        total_hectares = sum(f.get("total_hectares", 0) for f in farms)

        # Active crops
        active_crops = db.crops.count_documents(
            {"farm_id": {"$in": farm_ids}, "status": {"$in": ["planted", "growing"]}}
        )

        # Device status
        devices = list(db.devices.find({"user_id": user_id}))
        online_devices = sum(1 for d in devices if d.get("status") == "online")

        # Recent alerts
        recent_alerts = list(
            db.notifications.find(
                {
                    "user_id": user_id,
                    "read": False,
                    "created_at": {
                        "$gte": datetime.now(UTC).replace(tzinfo=None)
                        - timedelta(days=7)
                    },
                }
            )
            .sort("created_at", -1)
            .limit(5)
        )

        return {
            "farms": {
                "total": len(farms),
                "total_hectares": total_hectares,
                "farm_ids": farm_ids,
            },
            "crops": {
                "active": active_crops,
            },
            "devices": {
                "total": len(devices),
                "online": online_devices,
                "offline": len(devices) - online_devices,
            },
            "alerts": {
                "unread": len(recent_alerts),
                "recent": recent_alerts,
            },
            "generated_at": datetime.now(UTC).replace(tzinfo=None),
        }

    @staticmethod
    def get_cost_analysis(farm_id: str, days: int = 90) -> dict:
        """Analyze farming costs (water, fertilizer, energy)."""
        cutoff = datetime.now(UTC).replace(tzinfo=None) - timedelta(days=days)

        # Water costs
        water_pipeline = [
            {"$match": {"farm_id": farm_id, "timestamp": {"$gte": cutoff}}},
            {"$group": {"_id": None, "total_liters": {"$sum": "$water_used_liters"}}},
        ]
        water = list(db.irrigation_logs.aggregate(water_pipeline))
        water_liters = water[0]["total_liters"] if water else 0

        # Energy costs (from device logs)
        energy_pipeline = [
            {"$match": {"farm_id": farm_id, "timestamp": {"$gte": cutoff}}},
            {"$group": {"_id": None, "total_kwh": {"$sum": "$energy_used_kwh"}}},
        ]
        energy = list(db.energy_logs.aggregate(energy_pipeline))  # type: ignore[attr-defined]
        energy_kwh = energy[0]["total_kwh"] if energy else 0

        # Estimated costs (configurable rates)
        water_cost_per_1000l = 15  # TL
        energy_cost_per_kwh = 2.5  # TL

        water_cost = (water_liters / 1000) * water_cost_per_1000l
        energy_cost = energy_kwh * energy_cost_per_kwh

        return {
            "farm_id": farm_id,
            "period_days": days,
            "water": {
                "total_liters": water_liters,
                "estimated_cost_tl": round(water_cost, 2),
            },
            "energy": {
                "total_kwh": round(energy_kwh, 2),
                "estimated_cost_tl": round(energy_cost, 2),
            },
            "total_estimated_cost_tl": round(water_cost + energy_cost, 2),
        }
