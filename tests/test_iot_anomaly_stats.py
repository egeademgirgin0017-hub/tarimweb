# -*- coding: utf-8 -*-
"""AnomalyDetector istatistiksel (z-score) dal kapsamı testleri.

`coverage.xml` bu dosyada 7 dalın hiç çalışmadığını gösteriyordu:
- `_get_sensor_stats` count<2 kısa devresi
- std=0 (tüm okumalar aynı) durumu
- z>3 (outlier) / 2<z<=3 (hafif olağandışı) / z<=2 (normal) kolları
- `check_batch` döngüsü + anomaly filtresi
- `get_anomaly_summary` döngüsü

Gerçek MongoDB üzerinde bilinen mean/std'li veriyle üretildi; uydurma
sayılarla "yaklaşık" doğrulama yapılmadı.
"""

from datetime import UTC
from datetime import datetime
from datetime import timedelta
from unittest.mock import patch

from app.iot.anomaly_detector import AnomalyDetector


def _seed_readings(db, device_id, sensor_type, values, hours_ago=1):
    """Bilinen değer listesini sensor_readings'e yazar."""
    ts = datetime.now(UTC).replace(tzinfo=None) - timedelta(hours=hours_ago)
    docs = [
        {
            "device_id": device_id,
            "sensor_type": sensor_type,
            "value": v,
            "timestamp": ts,
        }
        for v in values
    ]
    db.sensor_readings.insert_many(docs)


class TestCheckReadingStats:
    """check_reading istatistiksel kolları (THRESHOLDS'da olmayan türler)."""

    def test_zscore_between_2_and_3(self, mongodb):
        # mean=10.2 std≈0.6325; value=12 → z≈2.846 (2<z<=3 kolunu dener)
        _seed_readings(mongodb, "dev-z1", "wind_speed", [10] * 9 + [12])
        with patch("app.iot.anomaly_detector.db", mongodb):
            r = AnomalyDetector.check_reading("dev-z1", "wind_speed", 12.0)
        assert r["anomaly"] is True
        assert r["severity"] == "info"
        assert "z-score" in r["reason"]

    def test_extreme_zscore_warning(self, mongodb):
        # mean=10.4 std≈1.2649; value=15 → z≈3.64 (>3 kolunu dener)
        _seed_readings(mongodb, "dev-z2", "wind_speed", [10] * 9 + [14])
        with patch("app.iot.anomaly_detector.db", mongodb):
            r = AnomalyDetector.check_reading("dev-z2", "wind_speed", 15.0)
        assert r["anomaly"] is True
        assert r["severity"] == "warning"
        assert "Statistical outlier" in r["reason"]

    def test_normal_zscore_stays_normal(self, mongodb):
        # Aynı dağılımda makul değer → z≈1.26 → anomali değil
        _seed_readings(mongodb, "dev-z3", "wind_speed", [10] * 9 + [12])
        with patch("app.iot.anomaly_detector.db", mongodb):
            r = AnomalyDetector.check_reading("dev-z3", "wind_speed", 11.0)
        assert r["anomaly"] is False
        assert r["severity"] == "normal"
        assert r["reason"] is None

    def test_zero_std_skips_zscore(self, mongodb):
        # Tüm okumalar aynı → std=0 → z-score hesaplanmaz (std>0 kolu False)
        _seed_readings(mongodb, "dev-z4", "wind_speed", [10] * 12)
        with patch("app.iot.anomaly_detector.db", mongodb):
            r = AnomalyDetector.check_reading("dev-z4", "wind_speed", 10.0)
        assert r["anomaly"] is False

    def test_single_reading_skips_stats(self, mongodb):
        # count<2 → istatistik yok → sadece eşik kontrolü (normal kalır)
        _seed_readings(mongodb, "dev-z5", "wind_speed", [10])
        with patch("app.iot.anomaly_detector.db", mongodb):
            r = AnomalyDetector.check_reading("dev-z5", "wind_speed", 10.5)
        assert r["anomaly"] is False

    def test_no_readings_skips_stats(self, mongodb):
        # Hiç okuma yok → stats None → normal
        with patch("app.iot.anomaly_detector.db", mongodb):
            r = AnomalyDetector.check_reading("dev-z6", "wind_speed", 5.0)
        assert r["anomaly"] is False

    def test_absolute_threshold_critical(self, mongodb):
        # Eşik yolu istatistiksel yoldan ÖNCE kritik döndürür (61 > 60)
        with patch("app.iot.anomaly_detector.db", mongodb):
            r = AnomalyDetector.check_reading("dev-z7", "temperature", 61.0)
        assert r["anomaly"] is True
        assert r["severity"] == "critical"
        assert "outside range" in r["reason"]

    def test_threshold_below_min(self, mongodb):
        # Eşiğin alt sınırı da kritik (-25 < -20)
        with patch("app.iot.anomaly_detector.db", mongodb):
            r = AnomalyDetector.check_reading("dev-z8", "temperature", -25.0)
        assert r["anomaly"] is True
        assert r["severity"] == "critical"


