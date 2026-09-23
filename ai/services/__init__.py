"""
Sulama Tahmin Modeli
====================
Sensör verilerine göre sulama önerisi yapar.
Basit regresyon modeli ile çalışır.
"""

import os
import pickle
from datetime import UTC
from datetime import datetime
from datetime import timedelta

MODEL_PATH = os.path.join(
    os.path.dirname(__file__), "..", "models", "irrigation_model.pkl"
)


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
        Modeli eğit (gelecekte ML için).

        Args:
            training_data: Eğitim verisi listesi
        """
        # TODO: scikit-learn ile gerçek model eğitimi
        pass
