"""
Sulama Tahmin Modeli
====================
Sensör verilerine göre sulama önerisi yapar.
Basit regresyon modeli ile çalışır.
"""

import logging
import os
import pickle
from datetime import UTC
from datetime import datetime

logger = logging.getLogger(__name__)

# ai/models/irrigation_model.pkl (testler monkeypatch ile ezer)
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODEL_PATH = os.path.join(BASE_DIR, "models", "irrigation_model.pkl")


def get_service(service_name: str = "irrigation"):
    """Get a service by name."""
    if service_name == "irrigation":
        from .irrigation_predictor import IrrigationPredictor

        return IrrigationPredictor()
    return None


class IrrigationPredictor:
    """Sulama ihtiyacını tahmin eden model."""

    def __init__(self):
        self.model = None
        self.features = [
            "soil_moisture",
            "temperature",
            "humidity",
            "light",
            "wind_speed",
        ]
        self._load_model()

    def _load_model(self):
        """Eğitilmiş modeli yükle."""
        if os.path.exists(MODEL_PATH):
            with open(MODEL_PATH, "rb") as f:
                self.model = pickle.load(f)

    def predict(self, sensor_data: dict) -> dict:
        """
        Sulama tahmini yap.

        Args:
            sensor_data: Sensör değerleri
                - soil_moisture: Toprak nemı (%)
                - temperature: Sıcaklık (°C)
                - humidity: Hava nemi (%)
                - light: Işık şiddeti (lux)
                - wind_speed: Rüzgar hızı (m/s)

        Returns:
            Tahmin sonucu
                - needs_irrigation: Sulama gerekli mi (bool)
                - confidence: Güven skoru (0-1)
                - duration_minutes: Önerilen süre (dakika)
                - reason: Açıklama
        """
        # Basit kural tabanlı sistem (ML model yoksa)
        soil = sensor_data.get("soil_moisture", 50)
        temp = sensor_data.get("temperature", 25)
        humidity = sensor_data.get("humidity", 50)

        # Sulama gereksinimi hesapla
        need_score = 0
        reasons = []

        if soil < 30:
            need_score += 40
            reasons.append("Toprak nemı çok düşük")
        elif soil < 50:
            need_score += 20
            reasons.append("Toprak nemı düşük")

        if temp > 30:
            need_score += 25
            reasons.append("Sıcaklık yüksek")

        if humidity < 40:
            need_score += 20
            reasons.append("Hava nemı düşük")

        needs_irrigation = need_score > 50
        confidence = min(need_score / 100, 1.0)

        # Süre hesapla
        if needs_irrigation:
            duration = int(15 + (50 - soil) * 0.5 + (temp - 25) * 0.3)
            duration = max(10, min(duration, 60))
        else:
            duration = 0

        return {
            "needs_irrigation": needs_irrigation,
            "confidence": round(confidence, 2),
            "duration_minutes": duration,
            "reason": "; ".join(reasons) if reasons else "Sulama gerekli değil",
            "timestamp": datetime.now(UTC).isoformat(),
        }

    def train(self, training_data: list):
        """
        Modeli eğit (scikit-learn ile gerçek model eğitimi).

        Args:
            training_data: Eğitim verisi listesi.
                         Her öğe şu anahtarları bekler:
                             - soil_moisture (float): Toprak nemi (%)
                             - temperature (float): Sıcaklık (°C)
                             - humidity (float): Hava nemi (%)
                             - light (float): Işık şiddeti (lux)
                             - wind_speed (float): Rüzgar hızı (m/s)
                             - needs_irrigation (int/bool): Hedef (0/1)
                             - duration_minutes (int, isteğe bağlı): Süre
        """
        if not training_data:
            raise ValueError("Eğitim verisi boş olamaz")

        features, labels = [], []
        for sample in training_data:
            features.append(
                [
                    sample.get("soil_moisture", 50),
                    sample.get("temperature", 25),
                    sample.get("humidity", 50),
                    sample.get("light", 0),
                    sample.get("wind_speed", 0),
                ]
            )
            labels.append(int(sample.get("needs_irrigation", 0)))

        if len(features) < 2:
            raise ValueError("En az 2 eğitim örneği gerekli")

        from sklearn.ensemble import RandomForestClassifier
        from sklearn.metrics import accuracy_score
        from sklearn.model_selection import train_test_split

        X_train, X_val, y_train, y_val = train_test_split(
            features,
            labels,
            test_size=0.2,
            random_state=42,
            stratify=labels if len(set(labels)) > 1 else None,
        )

        self.model = RandomForestClassifier(
            n_estimators=100,
            max_depth=6,
            min_samples_split=4,
            random_state=42,
        )
        self.model.fit(X_train, y_train)

        if len(X_val) > 0:
            y_pred = self.model.predict(X_val)
            self.validation_accuracy = round(accuracy_score(y_val, y_pred), 4)
        else:
            self.validation_accuracy = None

        os.makedirs(os.path.dirname(MODEL_PATH), exist_ok=True)
        with open(MODEL_PATH, "wb") as f:
            pickle.dump(self.model, f)

        if len(training_data) < 10:
            logger.warning(
                "Eğitim verisi az: %d örnek (sklearn modeli %s, validation acc %s)",
                len(training_data),
                type(self.model).__name__,
                self.validation_accuracy,
            )