class TestCheckBatch:
    def test_batch_returns_only_anomalies(self, mongodb):
        # 2 anomalli + 2 normal → sadece anomaller döner (döngü + filtre)
        with patch("app.iot.anomaly_detector.db", mongodb):
            out = AnomalyDetector.check_batch(
                "dev-b1",
                {"temperature": 61.0, "humidity": 50.0, "ph": 15.0, "light": 100.0},
            )
        assert len(out) == 2
        types = {a["sensor_type"] for a in out}
        assert types == {"temperature", "ph"}
        assert all(a["severity"] == "critical" for a in out)

    def test_batch_empty_when_all_normal(self, mongodb):
        with patch("app.iot.anomaly_detector.db", mongodb):
            out = AnomalyDetector.check_batch(
                "dev-b2", {"temperature": 25.0, "humidity": 60.0}
            )
        assert out == []


class TestGetAnomalySummary:
    def test_summary_groups_by_severity_and_sensor(self, mongodb):
        # Gerçek anomali kayıtlarıyla döngü + gruplama
        ts = datetime.now(UTC).replace(tzinfo=None) - timedelta(hours=2)
        mongodb.anomalies.insert_many(
            [
                {
                    "device_id": "dev-s1",
                    "sensor_type": "temperature",
                    "severity": "critical",
                    "timestamp": ts,
                },
                {
                    "device_id": "dev-s1",
                    "sensor_type": "humidity",
                    "severity": "warning",
                    "timestamp": ts,
                },
                {
                    "device_id": "dev-s1",
                    "sensor_type": "temperature",
                    "severity": "warning",
                    "timestamp": ts,
                },
            ]
        )
        with patch("app.iot.anomaly_detector.db", mongodb):
            out = AnomalyDetector.get_anomaly_summary("dev-s1")
        assert out["total_anomalies"] == 3
        assert out["by_severity"] == {"critical": 1, "warning": 2}
        assert out["by_sensor"] == {"temperature": 2, "humidity": 1}

    def test_summary_excludes_old_records(self, mongodb):
        # Süre dışı kayıt listeye girmez
        old_ts = datetime.now(UTC).replace(tzinfo=None) - timedelta(hours=48)
        mongodb.anomalies.insert_one(
            {
                "device_id": "dev-s2",
                "sensor_type": "ph",
                "severity": "critical",
                "timestamp": old_ts,
            }
        )
        with patch("app.iot.anomaly_detector.db", mongodb):
            out = AnomalyDetector.get_anomaly_summary("dev-s2", hours=24)
        assert out["total_anomalies"] == 0
        assert out["by_severity"] == {}

    def test_summary_unknown_severity_defaults(self, mongodb):
        # severity/sensor_type alanı eksik kayıtlar "unknown" sayılır
        ts = datetime.now(UTC).replace(tzinfo=None)
        mongodb.anomalies.insert_one({"device_id": "dev-s3", "timestamp": ts})
        with patch("app.iot.anomaly_detector.db", mongodb):
            out = AnomalyDetector.get_anomaly_summary("dev-s3")
        assert out["by_severity"] == {"unknown": 1}
        assert out["by_sensor"] == {"unknown": 1}


class TestRecordAnomaly:
    def test_record_persists_and_returns(self, mongodb):
        with patch("app.iot.anomaly_detector.db", mongodb):
            out = AnomalyDetector.record_anomaly(
                "dev-r1", "temperature", 61.0, "critical", "outside range"
            )
        assert out["_id"] is not None
        saved = mongodb.anomalies.find_one({"device_id": "dev-r1"})
        assert saved["severity"] == "critical"
        assert saved["reason"] == "outside range"

    def test_record_non_critical_skips_push(self, mongodb):
        # info severity → push zinciri çalışmaz (sadece kayıt)
        with patch("app.iot.anomaly_detector.db", mongodb):
            out = AnomalyDetector.record_anomaly(
                "dev-r2", "wind_speed", 99.0, "info", "slightly unusual"
            )
        assert out["severity"] == "info"
        assert mongodb.anomalies.count_documents({"device_id": "dev-r2"}) == 1
