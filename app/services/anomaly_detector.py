"""Anomaly Detection Service - IoT sensor verilerindeki anomalileri tespit eder.

Canonical anomaly detection service. Tum anomali tespit mantigi burada
merkezilestirilmistir; diger moduller (ai.services, app.iot) bu sinifi
yeniden kullanmalı veya wrapped olarak kullanmalidir.
"""
import logging
import statistics
from datetime import UTC
from datetime import datetime
from datetime import timedelta
from typing import Any
from typing import Dict
from typing import List
from typing import Optional

from pydantic import BaseModel

logger = logging.getLogger(__name__)


class AnomalyEvent(BaseModel):
    """Tespit edilen bir anomali olayı."""

    device_id: str
    farm_id: str
    sensor_type: str
    value: float
    threshold_min: float | None = None
    threshold_max: float | None = None
    z_score: float | None = None
    severity: str
    timestamp: datetime
    message: str


class AnomalyDetector:
    """Sensör verilerindeki anomalileri tespit eden sınıf.

    Hem Z-score (istatistiksel) hem de sabit esik (range) tabanli tespiti
    destekler. Ek sensor arızasi ve trend analizine de sahiptir.
    """

    # --- Z-score esikleri ---
    Z_SCORE_THRESHOLD = 2.5

    # --- Sabit sensor esik araliklari (min, max, unit) ---
    SENSOR_RANGES: Dict[str, Dict[str, object]] = {
        "soil_moisture": {"min": 0, "max": 100, "unit": "%"},
        "temperature": {"min": -10, "max": 50, "unit": "°C"},
        "humidity": {"min": 0, "max": 100, "unit": "%"},
        "light": {"min": 0, "max": 100000, "unit": "lux"},
        "wind_speed": {"min": 0, "max": 50, "unit": "m/s"},
        "ph": {"min": 0, "max": 14, "unit": "pH"},
        "ec": {"min": 0, "max": 10, "unit": "dS/m"},
        "battery": {"min": 10, "max": 100, "unit": "%"},
    }

    SOIL_MOISTURE_LOW_THRESHOLD = 15
    SOIL_MOISTURE_HIGH_THRESHOLD = 90
    TEMPERATURE_LOW_THRESHOLD = 5
    TEMPERATURE_HIGH_THRESHOLD = 45
    HUMIDITY_LOW_THRESHOLD = 20
    HUMIDITY_HIGH_THRESHOLD = 90

    @staticmethod
    def check_sensor_anomaly(
        sensor_type: str, value: float, historical_avg: float, historical_std: float
    ) -> AnomalyEvent | None:
        """Tek bir sensor okumasindaki Z-score tabanli anomaliyi kontrol eder."""
        if historical_std == 0 or historical_avg is None:
            return None

        z_score = abs(value - historical_avg) / historical_std

        if z_score > AnomalyDetector.Z_SCORE_THRESHOLD:
            if z_score > 3.0:
                severity = "high"
            elif z_score > 2.5:
                severity = "medium"
            else:
                severity = "low"

            threshold_min = None
            threshold_max = None
            message = ""

            if sensor_type == "soil_moisture":
                threshold_min = AnomalyDetector.SOIL_MOISTURE_LOW_THRESHOLD
                threshold_max = AnomalyDetector.SOIL_MOISTURE_HIGH_THRESHOLD
                if value < threshold_min:
                    message = f"Toprak nemi kriti ({value}%, esik: {threshold_min}%)"
                elif value > threshold_max:
                    message = f"Toprak nemi yuksek ({value}%, esik: {threshold_max}%)"
                else:
                    message = f"Toprak nemi anormalt ({value}%, z-score: {z_score:.2f})"
            elif sensor_type == "temperature":
                threshold_min = AnomalyDetector.TEMPERATURE_LOW_THRESHOLD
                threshold_max = AnomalyDetector.TEMPERATURE_HIGH_THRESHOLD
                if value < threshold_min:
                    message = f"Sicaklik dusuk ({value}°C, esik: {threshold_min}°C)"
                elif value > threshold_max:
                    message = f"Sicaklik yuksek ({value}°C, esik: {threshold_max}°C)"
                else:
                    message = f"Sicaklik anormalt ({value}°C, z-score: {z_score:.2f})"
            elif sensor_type == "humidity":
                threshold_min = AnomalyDetector.HUMIDITY_LOW_THRESHOLD
                threshold_max = AnomalyDetector.HUMIDITY_HIGH_THRESHOLD
                if value < threshold_min:
                    message = f"Nem dusuk ({value}%, esik: {threshold_min}%)"
                elif value > threshold_max:
                    message = f"Nem yuksek ({value}%, esik: {threshold_max}%)"
                else:
                    message = f"Nem anormalt ({value}%, z-score: {z_score:.2f})"
            else:
                message = f"{sensor_type} anormalt ({value}, z-score: {z_score:.2f})"

            return AnomalyEvent(
                device_id="",
                farm_id="",
                sensor_type=sensor_type,
                value=value,
                threshold_min=threshold_min,
                threshold_max=threshold_max,
                z_score=round(z_score, 2),
                severity=severity,
                timestamp=datetime.now(UTC),
                message=message,
            )

        return None

    @staticmethod
    def check(sensor_data: dict) -> List[Dict[str, Any]]:
        """Tek bir sensor veri kümesindeki anomaliyi aralik tabanli kontrol eder.

        Args:
            sensor_data: Sensor okumalari sözlüğü (ör. {"temperature": 25, ...})

        Returns:
            Tespit edilen anomalilerin listesi
        """
        anomalies: List[Dict[str, Any]] = []

        for field, value in sensor_data.items():
            if field in ("device_id", "timestamp", "_id"):
                continue

            if not isinstance(value, (int, float)):
                continue

            # Aralık kontrolü
            if field in AnomalyDetector.SENSOR_RANGES:
                range_info = AnomalyDetector.SENSOR_RANGES[field]
                value_f = float(value)
                min_v = float(range_info["min"])  # type: ignore[arg-type]
                max_v = float(range_info["max"])  # type: ignore[arg-type]
                if value_f < min_v or value_f > max_v:
                    anomalies.append(
                        {
                            "field": field,
                            "value": value_f,
                            "type": "out_of_range",
                            "severity": "high",
                            "message": (
                                f"{field} degeri normal aralikta degil: "
                                f"{value_f}{range_info['unit']}"
                            ),
                        }
                    )

            # Mantıksal kontroller
            if field == "soil_moisture" and value < 10:
                anomalies.append(
                    {
                        "field": field,
                        "value": float(value),
                        "type": "critical_low",
                        "severity": "critical",
                        "message": "Toprak çok kuru! Acil sulama gerekli.",
                    }
                )

            if field == "temperature" and value > 45:
                anomalies.append(
                    {
                        "field": field,
                        "value": float(value),
                        "type": "critical_high",
                        "severity": "critical",
                        "message": "Sıcaklık çok yüksek! Bitkiler zarar görebilir.",
                    }
                )

        return anomalies

    @staticmethod
    def check_batch(readings: List[dict]) -> List[Dict[str, Any]]:
        """Toplu anomali kontrolü.

        Args:
            readings: Sensor okumalarinin listesi

        Returns:
            Anomali içeren okumaların listesi
        """
        results: List[Dict[str, Any]] = []
        for reading in readings:
            anomalies = AnomalyDetector.check(reading)
            if anomalies:
                results.append(
                    {
                        "device_id": reading.get("device_id"),
                        "timestamp": reading.get("timestamp"),
                        "anomalies": anomalies,
                    }
                )
        return results

    @staticmethod
    def detect_sensor_failure(history: List[float]) -> dict:
        """Sensor arızasi / takilmiş sensor tespiti.

        Senaryolar:
        - Tum degerler sıfıra yakın sabit   -> "failure"
        - Tum degerler sabit ama sıfır degil -> "stuck"
        - Çoğunlukla 0, tek/sıra dışi okuma -> "failure"
        - Normal değişken seri              -> "ok"

        Args:
            history: Ardışik sensor okumalari (sayısal liste).

        Returns:
            {"status": ..., "detail": ..., "mean": ..., ...}
        """
        values = [float(v) for v in history if isinstance(v, (int, float))]
        n = len(values)
        if n == 0:
            return {"status": "unknown", "detail": "Sensor verisi yok", "samples": 0}
        if n < 3:
            return {
                "status": "insufficient_data",
                "detail": "En az 3 okuma gerekli",
                "samples": n,
            }

        mean = sum(values) / n
        all_same = all(abs(v - values[0]) < 1e-9 for v in values)

        if all_same:
            if abs(values[0]) <= 1.0:
                return {
                    "status": "failure",
                    "detail": "Sensor sıfıra yakın sabit deger üretıyor",
                    "mean": round(mean, 2),
                    "samples": n,
                }
            return {
                "status": "stuck",
                "detail": "Sensor sabit degerde takili",
                "mean": round(mean, 2),
                "source_value": round(values[0], 2),
                "samples": n,
            }

        if mean < 1.0:
            return {
                "status": "failure",
                "detail": "Sensor çoğunlukla sıfır okuyor (arızaılı olabilir)",
                "mean": round(mean, 3),
                "samples": n,
            }

        std = statistics.stdev(values) if n > 1 else 0.0
        return {
            "status": "ok",
            "detail": "Sensor okumaları nominal",
            "mean": round(mean, 2),
            "std": round(std, 3),
            "samples": n,
        }

    @staticmethod
    def detect_trend(history: List[float], field: str = "soil_moisture") -> dict:
        """Trend analizi - degerler dusuyor mu/yükseliyor mu?

        Args:
            history: Geçmiş degerler listesi
            field: Alan adı

        Returns:
            Trend analizi sözlüğü
        """
        if len(history) < 3:
            return {"trend": "unknown", "change_rate": 0}

        recent = history[-5:]

        if len(recent) >= 2:
            change = recent[-1] - recent[0]
            rate = change / len(recent)
        else:
            rate = 0

        if rate > 2:
            trend = "increasing"
        elif rate < -2:
            trend = "decreasing"
        else:
            trend = "stable"

        return {
            "trend": trend,
            "change_rate": round(rate, 2),
            "current": recent[-1] if recent else None,
            "average": round(statistics.mean(history), 2) if history else None,
        }

    @staticmethod
    def check_device_history_anomalies(
        device_id: str,
        hours: int = 24,
        std_dev_multiplier: float = 2.5,
    ) -> List[AnomalyEvent]:
        """Cihazın histórico verilerindeki anomalileri kontrol eder."""
        from app.database import db
        from ai.data.collector import DataCollector

        collector = DataCollector()
        history = collector.get_sensor_history(device_id, hours=hours)

        if not history:
            return []

        # Sensor tiplerine göre verileri grupla
        sensor_values: Dict[str, List[float]] = {
            "temperature": [],
            "humidity": [],
            "soil_moisture": [],
            "light": [],
        }
        sensor_timestamps: Dict[str, List[datetime]] = {
            "temperature": [],
            "humidity": [],
            "soil_moisture": [],
            "light": [],
        }

        for record in history:
            ts = record.get("timestamp")
            metadata = record.get("metadata", {})
            device_id_from_record = metadata.get("device_id", device_id) if metadata else device_id

            for stype in sensor_values.keys():
                value = record.get(stype)
                if value is not None:
                    sensor_values[stype].append(float(value))
                    sensor_timestamps[stype].append(ts if ts else datetime.now(UTC))

        anomalies = []

        for sensor_type in sensor_values.keys():
            values = sensor_values[sensor_type]
            if len(values) < 3:
                continue

            # Ortalama ve standart sapma hesapla
            avg = sum(values) / len(values)
            variance = sum((x - avg) ** 2 for x in values) / len(values)
            std = variance ** 0.5

            if std == 0:
                continue

            multiplier = std_dev_multiplier

            for i, value in enumerate(values):
                z_score = abs(value - avg) / std
                if z_score > multiplier:
                    timestamp = sensor_timestamps[sensor_type][i]

                    # Severity belirle
                    if z_score > 3.0:
                        severity = "high"
                    elif z_score > 2.5:
                        severity = "medium"
                    else:
                        severity = "low"

                    # Esik degerleri
                    threshold_min = None
                    threshold_max = None
                    message = ""

                    if sensor_type == "soil_moisture":
                        threshold_min = AnomalyDetector.SOIL_MOISTURE_LOW_THRESHOLD
                        threshold_max = AnomalyDetector.SOIL_MOISTURE_HIGH_THRESHOLD
                        if value < threshold_min:
                            message = f"Toprak nemi dusuk anormalt: {value}% (ortalama: {avg:.1f}%, z: {z_score:.2f})"
                        elif value > threshold_max:
                            message = f"Toprak nemi yuksek anormalt: {value}% (ortalama: {avg:.1f}%, z: {z_score:.2f})"
                        else:
                            message = f"Toprak nemi anormalt: {value}% (ortalama: {avg:.1f}%, z: {z_score:.2f})"
                    elif sensor_type == "temperature":
                        threshold_min = AnomalyDetector.TEMPERATURE_LOW_THRESHOLD
                        threshold_max = AnomalyDetector.TEMPERATURE_HIGH_THRESHOLD
                        if value < threshold_min:
                            message = f"Sicaklik dusuk anormalt: {value}°C (ortalama: {avg:.1f}°C, z: {z_score:.2f})"
                        elif value > threshold_max:
                            message = f"Sicaklik yuksek anormalt: {value}°C (ortalama: {avg:.1f}°C, z: {z_score:.2f})"
                        else:
                            message = f"Sicaklik anormalt: {value}°C (ortalama: {avg:.1f}°C, z: {z_score:.2f})"
                    elif sensor_type == "humidity":
                        threshold_min = AnomalyDetector.HUMIDITY_LOW_THRESHOLD
                        threshold_max = AnomalyDetector.HUMIDITY_HIGH_THRESHOLD
                        if value < threshold_min:
                            message = f"Nem dusuk anormalt: {value}% (ortalama: {avg:.1f}%, z: {z_score:.2f})"
                        elif value > threshold_max:
                            message = f"Nem yuksek anormalt: {value}% (ortalama: {avg:.1f}%, z: {z_score:.2f})"
                        else:
                            message = f"Nem anormalt: {value}% (ortalama: {avg:.1f}%, z: {z_score:.2f})"
                    else:
                        message = f"{sensor_type} anormalt: {value} (ortalama: {avg:.1f}, z: {z_score:.2f})"

                    anomaly = AnomalyEvent(
                        device_id=device_id,
                        farm_id="",
                        sensor_type=sensor_type,
                        value=value,
                        threshold_min=threshold_min,
                        threshold_max=threshold_max,
                        z_score=round(z_score, 2),
                        severity=severity,
                        timestamp=timestamp,
                        message=message,
                    )
                    anomalies.append(anomaly)

        # Z-score'a gore sirala (en yükse z-score primero)
        anomalies.sort(key=lambda x: x.z_score, reverse=True)

        return anomalies