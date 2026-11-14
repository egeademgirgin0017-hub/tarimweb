"""
Anomali Tespiti Servisi — wrapped wrapper.

Bu modül, canonical servis olan app.services.anomaly_detector.AnomalyDetector'ı
yeniden export eder. Eski import'lar (from ai.services.anomaly_detector import
AnomalyDetector) bozulmaması için burada yeniden tanımlanmıştır.
"""

from typing import Dict
from typing import List

from app.services.anomaly_detector import AnomalyDetector as _CanonicalAnomalyDetector
from app.services.anomaly_detector import AnomalyEvent as _CanonicalAnomalyEvent


class AnomalyDetector(_CanonicalAnomalyDetector):
    """ai.services.anomaly_detector.AnomalyDetector için geriye dönük uyumluluk wrapper'ı.

    Tüm metodlar canonical app.services.anomaly_detector.AnomalyDetector'den
    miras alınır. Yeni kod doğrudan app.services.anomaly_detector kullanmalıdır.
    """

    # Geriye dönük uyumluluk için sınıf-level RANGES alias'ı
    RANGES = _CanonicalAnomalyDetector.SENSOR_RANGES

    @staticmethod
    def check(sensor_data: dict) -> List[Dict]:
        """Sensör verilerinde anomali kontrolü (geriye dönük uyumluluk)."""
        return _CanonicalAnomalyDetector.check(sensor_data)

    @staticmethod
    def check_batch(readings: List[dict]) -> List[Dict]:
        """Toplu anomali kontrolü (geriye dönük uyumluluk)."""
        return _CanonicalAnomalyDetector.check_batch(readings)

    @staticmethod
    def detect_sensor_failure(history: List[float]) -> dict:
        """Sensör arızası / takılmış sensör tespiti (geriye dönük uyumluluk)."""
        return _CanonicalAnomalyDetector.detect_sensor_failure(history)

    @staticmethod
    def detect_trend(history: List[float], field: str = "soil_moisture") -> dict:
        """Trend analizi (geriye dönük uyumluluk)."""
        return _CanonicalAnomalyDetector.detect_trend(history, field=field)


# Backward-compatible module-level aliases
AnomalyEvent = _CanonicalAnomalyEvent

__all__ = ["AnomalyDetector", "AnomalyEvent"]
