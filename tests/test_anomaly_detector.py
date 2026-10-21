"""
AnomalyDetector testleri — ai/services/anomaly_detector.py

Kapsam hedefi: %100 (check, check_batch, detect_sensor_failure, detect_trend)
"""

from ai.services.anomaly_detector import AnomalyDetector


class TestAnomalyDetectorCheck:
    """check() metodu testleri."""

    def test_normal_values_no_anomaly(self):
        detector = AnomalyDetector()
        result = detector.check(
            {
                "soil_moisture": 45,
                "temperature": 22,
                "humidity": 60,
            }
        )
        assert result == []

    def test_out_of_range_soil_moisture_high(self):
        detector = AnomalyDetector()
        result = detector.check({"soil_moisture": 150})
        assert len(result) == 1
        assert result[0]["field"] == "soil_moisture"
        assert result[0]["type"] == "out_of_range"
        assert result[0]["severity"] == "high"

    def test_out_of_range_temperature_low(self):
        detector = AnomalyDetector()
        result = detector.check({"temperature": -20})
        assert len(result) == 1
        assert result[0]["field"] == "temperature"
        assert result[0]["type"] == "out_of_range"

    def test_out_of_range_humidity_high(self):
        detector = AnomalyDetector()
        result = detector.check({"humidity": 120})
        assert len(result) == 1
        assert result[0]["field"] == "humidity"
        assert result[0]["type"] == "out_of_range"

    def test_out_of_range_light(self):
        detector = AnomalyDetector()
        result = detector.check({"light": 200000})
        assert len(result) == 1
        assert result[0]["field"] == "light"
        assert result[0]["type"] == "out_of_range"

    def test_out_of_range_ph(self):
        detector = AnomalyDetector()
        result = detector.check({"ph": 15})
        assert len(result) == 1
        assert result[0]["field"] == "ph"
        assert result[0]["type"] == "out_of_range"

    def test_ignores_non_numeric_fields(self):
        detector = AnomalyDetector()
        result = detector.check(
            {
                "device_id": "sensor-1",
                "timestamp": "2024-01-01",
                "_id": "abc123",
                "soil_moisture": 45,
            }
        )
        assert len(result) == 0

    def test_ignores_unknown_fields(self):
        detector = AnomalyDetector()
        result = detector.check({"unknown_sensor": 999})
        assert len(result) == 0

    def test_critical_low_soil_moisture(self):
        detector = AnomalyDetector()
        result = detector.check({"soil_moisture": 5})
        # 5 aralik icinde (0-100), sadece critical_low tetiklenir
        assert len(result) == 1
        assert result[0]["type"] == "critical_low"
        assert result[0]["severity"] == "critical"
        assert "Acil sulama" in result[0]["message"]

    def test_critical_high_temperature(self):
        detector = AnomalyDetector()
        result = detector.check({"temperature": 50})
        # 50 aralik icinde (-10-50), sadece critical_high tetiklenir
        assert len(result) == 1
        assert result[0]["type"] == "critical_high"
        assert result[0]["severity"] == "critical"
        assert "zarar görebilir" in result[0]["message"]

    def test_boundary_values_no_anomaly(self):
        detector = AnomalyDetector()
        # Sınır değerler (min ve max dahil), soil_moisture=10 ise critical_low TETIKLEMEZ
        result = detector.check(
            {
                "soil_moisture": 10,
                "temperature": -10,
                "humidity": 100,
                "light": 100000,
                "wind_speed": 50,
                "ph": 14,
                "ec": 10,
            }
        )
        assert result == []


class TestAnomalyDetectorCheckBatch:
    """check_batch() metodu testleri."""

    def test_check_batch_empty(self):
        detector = AnomalyDetector()
        result = detector.check_batch([])
        assert result == []

    def test_check_batch_with_anomalies(self):
        detector = AnomalyDetector()
        readings = [
            {"device_id": "d1", "timestamp": "t1", "soil_moisture": 5},
            {"device_id": "d2", "timestamp": "t2", "temperature": 22},
        ]
        result = detector.check_batch(readings)
        assert len(result) == 1
        assert result[0]["device_id"] == "d1"
        assert len(result[0]["anomalies"]) >= 1

    def test_check_batch_no_anomalies(self):
        detector = AnomalyDetector()
        readings = [
            {"device_id": "d1", "timestamp": "t1", "soil_moisture": 45},
            {"device_id": "d2", "timestamp": "t2", "temperature": 22},
        ]
        result = detector.check_batch(readings)
        assert result == []


class TestAnomalyDetectorDetectSensorFailure:
    """detect_sensor_failure() metodu testleri."""

    def test_empty_history(self):
        detector = AnomalyDetector()
        result = detector.detect_sensor_failure([])
        assert result["status"] == "unknown"
        assert result["samples"] == 0

    def test_insufficient_data(self):
        detector = AnomalyDetector()
        result = detector.detect_sensor_failure([1.0, 2.0])
        assert result["status"] == "insufficient_data"
        assert result["samples"] == 2

    def test_all_zeros_failure(self):
        detector = AnomalyDetector()
        result = detector.detect_sensor_failure([0.0, 0.0, 0.0, 0.0])
        assert result["status"] == "failure"
        assert result["samples"] == 4

    def test_all_same_stuck(self):
        detector = AnomalyDetector()
        result = detector.detect_sensor_failure([25.0, 25.0, 25.0])
        assert result["status"] == "stuck"
        assert result["samples"] == 3

    def test_mean_below_one_failure(self):
        detector = AnomalyDetector()
        result = detector.detect_sensor_failure([0.5, 0.3, 0.2])
        assert result["status"] == "failure"

    def test_normal_readings_ok(self):
        detector = AnomalyDetector()
        result = detector.detect_sensor_failure([20.5, 21.0, 20.8, 21.2])
        assert result["status"] == "ok"


class TestAnomalyDetectorDetectTrend:
    """detect_trend() metodu testleri."""

    def test_insufficient_history(self):
        detector = AnomalyDetector()
        result = detector.detect_trend([10, 20])
        assert result["trend"] == "unknown"

    def test_increasing_trend(self):
        detector = AnomalyDetector()
        result = detector.detect_trend([10, 15, 25, 30])
        assert result["trend"] == "increasing"

    def test_decreasing_trend(self):
        detector = AnomalyDetector()
        result = detector.detect_trend([30, 25, 15, 10])
        assert result["trend"] == "decreasing"

    def test_stable_trend(self):
        detector = AnomalyDetector()
        result = detector.detect_trend([20, 21, 19, 20])
        assert result["trend"] == "stable"

    def test_returns_average_and_current(self):
        detector = AnomalyDetector()
        result = detector.detect_trend([10, 20, 30])
        assert result["current"] == 30
        assert result["average"] == 20.0
