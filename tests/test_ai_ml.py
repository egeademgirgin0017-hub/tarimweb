"""
AI Servis Testleri
==================
ML modelleri, veri toplama ve dashboard API testleri.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from ai.training import train_models as tm
from ai.training.train_models import SimpleDecisionTree
from ai.training.train_models import SimpleLinearRegression
from ai.training.train_models import generate_training_data
from ai.training.train_models import train_duration_model
from ai.training.train_models import train_irrigation_model


class TestSimpleDecisionTree:
    """Basit karar ağacı testleri."""

    def test_fit_predict(self):
        X = [[1, 2], [3, 4], [5, 6], [7, 8], [9, 10], [11, 12]]
        y = [0, 0, 0, 1, 1, 1]
        tree = SimpleDecisionTree(max_depth=3)
        tree.fit(X, y)
        predictions = tree.predict(X)
        assert predictions == y

    def test_predict_proba(self):
        X = [[1], [2], [3], [4], [5], [6]]
        y = [0, 0, 0, 1, 1, 1]
        tree = SimpleDecisionTree(max_depth=2)
        tree.fit(X, y)
        proba = tree.predict_proba(X)
        assert len(proba) == 6
        for p in proba:
            assert len(p) == 2
            assert abs(sum(p) - 1.0) < 0.01

    def test_single_class(self):
        X = [[1], [2], [3], [4]]
        y = [1, 1, 1, 1]
        tree = SimpleDecisionTree(max_depth=2)
        tree.fit(X, y)
        assert tree.predict([[5]]) == [1]


class TestSimpleLinearRegression:
    """Basit doğrusal regresyon testleri."""

    def test_fit_predict(self):
        X = [[1], [2], [3], [4], [5]]
        y = [2, 4, 6, 8, 10]
        model = SimpleLinearRegression()
        model.fit(X, y)
        predictions = model.predict([[6]])
        assert abs(predictions[0] - 12) < 1.0

    def test_predict_shape(self):
        X = [[1, 1], [2, 3], [3, 2], [4, 5], [5, 4]]
        y = [1, 2, 3, 4, 5]
        model = SimpleLinearRegression()
        model.fit(X, y)
        predictions = model.predict([[7, 8]])
        assert len(predictions) == 1


class TestGenerateTrainingData:
    """Eğitim verisi üretme testleri."""

    def test_shape(self):
        X, y_needs, y_duration = generate_training_data(100)
        assert len(X) == 100
        assert len(y_needs) == 100
        assert len(y_duration) == 100

    def test_ranges(self):
        X, y_needs, y_duration = generate_training_data(50)
        for x in X:
            assert 10 <= x[0] <= 90  # soil_moisture
            assert 5 <= x[1] <= 45  # temperature
            assert 20 <= x[2] <= 90  # humidity
        for y in y_needs:
            assert y in [0, 1]
        for d in y_duration:
            assert 0 <= d <= 60

    def test_needs_irrigation_logic(self):
        X, y_needs, _ = generate_training_data(200)
        dry_samples = [i for i, x in enumerate(X) if x[0] < 30]
        for i in dry_samples[:10]:
            assert y_needs[i] == 1


class TestTrainModels:
    """Model eğitme testleri."""

    def test_train_irrigation(self):
        result = train_irrigation_model()
        assert "accuracy" in result
        assert 0 <= result["accuracy"] <= 1
        # Modul sabitini oku (conftest egitim ciktisini gecici dizine yonlendirir)
        assert os.path.exists(tm.IRRIGATION_MODEL)

    def test_train_duration(self):
        result = train_duration_model()
        assert "rmse" in result
        assert result["rmse"] > 0
        assert os.path.exists(tm.DURATION_MODEL)

    def test_models_saved(self):
        # Egitim sonrasi artefaktlar hedef dizinde olusmali
        train_irrigation_model()
        train_duration_model()
        assert os.path.isdir(tm.MODEL_DIR)
        assert os.path.exists(tm.IRRIGATION_MODEL)
        assert os.path.exists(tm.DURATION_MODEL)


class TestDataCollector:
    """Veri toplayıcı testleri."""

    def test_init_no_mongo(self):
        from ai.data.collector import DataCollector

        collector = DataCollector()
        assert collector is not None

    def test_get_devices_with_mongo(self):
        from ai.data.collector import DataCollector

        collector = DataCollector()
        devices = collector.get_all_devices()
        assert isinstance(devices, list)

    def test_get_history_with_mongo(self):
        from ai.data.collector import DataCollector

        collector = DataCollector()
        history = collector.get_sensor_history("test", hours=1)
        assert isinstance(history, list)


class TestAIPredictor:
    """AI tahmin servisi testleri."""

    def test_predict_irrigation(self):
        from ai.services.irrigation_predictor import IrrigationPredictor

        predictor = IrrigationPredictor()
        result = predictor.predict(
            {
                "soil_moisture": 25,
                "temperature": 35,
                "humidity": 30,
                "light": 50000,
                "wind_speed": 5,
            }
        )
        assert "needs_irrigation" in result
        assert "duration_minutes" in result
        assert "confidence" in result

    def test_predict_no_irrigation_needed(self):
        from ai.services.irrigation_predictor import IrrigationPredictor

        predictor = IrrigationPredictor()
        result = predictor.predict(
            {
                "soil_moisture": 80,
                "temperature": 15,
                "humidity": 70,
                "light": 10000,
                "wind_speed": 5,
            }
        )
        assert result["needs_irrigation"] is False

    def test_crop_recommender(self):
        from ai.services.crop_recommender import CropRecommender

        recommender = CropRecommender()
        result = recommender.recommend(
            {"soil_type": "clay", "ph": 6.5, "temperature": 25}, top_n=3
        )
        assert isinstance(result, list)
        assert len(result) <= 3

    def test_anomaly_detector(self):
        from ai.services.anomaly_detector import AnomalyDetector

        detector = AnomalyDetector()
        # soil_moisture=200 fiziksel olarak imkânsız (0-100) -> ANOMALI
        result = detector.check(
            {"soil_moisture": 200, "temperature": 30, "humidity": 50}
        )
        assert isinstance(result, list)
        assert result, "imkânsız toprak nemi anomali olarak işaretlenmeli"
        fields = {a.get("field") for a in result}
        assert "soil_moisture" in fields, f"hangi alan? {result}"

        # Normal okumalar anomali URETMEMELI
        normal = detector.check(
            {"soil_moisture": 45, "temperature": 22, "humidity": 55}
        )
        assert normal == [], f"normal okuma anomali sayıldı: {normal}"
