"""
ML Service - Crop yield prediction, disease detection, and irrigation optimization.
Uses simple statistical models (no heavy dependencies like TensorFlow).
"""

import math
import statistics
from datetime import datetime, timedelta, UTC
from collections import defaultdict
from app.database import db


class MLService:
    """Machine learning service for agricultural predictions."""

    @staticmethod
    def predict_yield(farm_id, crop_name, field_size_decare):
        """Predict crop yield based on historical data and current conditions."""
        # Get historical yield data for this crop
        historical = list(
            db.crops.find(
                {
                    "farm_id": farm_id,
                    "crop_name": crop_name,
                    "harvested": True,
                }
            )
        )

        if not historical:
            return {
                "farm_id": farm_id,
                "crop_name": crop_name,
                "predicted_yield_per_decare": None,
                "confidence": 0,
                "message": "Geçmiş veri bulunamadı, tahmin yapılamıyor.",
            }

        # Calculate average yield per decare
        yields_per_decare = []
        for crop in historical:
            amount = crop.get("yield_amount", 0)
            size = crop.get("field_size_decare", 1)
            if size > 0:
                yields_per_decare.append(amount / size)

        if not yields_per_decare:
            return {
                "farm_id": farm_id,
                "crop_name": crop_name,
                "predicted_yield_per_decare": None,
                "confidence": 0,
                "message": "Geçmiş veri bulunamadı.",
            }

        avg_yield = statistics.mean(yields_per_decare)
        stdev_yield = (
            statistics.stdev(yields_per_decare) if len(yields_per_decare) > 1 else 0
        )

        # Adjust based on current sensor conditions
        adjustment = MLService._calculate_condition_adjustment(farm_id)
        predicted_yield = avg_yield * (1 + adjustment)

        # Confidence based on data points and variance
        confidence = min(
            95, max(30, 100 - stdev_yield * 10 - (50 / max(1, len(yields_per_decare))))
        )

        return {
            "farm_id": farm_id,
            "crop_name": crop_name,
            "field_size_decare": field_size_decare,
            "predicted_yield_per_decare": round(predicted_yield, 2),
            "predicted_total_yield": round(predicted_yield * field_size_decare, 2),
            "confidence": round(confidence, 1),
            "historical_avg": round(avg_yield, 2),
            "historical_stdev": round(stdev_yield, 2),
            "data_points": len(yields_per_decare),
            "adjustment_factor": round(adjustment, 3),
        }

    @staticmethod
    def _calculate_condition_adjustment(farm_id):
        """Calculate yield adjustment factor based on current conditions."""
        adjustment = 0.0

        # Get recent sensor readings
        sensors = list(db.sensors.find({"farm_id": farm_id}))

        for sensor in sensors:
            sensor_id = str(sensor["_id"])
            recent = list(
                db.sensor_readings.find({"sensor_id": sensor_id})
                .sort("timestamp", -1)
                .limit(24)
            )

            if not recent:
                continue

            values = [r["value"] for r in recent]
            avg_value = sum(values) / len(values)

            # Check if within optimal range
            min_opt = sensor.get("min_threshold")
            max_opt = sensor.get("max_threshold")

            if min_opt is not None and max_opt is not None:
                optimal_mid = (min_opt + max_opt) / 2
                range_half = (max_opt - min_opt) / 2

                if range_half > 0:
                    deviation = abs(avg_value - optimal_mid) / range_half
                    # Negative adjustment for deviation from optimal
                    adjustment -= deviation * 0.05

        return max(-0.3, min(0.3, adjustment))

    @staticmethod
    def detect_anomalies(sensor_id, window_size=24, threshold_stdev=2.5):
        """Detect anomalies in sensor readings using statistical methods."""
        readings = list(
            db.sensor_readings.find({"sensor_id": sensor_id})
            .sort("timestamp", -1)
            .limit(window_size * 2)
        )

        if len(readings) < window_size:
            return {
                "sensor_id": sensor_id,
                "anomalies_detected": 0,
                "message": "Yeterli veri yok, en az {} okuma gerekli.".format(
                    window_size
                ),
            }

        values = [r["value"] for r in readings]
        avg = statistics.mean(values)
        stdev = statistics.stdev(values) if len(values) > 1 else 0

        if stdev == 0:
            return {
                "sensor_id": sensor_id,
                "anomalies_detected": 0,
                "message": "Varyans sıfır, anomali tespit edilemedi.",
            }

        anomalies = []
        for reading in readings[:window_size]:
            value = reading["value"]
            z_score = abs(value - avg) / stdev

            if z_score > threshold_stdev:
                anomalies.append(
                    {
                        "timestamp": reading["timestamp"],
                        "value": value,
                        "z_score": round(z_score, 2),
                        "deviation": round(value - avg, 2),
                    }
                )

        return {
            "sensor_id": sensor_id,
            "anomalies_detected": len(anomalies),
            "threshold_z_score": threshold_stdev,
            "window_size": window_size,
            "mean": round(avg, 2),
            "stdev": round(stdev, 2),
            "anomalies": anomalies[:10],  # Return top 10 anomalies
        }

    @staticmethod
    def optimize_irrigation(farm_id, sensor_id):
        """Optimize irrigation schedule based on soil moisture trends."""
        # Get recent soil moisture readings
        readings = list(
            db.sensor_readings.find({"sensor_id": sensor_id})
            .sort("timestamp", -1)
            .limit(72)  # Last 72 readings
        )

        if len(readings) < 12:
            return {
                "farm_id": farm_id,
                "sensor_id": sensor_id,
                "recommendation": "insufficient_data",
                "message": "Yeterli veri yok, en az 12 okuma gerekli.",
            }

        values = [r["value"] for r in readings]
        current_moisture = values[0]

        # Calculate trend (simple linear regression)
        n = len(values)
        x_mean = (n - 1) / 2
        y_mean = sum(values) / n

        numerator = sum((i - x_mean) * (values[i] - y_mean) for i in range(n))
        denominator = sum((i - x_mean) ** 2 for i in range(n))

        slope = numerator / denominator if denominator != 0 else 0

        # Get sensor thresholds
        sensor = db.sensors.find_one({"_id": sensor_id})
        min_threshold = sensor.get("min_threshold", 30) if sensor else 30
        max_threshold = sensor.get("max_threshold", 70) if sensor else 70

        # Determine recommendation
        recommendation = None
        urgency = "normal"

        if current_moisture < min_threshold:
            recommendation = "irrigate_now"
            urgency = "high"
            message = "Toprak nemu çok düşük! Hemen sulama yapılmalı."
        elif current_moisture < min_threshold * 1.2:
            recommendation = "irrigate_soon"
            urgency = "medium"
            message = "Toprak nemu düşüyor, yakında sulama gerekli."
        elif slope < -0.5 and current_moisture < min_threshold * 1.5:
            recommendation = "irrigate_soon"
            urgency = "medium"
            message = "Nem hızla düşüyor, sulama planlanmalı."
        elif current_moisture > max_threshold:
            recommendation = "skip_irrigation"
            urgency = "low"
            message = "Toprak nemu yeterli, sulama ertelenebilir."
        else:
            recommendation = "monitor"
            urgency = "low"
            message = "Toprak nemu normal seviyede, takip edilmeli."

        return {
            "farm_id": farm_id,
            "sensor_id": sensor_id,
            "current_moisture": round(current_moisture, 1),
            "trend_slope": round(slope, 4),
            "trend_direction": (
                "decreasing"
                if slope < -0.1
                else ("increasing" if slope > 0.1 else "stable")
            ),
            "recommendation": recommendation,
            "urgency": urgency,
            "message": message,
            "optimal_range": {"min": min_threshold, "max": max_threshold},
        }

    @staticmethod
    def get_crop_recommendations(farm_id):
        """Get crop recommendations based on soil and climate conditions."""
        # Get farm location
        farm = db.farms.find_one({"_id": farm_id})
        if not farm:
            return {"error": "Farm not found"}

        city = farm.get("city", "")

        # Get soil sensors
        soil_sensors = list(
            db.sensors.find(
                {
                    "farm_id": farm_id,
                    "sensor_type": "soil_moisture",
                }
            )
        )

        avg_soil_moisture = None
        if soil_sensors:
            readings = []
            for sensor in soil_sensors:
                recent = db.sensor_readings.find_one(
                    {"sensor_id": str(sensor["_id"])},
                    sort=[("timestamp", -1)],
                )
                if recent:
                    readings.append(recent["value"])

            if readings:
                avg_soil_moisture = sum(readings) / len(readings)

        # Simple rule-based recommendations
        recommendations = []

        if avg_soil_moisture is not None:
            if avg_soil_moisture > 60:
                recommendations.extend(
                    [
                        {
                            "crop": "Mısır",
                            "score": 85,
                            "reason": "Yüksek nem seviyeleri mısır için uygun",
                        },
                        {
                            "crop": "Pirinç",
                            "score": 80,
                            "reason": "Sulak alanlar pirinç için ideal",
                        },
                        {
                            "crop": "Yonca",
                            "score": 75,
                            "reason": "Nemi seven bir yem bitkisi",
                        },
                    ]
                )
            elif avg_soil_moisture > 40:
                recommendations.extend(
                    [
                        {
                            "crop": "Buğday",
                            "score": 90,
                            "reason": "Orta nem seviyeleri buğday için ideal",
                        },
                        {"crop": "Arpa", "score": 85, "reason": "Dayanıklı bir tahıl"},
                        {
                            "crop": "Ayçiçeği",
                            "score": 70,
                            "reason": "Orta nemde iyi büyür",
                        },
                    ]
                )
            else:
                recommendations.extend(
                    [
                        {"crop": "Nohut", "score": 85, "reason": "Kuruluğa dayanıklı"},
                        {"crop": "Mercimek", "score": 80, "reason": "Az su gerektirir"},
                        {
                            "crop": "Susam",
                            "score": 75,
                            "reason": "Kurak koşullara uyumlu",
                        },
                    ]
                )

        return {
            "farm_id": farm_id,
            "city": city,
            "avg_soil_moisture": (
                round(avg_soil_moisture, 1) if avg_soil_moisture else None
            ),
            "recommendations": recommendations,
        }


# Singleton instance
ml = MLService()
