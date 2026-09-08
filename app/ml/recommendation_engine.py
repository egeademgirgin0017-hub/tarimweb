"""
TOPRAK Platform - Smart Recommendation Engine
Provides personalized farming recommendations based on data analysis.
"""

import logging
from datetime import datetime, timedelta, UTC
from typing import Optional

logger = logging.getLogger(__name__)


class RecommendationEngine:
    """Generates personalized farming recommendations."""

    @classmethod
    def get_irrigation_recommendation(
        cls,
        field_id: str,
        current_moisture: float,
        crop_type: str,
        weather_forecast: Optional[list] = None,
    ) -> dict:
        """
        Generate irrigation recommendation based on soil moisture and weather.

        Args:
            field_id: Field identifier
            current_moisture: Current soil moisture percentage
            crop_type: Type of crop
            weather_forecast: List of forecast dicts with rain_mm

        Returns:
            Dict with irrigation recommendation
        """
        # Optimal moisture levels by crop
        OPTIMAL_MOISTURE = {
            "bugday": {"min": 40, "max": 70},
            "misir": {"min": 50, "max": 80},
            "domates": {"min": 60, "max": 85},
            "pamuk": {"min": 45, "max": 75},
            "patates": {"min": 55, "max": 80},
        }

        optimal = OPTIMAL_MOISTURE.get(crop_type.lower(), {"min": 50, "max": 75})

        # Check upcoming rain
        upcoming_rain = 0
        if weather_forecast:
            upcoming_rain = sum(day.get("rain_mm", 0) for day in weather_forecast[:3])

        # Decision logic
        if current_moisture < optimal["min"]:
            if upcoming_rain > 20:
                action = "wait"
                message = f"Toprak nemi düşük ({current_moisture}%) ama yaklaşık {upcoming_rain}mm yağış bekleniyor. Sulama erteleyin."
                water_amount = 0
            else:
                action = "irrigate"
                message = f"Toprak nemi düşük ({current_moisture}%). Sulama önerilir."
                water_amount = (optimal["min"] - current_moisture) * 0.5
        elif current_moisture > optimal["max"]:
            action = "stop"
            message = f"Toprak nemi yüksek ({current_moisture}%). Sulama durdurulmalı."
            water_amount = 0
        else:
            action = "maintain"
            message = f"Toprak nemi optimal seviyede ({current_moisture}%)."
            water_amount = 0

        return {
            "field_id": field_id,
            "action": action,
            "message": message,
            "current_moisture": current_moisture,
            "optimal_range": optimal,
            "recommended_water_mm": round(water_amount, 1),
            "upcoming_rain_mm": upcoming_rain,
            "timestamp": datetime.now(UTC).isoformat(),
        }

    @classmethod
    def get_fertilizer_recommendation(cls, soil_data: dict, crop_type: str) -> dict:
        """
        Generate fertilizer recommendation based on soil analysis.

        Args:
            soil_data: Dict with nitrogen, phosphorus, potassium, ph, organic_matter
            crop_type: Type of crop

        Returns:
            Dict with fertilizer recommendation
        """
        # Optimal nutrient levels by crop (mg/kg)
        OPTIMAL_NUTRIENTS = {
            "bugday": {"nitrogen": 60, "phosphorus": 30, "potassium": 40},
            "misir": {"nitrogen": 80, "phosphorus": 40, "potassium": 50},
            "domates": {"nitrogen": 70, "phosphorus": 50, "potassium": 60},
            "pamuk": {"nitrogen": 65, "phosphorus": 35, "potassium": 45},
        }

        optimal = OPTIMAL_NUTRIENTS.get(
            crop_type.lower(), {"nitrogen": 60, "phosphorus": 30, "potassium": 40}
        )

        recommendations = []
        deficiencies = []

        # Nitrogen check
        nitrogen = soil_data.get("nitrogen", 0)
        if nitrogen < optimal["nitrogen"] * 0.7:
            deficiencies.append("nitrogen")
            recommendations.append(
                {
                    "nutrient": "Azot (N)",
                    "current": nitrogen,
                    "optimal": optimal["nitrogen"],
                    "deficit": optimal["nitrogen"] - nitrogen,
                    "fertilizer": "Amonyum sülfat veya üre",
                    "amount_kg_per_hectare": round(
                        (optimal["nitrogen"] - nitrogen) * 0.2, 1
                    ),
                }
            )

        # Phosphorus check
        phosphorus = soil_data.get("phosphorus", 0)
        if phosphorus < optimal["phosphorus"] * 0.7:
            deficiencies.append("phosphorus")
            recommendations.append(
                {
                    "nutrient": "Fosfor (P)",
                    "current": phosphorus,
                    "optimal": optimal["phosphorus"],
                    "deficit": optimal["phosphorus"] - phosphorus,
                    "fertilizer": "Triple süper fosfat",
                    "amount_kg_per_hectare": round(
                        (optimal["phosphorus"] - phosphorus) * 0.15, 1
                    ),
                }
            )

        # Potassium check
        potassium = soil_data.get("potassium", 0)
        if potassium < optimal["potassium"] * 0.7:
            deficiencies.append("potassium")
            recommendations.append(
                {
                    "nutrient": "Potasyum (K)",
                    "current": potassium,
                    "optimal": optimal["potassium"],
                    "deficit": optimal["potassium"] - potassium,
                    "fertilizer": "Potasyum sülfat",
                    "amount_kg_per_hectare": round(
                        (optimal["potassium"] - potassium) * 0.18, 1
                    ),
                }
            )

        # pH adjustment
        ph = soil_data.get("ph", 7.0)
        if ph < 6.0:
            recommendations.append(
                {
                    "nutrient": "pH düzeltme",
                    "current_ph": ph,
                    "action": "Kireçleme önerilir",
                    "amount_kg_per_hectare": 500,
                }
            )
        elif ph > 7.5:
            recommendations.append(
                {
                    "nutrient": "pH düzeltme",
                    "current_ph": ph,
                    "action": "Kükürt veya asit gübreleri önerilir",
                    "amount_kg_per_hectare": 200,
                }
            )

        return {
            "crop_type": crop_type,
            "soil_analysis": {
                "nitrogen": nitrogen,
                "phosphorus": phosphorus,
                "potassium": potassium,
                "ph": ph,
            },
            "deficiencies": deficiencies,
            "recommendations": recommendations,
            "overall_health": "good" if not deficiencies else "needs_attention",
            "timestamp": datetime.now(UTC).isoformat(),
        }

    @classmethod
    def get_planting_recommendation(cls, location: dict, soil_data: dict) -> dict:
        """
        Recommend crops based on location and soil conditions.

        Args:
            location: Dict with latitude, longitude, city
            soil_data: Dict with ph, texture, organic_matter

        Returns:
            Dict with crop recommendations
        """
        ph = soil_data.get("ph", 7.0)
        texture = soil_data.get("texture", "loam")

        # Crop suitability scores
        CROP_SUITABILITY = {
            "bugday": {
                "ph_range": (6.0, 7.5),
                "textures": ["loam", "clay_loam"],
                "score": 0,
            },
            "misir": {
                "ph_range": (5.8, 7.0),
                "textures": ["loam", "sandy_loam"],
                "score": 0,
            },
            "domates": {
                "ph_range": (6.0, 6.8),
                "textures": ["loam", "sandy_loam"],
                "score": 0,
            },
            "pamuk": {
                "ph_range": (6.0, 8.0),
                "textures": ["loam", "clay_loam"],
                "score": 0,
            },
            "patates": {
                "ph_range": (5.0, 6.5),
                "textures": ["sandy_loam", "loam"],
                "score": 0,
            },
            "havuc": {
                "ph_range": (5.5, 7.0),
                "textures": ["sandy_loam", "loam"],
                "score": 0,
            },
            "sogan": {
                "ph_range": (6.0, 7.0),
                "textures": ["loam", "sandy_loam"],
                "score": 0,
            },
        }

        recommendations = []

        for crop, conditions in CROP_SUITABILITY.items():
            score = 0

            # pH suitability
            ph_min, ph_max = conditions["ph_range"]
            if ph_min <= ph <= ph_max:
                score += 50
            elif abs(ph - ph_min) < 0.5 or abs(ph - ph_max) < 0.5:
                score += 25

            # Texture suitability
            if texture in conditions["textures"]:
                score += 50

            if score > 0:
                recommendations.append(
                    {
                        "crop": crop,
                        "suitability_score": score,
                        "suitability_level": (
                            "excellent"
                            if score >= 90
                            else "good" if score >= 70 else "moderate"
                        ),
                    }
                )

        # Sort by score
        recommendations.sort(key=lambda x: x["suitability_score"], reverse=True)

        return {
            "location": location,
            "soil_summary": {"ph": ph, "texture": texture},
            "recommended_crops": recommendations[:5],
            "timestamp": datetime.now(UTC).isoformat(),
        }

    @classmethod
    def get_weather_based_alerts(cls, weather_data: dict) -> list:
        """Generate alerts based on weather conditions."""
        alerts = []

        temp = weather_data.get("temperature")
        wind_speed = weather_data.get("wind_speed", 0)
        rain_mm = weather_data.get("rain_mm", 0)
        frost_risk = weather_data.get("frost_risk", False)

        # Frost alert
        if frost_risk or (temp is not None and temp < 2):
            alerts.append(
                {
                    "type": "frost",
                    "severity": "high",
                    "message": "Don riski! Bitkileri koruyun.",
                    "action": "Örtü kullanın veya sulama ile koruyun",
                }
            )

        # Heat stress
        if temp is not None and temp > 35:
            alerts.append(
                {
                    "type": "heat",
                    "severity": "medium",
                    "message": "Aşırı sıcak! Sulama artırılmalı.",
                    "action": "Sulama sıklığını artırın, gölge kullanın",
                }
            )

        # Heavy rain
        if rain_mm > 50:
            alerts.append(
                {
                    "type": "heavy_rain",
                    "severity": "medium",
                    "message": "Aşırı yağış! Drenajı kontrol edin.",
                    "action": "Drenaj kanallarını temizleyin",
                }
            )

        # Strong wind
        if wind_speed > 50:
            alerts.append(
                {
                    "type": "wind",
                    "severity": "medium",
                    "message": "Kuvvetli rüzgar! Sulama verimliliği düşer.",
                    "action": "Sulama zamanlamasını ayarlayın",
                }
            )

        return alerts
