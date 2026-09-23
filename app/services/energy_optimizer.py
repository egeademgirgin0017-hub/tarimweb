"""
Energy Optimizer - Optimize energy consumption for IoT devices and irrigation.
"""

import logging
from datetime import UTC
from datetime import datetime
from datetime import timedelta
from typing import Optional

from app.database import db

logger = logging.getLogger(__name__)


class EnergyOptimizer:
    """Optimize energy usage across the farming system."""

    # Tariff rates (TL/kWh) - time-of-use pricing
    PEAK_RATE = 3.50  # 17:00 - 22:00
    NORMAL_RATE = 2.50  # 06:00 - 17:00, 22:00 - 24:00
    OFF_PEAK_RATE = 1.50  # 00:00 - 06:00

    @classmethod
    def get_current_rate(cls) -> float:
        """Get current electricity rate based on time of day."""
        hour = datetime.now().hour

        if 17 <= hour < 22:
            return cls.PEAK_RATE
        elif 6 <= hour < 17:
            return cls.NORMAL_RATE
        else:
            return cls.OFF_PEAK_RATE

    @classmethod
    def get_optimal_irrigation_time(cls, duration_hours: int = 2) -> dict:
        """Calculate the most cost-effective time to start irrigation."""
        now = datetime.now()
        current_hour = now.hour

        # Prefer off-peak hours (00:00 - 06:00)
        if current_hour < 6:
            optimal_start = now.replace(hour=2, minute=0, second=0)
            if optimal_start < now:
                optimal_start += timedelta(days=1)
        elif current_hour >= 22:
            optimal_start = now + timedelta(hours=2)
            optimal_start = optimal_start.replace(hour=1, minute=0, second=0)
        else:
            # Wait until off-peak
            optimal_start = (now + timedelta(days=1)).replace(
                hour=1, minute=0, second=0, microsecond=0
            )

        return {
            "optimal_start": optimal_start,
            "estimated_rate": cls.OFF_PEAK_RATE,
            "reason": "Off-peak hours (00:00-06:00) have lowest electricity rates",
            "savings_vs_peak": round(
                (cls.PEAK_RATE - cls.OFF_PEAK_RATE) / cls.PEAK_RATE * 100, 1
            ),
        }

    @classmethod
    def estimate_irrigation_cost(
        cls,
        pump_power_kw: float,
        duration_hours: int,
        start_time: Optional[datetime] = None,
    ) -> dict:
        """Estimate the cost of an irrigation session."""
        rate = cls.get_current_rate()
        energy_kwh = pump_power_kw * duration_hours
        cost = energy_kwh * rate

        # Calculate if started during optimal time
        optimal = cls.get_optimal_irrigation_time(duration_hours)
        optimal_cost = energy_kwh * cls.OFF_PEAK_RATE
        potential_savings = cost - optimal_cost

        return {
            "pump_power_kw": pump_power_kw,
            "duration_hours": duration_hours,
            "energy_kwh": round(energy_kwh, 2),
            "current_rate_tl": rate,
            "estimated_cost_tl": round(cost, 2),
            "optimal_cost_tl": round(optimal_cost, 2),
            "potential_savings_tl": round(potential_savings, 2),
            "optimal_start": optimal["optimal_start"],
        }

    @classmethod
    def get_device_energy_report(cls, device_id: str, days: int = 30) -> dict:
        """Get energy consumption report for a specific device."""
        cutoff = datetime.now(UTC).replace(tzinfo=None) - timedelta(days=days)

        pipeline = [
            {
                "$match": {
                    "device_id": device_id,
                    "timestamp": {"$gte": cutoff},
                    "energy_kwh": {"$exists": True},
                }
            },
            {
                "$group": {
                    "_id": None,
                    "total_kwh": {"$sum": "$energy_kwh"},
                    "avg_daily_kwh": {"$avg": "$energy_kwh"},
                    "reading_count": {"$sum": 1},
                    "days_with_data": {
                        "$addToSet": {
                            "$dateToString": {
                                "format": "%Y-%m-%d",
                                "date": "$timestamp",
                            }
                        }
                    },
                }
            },
        ]

        result = list(db.device_logs.aggregate(pipeline))

        if not result:
            return {"device_id": device_id, "total_kwh": 0, "estimated_cost_tl": 0}

        data = result[0]
        total_kwh = data["total_kwh"]
        total_cost = total_kwh * cls.NORMAL_RATE  # Use average rate

        return {
            "device_id": device_id,
            "period_days": days,
            "total_kwh": round(total_kwh, 2),
            "estimated_cost_tl": round(total_cost, 2),
            "avg_daily_kwh": round(data["avg_daily_kwh"], 2),
            "days_with_data": len(data.get("days_with_data", [])),
        }

    @classmethod
    def get_farm_energy_summary(cls, farm_id: str, days: int = 30) -> dict:
        """Get total energy consumption for a farm."""
        cutoff = datetime.now(UTC).replace(tzinfo=None) - timedelta(days=days)

        # Get all devices for this farm
        devices = list(db.devices.find({"farm_id": farm_id}, {"device_id": 1}))
        device_ids = [d["device_id"] for d in devices]

        if not device_ids:
            return {
                "farm_id": farm_id,
                "total_kwh": 0,
                "estimated_cost_tl": 0,
                "devices": [],
            }

        pipeline = [
            {
                "$match": {
                    "device_id": {"$in": device_ids},
                    "timestamp": {"$gte": cutoff},
                    "energy_kwh": {"$exists": True},
                }
            },
            {
                "$group": {
                    "_id": "$device_id",
                    "total_kwh": {"$sum": "$energy_kwh"},
                    "avg_kwh": {"$avg": "$energy_kwh"},
                }
            },
        ]

        device_consumption = list(db.device_logs.aggregate(pipeline))
        total_kwh = sum(d["total_kwh"] for d in device_consumption)
        total_cost = total_kwh * cls.NORMAL_RATE

        return {
            "farm_id": farm_id,
            "period_days": days,
            "total_kwh": round(total_kwh, 2),
            "estimated_cost_tl": round(total_cost, 2),
            "device_count": len(device_consumption),
            "devices": [
                {"device_id": d["_id"], "kwh": round(d["total_kwh"], 2)}
                for d in device_consumption
            ],
        }

    @classmethod
    def suggest_optimizations(cls, farm_id: str) -> list:
        """Generate energy optimization suggestions for a farm."""
        suggestions = []

        # Check irrigation timing
        irrigation_logs = list(
            db.irrigation_logs.find(
                {
                    "farm_id": farm_id,
                    "timestamp": {
                        "$gte": datetime.now(UTC).replace(tzinfo=None)
                        - timedelta(days=7)
                    },
                }
            )
        )

        peak_hour_irrigation = sum(
            1 for log in irrigation_logs if 17 <= log["timestamp"].hour < 22
        )

        if peak_hour_irrigation > 0:
            suggestions.append(
                {
                    "type": "irrigation_timing",
                    "priority": "high",
                    "message": f"{peak_hour_irrigation} irrigation sessions ran during peak hours (17:00-22:00). "
                    f"Moving to off-peak hours could save up to 57% on electricity costs.",
                    "potential_savings_percent": 57,
                }
            )

        # Check device sleep modes
        always_on = list(
            db.devices.find(
                {
                    "farm_id": farm_id,
                    "status": "online",
                    "last_seen": {
                        "$gte": datetime.now(UTC).replace(tzinfo=None)
                        - timedelta(days=7)
                    },
                }
            )
        )

        if len(always_on) > 3:
            suggestions.append(
                {
                    "type": "device_sleep",
                    "priority": "medium",
                    "message": f"{len(always_on)} devices have been online continuously. "
                    f"Consider enabling sleep mode for devices not actively collecting data.",
                    "potential_savings_percent": 20,
                }
            )

        # Check for high-consumption devices
        pipeline = [
            {
                "$match": {
                    "farm_id": farm_id,
                    "energy_kwh": {"$exists": True},
                    "timestamp": {
                        "$gte": datetime.now(UTC).replace(tzinfo=None)
                        - timedelta(days=30)
                    },
                }
            },
            {"$group": {"_id": "$device_id", "total_kwh": {"$sum": "$energy_kwh"}}},
            {"$sort": {"total_kwh": -1}},
            {"$limit": 1},
        ]

        highest = list(db.device_logs.aggregate(pipeline))
        if highest and highest[0]["total_kwh"] > 50:
            suggestions.append(
                {
                    "type": "high_consumption",
                    "priority": "medium",
                    "message": f"Device {highest[0]['_id']} consumed {highest[0]['total_kwh']:.1f} kWh in 30 days. "
                    f"Consider maintenance or replacement.",
                    "device_id": highest[0]["_id"],
                }
            )

        return suggestions
