"""
TOPRAK Platform - Crop Yield Prediction
Predicts crop yields based on historical data, weather, and soil conditions.
"""

import logging
from datetime import datetime, timedelta, UTC
from typing import Optional

logger = logging.getLogger(__name__)


class CropPredictor:
    """Simple crop yield prediction based on historical averages and conditions."""

    # Average yields per crop type (tons per hectare)
    CROP_AVERAGES = {
        "bugday": 6.0,
        "misir": 10.0,
        "pamuk": 4.5,
        "aycicegi": 2.5,
        "domates": 80.0,
        "biber": 40.0,
        "patates": 45.0,
        "sogan": 60.0,
        "sarimsak": 15.0,
        "havuc": 50.0,
        "marul": 30.0,
        "lahana": 70.0,
        "karnabahar": 25.0,
        "ispanak": 15.0,
        "bezelye": 8.0,
        "fasulye": 2.5,
        "nohut": 1.5,
        "mercimek": 1.2,
        "aycicek": 2.0,
        "kanola": 2.5,
    }

    # Optimal growing conditions
    OPTIMAL_CONDITIONS = {
        "bugday": {
            "temp_min": 10,
            "temp_max": 25,
            "rain_min": 400,
            "rain_max": 800,
            "ph_min": 6.0,
            "ph_max": 7.5,
        },
        "misir": {
            "temp_min": 18,
            "temp_max": 33,
            "rain_min": 500,
            "rain_max": 800,
            "ph_min": 5.8,
            "ph_max": 7.0,
        },
        "pamuk": {
            "temp_min": 21,
            "temp_max": 37,
            "rain_min": 500,
            "rain_max": 1000,
            "ph_min": 6.0,
            "ph_max": 8.0,
        },
        "domates": {
            "temp_min": 18,
            "temp_max": 29,
            "rain_min": 400,
            "rain_max": 800,
            "ph_min": 6.0,
            "ph_max": 6.8,
        },
        "patates": {
            "temp_min": 15,
            "temp_max": 22,
            "rain_min": 500,
            "rain_max": 700,
            "ph_min": 5.0,
            "ph_max": 6.5,
        },
    }

    @classmethod
    def predict_yield(
        cls,
        crop_type: str,
        area_hectares: float,
        soil_data: Optional[dict] = None,
        weather_data: Optional[dict] = None,
    ) -> dict:
        """
        Predict crop yield based on conditions.

        Args:
            crop_type: Type of crop (e.g., "bugday", "misir")
            area_hectares: Field area in hectares
            soil_data: Dict with ph, nitrogen, phosphorus, potassium
            weather_data: Dict with avg_temp, total_rainfall, sunshine_hours

        Returns:
            Dict with predicted_yield, confidence, and recommendations
        """
        crop_type = crop_type.lower().strip()
        base_yield_per_hectare = cls.CROP_AVERAGES.get(crop_type, 3.0)

        # Calculate adjustment factors
        soil_factor = cls._calculate_soil_factor(crop_type, soil_data)
        weather_factor = cls._calculate_weather_factor(crop_type, weather_data)

        # Combined factor (0.5 to 1.5 range)
        combined_factor = max(0.5, min(1.5, soil_factor * weather_factor))

        predicted_yield = base_yield_per_hectare * area_hectares * combined_factor

        # Confidence based on data availability
        confidence = 0.5
        if soil_data:
            confidence += 0.25
        if weather_data:
            confidence += 0.25

        # Generate recommendations
        recommendations = cls._generate_recommendations(
            crop_type, soil_data, weather_data
        )

        return {
            "crop_type": crop_type,
            "area_hectares": area_hectares,
            "predicted_yield_tons": round(predicted_yield, 2),
            "yield_per_hectare": (
                round(predicted_yield / area_hectares, 2) if area_hectares > 0 else 0
            ),
            "confidence": round(confidence, 2),
            "soil_factor": round(soil_factor, 2),
            "weather_factor": round(weather_factor, 2),
            "recommendations": recommendations,
            "estimated_revenue": cls._estimate_revenue(crop_type, predicted_yield),
        }

    @classmethod
    def _calculate_soil_factor(cls, crop_type: str, soil_data: Optional[dict]) -> float:
        """Calculate soil quality factor (0.7 to 1.3)."""
        if not soil_data:
            return 1.0

        factor = 1.0
        optimal = cls.OPTIMAL_CONDITIONS.get(crop_type, {})

        if not optimal:
            return 1.0

        # pH factor
        ph = soil_data.get("ph")
        if ph and "ph_min" in optimal and "ph_max" in optimal:
            if optimal["ph_min"] <= ph <= optimal["ph_max"]:
                factor *= 1.1
            elif ph < optimal["ph_min"] - 1 or ph > optimal["ph_max"] + 1:
                factor *= 0.8

        # Nutrient factors
        nitrogen = soil_data.get("nitrogen", 0)
        phosphorus = soil_data.get("phosphorus", 0)
        potassium = soil_data.get("potassium", 0)

        if nitrogen > 50:
            factor *= 1.05
        if phosphorus > 30:
            factor *= 1.05
        if potassium > 40:
            factor *= 1.05

        return max(0.7, min(1.3, factor))

    @classmethod
    def _calculate_weather_factor(
        cls, crop_type: str, weather_data: Optional[dict]
    ) -> float:
        """Calculate weather factor (0.6 to 1.4)."""
        if not weather_data:
            return 1.0

        factor = 1.0
        optimal = cls.OPTIMAL_CONDITIONS.get(crop_type, {})

        if not optimal:
            return 1.0

        # Temperature factor
        avg_temp = weather_data.get("avg_temp")
        if avg_temp and "temp_min" in optimal and "temp_max" in optimal:
            if optimal["temp_min"] <= avg_temp <= optimal["temp_max"]:
                factor *= 1.2
            elif (
                avg_temp < optimal["temp_min"] - 5 or avg_temp > optimal["temp_max"] + 5
            ):
                factor *= 0.7

        # Rainfall factor
        rainfall = weather_data.get("total_rainfall")
        if rainfall and "rain_min" in optimal and "rain_max" in optimal:
            if optimal["rain_min"] <= rainfall <= optimal["rain_max"]:
                factor *= 1.2
            elif (
                rainfall < optimal["rain_min"] * 0.5
                or rainfall > optimal["rain_max"] * 1.5
            ):
                factor *= 0.6

        return max(0.6, min(1.4, factor))

    @classmethod
    def _generate_recommendations(cls, crop_type: str, soil_data, weather_data) -> list:
        """Generate farming recommendations."""
        recommendations = []
        optimal = cls.OPTIMAL_CONDITIONS.get(crop_type, {})

        if soil_data:
            ph = soil_data.get("ph")
            if ph and "ph_min" in optimal:
                if ph < optimal["ph_min"]:
                    recommendations.append(
                        f"Toprak pH değeri düşük ({ph}). Kireçleme önerilir."
                    )
                elif ph > optimal.get("ph_max", 7.5):
                    recommendations.append(
                        f"Toprak pH değeri yüksek ({ph}). Sülfat gübreleri ekleyin."
                    )

        if not recommendations:
            recommendations.append(
                "Mevcut koşullar uygun görünüyor. Düzenli sulama ve gübreleme yapın."
            )

        return recommendations

    @classmethod
    def _estimate_revenue(cls, crop_type: str, yield_tons: float) -> dict:
        """Estimate revenue based on average market prices."""
        # Average market prices (TL per kg)
        PRICES = {
            "bugday": 8.0,
            "misir": 7.0,
            "pamuk": 25.0,
            "aycicegi": 30.0,
            "domates": 12.0,
            "biber": 20.0,
            "patates": 8.0,
            "sogan": 5.0,
            "sarimsak": 40.0,
            "havuc": 10.0,
        }

        price_per_kg = PRICES.get(crop_type, 10.0)
        total_revenue = yield_tons * 1000 * price_per_kg

        return {
            "price_per_kg": price_per_kg,
            "estimated_total_revenue_tl": round(total_revenue, 2),
            "note": "Fiyatlar piyasa koşullarına göre değişebilir",
        }

    @classmethod
    def get_historical_comparison(cls, crop_type: str, field_id: str = None) -> dict:
        """Compare current season with historical averages."""
        from app.database import db

        pipeline = [
            {"$match": {"crop_type": crop_type.lower()}},
            {
                "$group": {
                    "_id": None,
                    "avg_yield": {"$avg": "$actual_yield"},
                    "max_yield": {"$max": "$actual_yield"},
                    "min_yield": {"$min": "$actual_yield"},
                    "count": {"$sum": 1},
                }
            },
        ]

        try:
            result = list(db.fields.aggregate(pipeline))
            if result:
                return {
                    "crop_type": crop_type,
                    "historical_avg": round(result[0]["avg_yield"], 2),
                    "historical_max": round(result[0]["max_yield"], 2),
                    "historical_min": round(result[0]["min_yield"], 2),
                    "sample_size": result[0]["count"],
                }
        except Exception as e:
            logger.error("Historical comparison error: %s", e)

        return {"crop_type": crop_type, "message": "Yeterli veri yok"}
