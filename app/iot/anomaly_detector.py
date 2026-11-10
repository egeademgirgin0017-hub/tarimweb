"""
Anomaly Detector - Detect unusual patterns in sensor data and device behavior.

Bu modül, canonical servis olan app.services.anomaly_detector.AnomalyDetector'ı
çekirdek tespit mantığı için kullanır. MongoDB'ye bağımlı metodlar
(_get_sensor_stats, get_anomaly_summary, record_anomaly, _notify_push) burada
kalır. check_reading, kendi THRESHOLDS'ını kullanır (IoT özel davranış).
"""
import logging
import statistics
from datetime import UTC
from datetime import datetime
from datetime import timedelta
from typing import Optional

from pymongo.errors import PyMongoError
from redis.exceptions import RedisError

from app.database import db
from app.services.anomaly_detector import AnomalyDetector as _CanonicalDetector

logger = logging.getLogger(__name__)


def _notify_push(anomaly: dict) -> None:
    """Kritik/yüksek anomalileri push abonelerine bildir.

    Uygulama (Flask) bağlamı yoksa sessizce atlanır; bildirim zinciri
    asla sensör veri akışını bozmaz.
    """
    try:
        from flask import current_app
        from flask import has_app_context

        if not has_app_context():
            return
        if current_app.config.get("PUSH_ON_ANOMALY", True) is False:
            return

        # Yerel import: testlerde _send_one kolayca mock edilebilsin.
        from app.push.utils import _payload_from
        from app.push.utils import _send_one

        subs = list(db.push_subscriptions.find())
        if not subs:
            return

        payload = _payload_from(
            {
                "title": "Kritik sensör uyarısı",
                "body": f"{anomaly.get('device_id')} / {anomaly.get('sensor_type')}: {anomaly.get('reason')}",
                "url": "/cihazlar",
            }
        )
        sent = sum(1 for sub in subs if _send_one(sub, payload))
        logger.info("Anomali push bildirimi: %d/%d aboneye gönderildi", sent, len(subs))
    except (
        ImportError,
        PyMongoError,
        RedisError,
        TypeError,
        ValueError,
        AttributeError,
    ):
        logger.exception("Anomali push bildirimi başarısız")


