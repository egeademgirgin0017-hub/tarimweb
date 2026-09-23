"""
Anomali Tespiti Servisi
======================
Sensör verilerinde anormal değer tespiti.
"""

import statistics
from typing import Dict
from typing import List


class AnomalyDetector:
    """Sensör anomali tespit sistemi."""

    # Normal aralıklar
    RANGES: Dict[str, Dict[str, object]] = {
        "soil_moisture": {"min": 0, "max": 100, "unit": "%"},
        "temperature": {"min": -10, "max": 50, "unit": "°C"},
        "humidity": {"min": 0, "max": 100, "unit": "%"},
        "light": {"min": 0, "max": 100000, "unit": "lux"},
        "wind_speed": {"min": 0, "max": 50, "unit": "m/s"},
        "ph": {"min": 0, "max": 14, "unit": "pH"},
        "ec": {"min": 0, "max": 10, "unit": "dS/m"},
    }

    def check(self, sensor_data: dict) -> List[Dict]:
        """
        Sensör verilerinde anomali kontrolü.

        Args:
            sensor_data: Sensör okumaları

        Returns:
            Tespit edilen anomaliler listesi
        """
        anomalies = []

        for field, value in sensor_data.items():
            if field in ("device_id", "timestamp", "_id"):
                continue

            if not isinstance(value, (int, float)):
                continue

            # Aralık kontrolü
            if field in self.RANGES:
                range_info = self.RANGES[field]
                value = float(value)  # isinstance kontrolü geçildi; mypy için daralt
                min_v = float(range_info["min"])  # type: ignore[arg-type]
                max_v = float(range_info["max"])  # type: ignore[arg-type]
                if value < min_v or value > max_v:
                    anomalies.append(
                        {
                            "field": field,
                            "value": value,
                            "type": "out_of_range",
                            "severity": "high",
                            "message": f"{field} değeri normal aralıkta değil: {value}{range_info['unit']}",
                        }
                    )

            # Mantıksal kontroller
            if field == "soil_moisture" and value < 10:
                anomalies.append(
                    {
                        "field": field,
                        "value": value,
                        "type": "critical_low",
                        "severity": "critical",
                        "message": "Toprak çok kuru! Acil sulama gerekli.",
                    }
                )

            if field == "temperature" and value > 45:
                anomalies.append(
                    {
                        "field": field,
                        "value": value,
                        "type": "critical_high",
                        "severity": "critical",
                        "message": "Sıcaklık çok yüksek! Bitkiler zarar görebilir.",
                    }
                )

        return anomalies

    def check_batch(self, readings: List[dict]) -> List[Dict]:
        """Toplu anomali kontrolü."""
        results = []
        for reading in readings:
            anomalies = self.check(reading)
            if anomalies:
                results.append(
                    {
                        "device_id": reading.get("device_id"),
                        "timestamp": reading.get("timestamp"),
                        "anomalies": anomalies,
                    }
                )
        return results

    def detect_sensor_failure(self, history: List[float]) -> dict:
        """
        Sensör arızası / takılmış sensör tespiti.

        Senaryolar:
        - Tüm değerler sıfıra yakın sabit   -> "failure" (sensör ölmüş, 0 besliyor)
        - Tüm değerler sabit ama sıfır değil -> "stuck" (sensör takılmış)
        - Çoğunlukla 0, tek/sıra dışı okuma -> "failure" (veri akışı ölü)
        - Normal değişken seri              -> "ok"

        Args:
            history: Ardışık sensör okumaları (sayısal liste).

        Returns:
            {"status": ..., "detail": ..., "mean": ..., ...}
        """
        values = [float(v) for v in history if isinstance(v, (int, float))]
        n = len(values)
        if n == 0:
            return {"status": "unknown", "detail": "Sensör verisi yok", "samples": 0}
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
                    "detail": "Sensör sıfıra yakın sabit değer üretiyor",
                    "mean": round(mean, 2),
                    "samples": n,
                }
            return {
                "status": "stuck",
                "detail": "Sensör sabit değerde takılı",
                "mean": round(mean, 2),
                "source_value": round(values[0], 2),
                "samples": n,
            }

        if mean < 1.0:
            return {
                "status": "failure",
                "detail": "Sensör çoğunlukla sıfır okuyor (arızalı olabilir)",
                "mean": round(mean, 3),
                "samples": n,
            }

        std = statistics.stdev(values) if n > 1 else 0.0
        return {
            "status": "ok",
            "detail": "Sensör okumaları nominal",
            "mean": round(mean, 2),
            "std": round(std, 3),
            "samples": n,
        }

    def detect_trend(self, history: List[float], field: str = "soil_moisture") -> dict:
        """
        Trend analizi - değerler düşüyor mu/yükseliyor mu?

        Args:
            history: Geçmiş değerler listesi
            field: Alan adı

        Returns:
            Trend analizi
        """
        if len(history) < 3:
            return {"trend": "unknown", "change_rate": 0}

        # Son değerleri al
        recent = history[-5:]

        # Değişim oranı
        if len(recent) >= 2:
            change = recent[-1] - recent[0]
            rate = change / len(recent)
        else:
            rate = 0

        # Trend belirle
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
