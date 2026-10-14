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
from unittest.mock import MagicMock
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


def test_stats_stdev_statistics_error_yields_zero_std():
    """statistics.stdev StatisticsError verirse std=0 kabul edilir, stats döner.

    `_get_sensor_stats` iki okumada stdev güvenli olsa da savunma amaçlı
    try/except vardır; mock ile StatisticsError tetikleyip std=0 kolunu
    ve sonucun bozulmadığını doğrularuz.
    """
    import statistics

    class _AggResult:
        def __init__(self, docs):
            self._docs = docs

        def __iter__(self):
            return iter(self._docs)

    class _SensorReadings:
        def aggregate(self, pipeline):
            return _AggResult(
                [{"_id": None, "count": 3, "mean": 10.0, "values": [10, 10, 10]}]
            )

    class _DB:
        sensor_readings = _SensorReadings()

    with (
        patch("app.iot.anomaly_detector.db", _DB()),
        patch.object(
            statistics, "stdev", side_effect=statistics.StatisticsError("identical")
        ),
    ):
        stats = AnomalyDetector._get_sensor_stats("dev-s", "wind_speed", hours=1)

    # StatisticsError yakalanıp std=0 atanır; `values` temizlenir, `_id` silinir.
    assert stats["std"] == 0
    assert stats["count"] == 3
    assert "values" not in stats
    assert "_id" not in stats


# ===== _notify_push: push bildirim zinciri (§10.3) =====


class TestNotifyPush:
    """`_notify_push` dalları: app bağlamı, PUSH_ON_ANOMALY kapatması,
    abone yokluğu, başarılı gönderim ve dar except."""

    def _anomaly(self):
        return {
            "device_id": "dev-p",
            "sensor_type": "temperature",
            "value": 61.0,
            "severity": "critical",
            "reason": "outside range",
        }

    def test_no_app_context_returns_early(self):
        """Flask app bağlamı yoksa sessizce döner (sensör akışı bozulmaz)."""
        from app.iot.anomaly_detector import _notify_push

        mock_db = MagicMock()
        with patch("app.iot.anomaly_detector.db", mock_db):
            _notify_push(self._anomaly())  # has_app_context() False → return
        # Bağlam yokken db'ye hiç dokunulmaz (erken dönüş).
        mock_db.push_subscriptions.find.assert_not_called()

    def test_push_disabled_by_config_skips(self, app):
        """PUSH_ON_ANOMALY=False ise bildirim zinciri çalışmaz."""
        from app.iot.anomaly_detector import _notify_push

        app.config["PUSH_ON_ANOMALY"] = False
        db = MagicMock()
        with patch("app.iot.anomaly_detector.db", db):
            with app.app_context():
                _notify_push(self._anomaly())
        # Abone sorgusu hiç yapılmaz.
        db.push_subscriptions.find.assert_not_called()

    def test_no_subscribers_returns_early(self, app):
        """Hiç abone yoksa _send_one çağrılmaz."""
        from app.iot.anomaly_detector import _notify_push

        db = MagicMock()
        db.push_subscriptions.find.return_value = []
        with (
            patch("app.iot.anomaly_detector.db", db),
            patch("app.push.utils._send_one") as send_one,
        ):
            with app.app_context():
                _notify_push(self._anomaly())
        send_one.assert_not_called()

    def test_sends_to_each_subscriber(self, app):
        """Aboneler varsa her birine gönderim denenir, sayı loglanır."""
        from app.iot.anomaly_detector import _notify_push

        db = MagicMock()
        db.push_subscriptions.find.return_value = [
            {"endpoint": "e1"},
            {"endpoint": "e2"},
        ]
        with (
            patch("app.iot.anomaly_detector.db", db),
            patch("app.push.utils._send_one", side_effect=[True, False]) as send_one,
        ):
            with app.app_context():
                _notify_push(self._anomaly())
        # İki abone de denenir (1 başarılı, 1 başarısız).
        assert send_one.call_count == 2

    def test_import_error_is_swallowed(self, app):
        """push modülü yoksa (ImportError) sessizce yutulur."""
        from app.iot.anomaly_detector import _notify_push

        db = MagicMock()
        db.push_subscriptions.find.return_value = [{"endpoint": "e1"}]
        with (
            patch("app.iot.anomaly_detector.db", db),
            patch(
                "app.push.utils._send_one", side_effect=ImportError("no push")
            ) as send_one,
        ):
            with app.app_context():
                _notify_push(self._anomaly())  # except ImportError → log, return
        # Gönderim denenir ama ImportError yutulur (hata yayılmaz).
        assert send_one.called

    def test_db_error_is_swallowed(self, app):
        """Abone sorgusu PyMongoError verirse sessizce yutulur."""
        from pymongo.errors import PyMongoError

        from app.iot.anomaly_detector import _notify_push

        db = MagicMock()
        db.push_subscriptions.find.side_effect = PyMongoError("down")
        with patch("app.iot.anomaly_detector.db", db):
            with app.app_context():
                _notify_push(self._anomaly())  # except PyMongoError → log, return
        # Abone sorgusu denenir ama hata yayılmaz.
        db.push_subscriptions.find.assert_called_once()


def test_record_critical_triggers_push(app):
    """severity='critical' → _notify_push çağrılır (kritik yol)."""
    from app.iot.anomaly_detector import AnomalyDetector

    db = MagicMock()
    with (
        patch("app.iot.anomaly_detector.db", db),
        patch("app.iot.anomaly_detector._notify_push") as notify,
    ):
        out = AnomalyDetector.record_anomaly(
            "dev-c", "temperature", 61.0, "critical", "outside range"
        )

    assert out["severity"] == "critical"
    notify.assert_called_once()