class AnomalyDetector:
    """Detect anomalies in IoT sensor readings and device behavior.

    Core detection logic delegates to app.services.anomaly_detector.AnomalyDetector
    where applicable. check_reading uses its own THRESHOLDS for IoT-specific
    behavior (severity "critical" for threshold violations).
    """

    # Thresholds for common sensors (IoT-specific, geriye dönük uyumluluk)
    THRESHOLDS = {
        "temperature": {"min": -20, "max": 60, "unit": "°C"},
        "humidity": {"min": 0, "max": 100, "unit": "%"},
        "soil_moisture": {"min": 0, "max": 100, "unit": "%"},
        "ph": {"min": 0, "max": 14, "unit": "pH"},
        "light": {"min": 0, "max": 100000, "unit": "lux"},
        "battery": {"min": 10, "max": 100, "unit": "%"},
    }

    @classmethod
    def check_reading(cls, device_id: str, sensor_type: str, value: float) -> dict:
        """Check if a single reading is anomalous.

        Uses IoT-specific THRESHOLDS for absolute range checks (severity "critical"),
        then falls back to MongoDB-based z-score statistical detection.
        """
        result = {
            "device_id": device_id,
            "sensor_type": sensor_type,
            "value": value,
            "anomaly": False,
            "severity": "normal",
            "reason": None,
        }

        # 1. IoT-specific absolute threshold check
        threshold = cls.THRESHOLDS.get(sensor_type)
        if threshold:
            if value < threshold["min"] or value > threshold["max"]:  # type: ignore[operator]
                result["anomaly"] = True
                result["severity"] = "critical"
                result["reason"] = (
                    f"Value {value} outside range [{threshold['min']}, {threshold['max']}] {threshold['unit']}"
                )
                return result

        # 2. Statistical anomaly (z-score based, MongoDB stats)
        stats = cls._get_sensor_stats(device_id, sensor_type, hours=24)
        if stats and stats.get("count", 0) >= 10:
            mean = stats["mean"]
            std = stats["std"]
            if std > 0:
                z_score = abs(value - mean) / std
                if z_score > 3:
                    result["anomaly"] = True
                    result["severity"] = "warning"
                    result["reason"] = (
                        f"Statistical outlier (z-score: {z_score:.2f}, mean: {mean:.1f}, std: {std:.1f})"
                    )
                elif z_score > 2:
                    result["anomaly"] = True
                    result["severity"] = "info"
                    result["reason"] = f"Slightly unusual (z-score: {z_score:.2f})"

        return result

    @classmethod
    def check_batch(cls, device_id: str, readings: dict) -> list:
        """Check multiple readings at once."""
        anomalies = []
        for sensor_type, value in readings.items():
            result = cls.check_reading(device_id, sensor_type, value)
            if result["anomaly"]:
                anomalies.append(result)
        return anomalies

    @classmethod
    def _get_sensor_stats(
        cls, device_id: str, sensor_type: str, hours: int = 24
    ) -> Optional[dict]:
        """Get statistical summary of recent sensor readings."""
        cutoff = datetime.now(UTC).replace(tzinfo=None) - timedelta(hours=hours)

        pipeline = [
            {
                "$match": {
                    "device_id": device_id,
                    "sensor_type": sensor_type,
                    "timestamp": {"$gte": cutoff},
                }
            },
            {
                "$group": {
                    "_id": None,
                    "values": {"$push": "$value"},
                    "count": {"$sum": 1},
                    "mean": {"$avg": "$value"},
                    "min": {"$min": "$value"},
                    "max": {"$max": "$value"},
                }
            },
        ]

        result = list(db.sensor_readings.aggregate(pipeline))
        if not result:
            return None

        stats: dict = result[0]
        if stats.get("count", 0) < 2:
            return {"count": stats.get("count", 0), "mean": stats.get("mean"), "std": 0}

        # Calculate standard deviation
        try:
            stats["std"] = statistics.stdev(stats["values"])
        except statistics.StatisticsError:
            stats["std"] = 0

        del stats["values"]  # Remove raw values from result
        del stats["_id"]
        return stats

    @classmethod
    def get_anomaly_summary(cls, device_id: str, hours: int = 24) -> dict:
        """Get a summary of all anomalies for a device in a time period."""
        cutoff = datetime.now(UTC).replace(tzinfo=None) - timedelta(hours=hours)

        anomalies = list(
            db.anomalies.find(
                {"device_id": device_id, "timestamp": {"$gte": cutoff}}
            ).sort("timestamp", -1)
        )

        by_severity: dict[str, int] = {}
        by_sensor: dict[str, int] = {}
        for a in anomalies:
            sev = a.get("severity", "unknown")
            by_severity[sev] = by_severity.get(sev, 0) + 1

            sensor = a.get("sensor_type", "unknown")
            by_sensor[sensor] = by_sensor.get(sensor, 0) + 1

        return {
            "device_id": device_id,
            "period_hours": hours,
            "total_anomalies": len(anomalies),
            "by_severity": by_severity,
            "by_sensor": by_sensor,
            "recent": anomalies[:5],
        }

    @classmethod
    def record_anomaly(
        cls, device_id: str, sensor_type: str, value: float, severity: str, reason: str
    ) -> dict:
        """Record a detected anomaly."""
        anomaly = {
            "device_id": device_id,
            "sensor_type": sensor_type,
            "value": value,
            "severity": severity,
            "reason": reason,
            "timestamp": datetime.now(UTC).replace(tzinfo=None),
        }
        db.anomalies.insert_one(anomaly)

        if severity == "critical":
            logger.warning(
                f"CRITICAL anomaly: {device_id}/{sensor_type} = {value} ({reason})"
            )
            _notify_push(anomaly)

        return anomaly
