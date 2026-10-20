"""
Çiftlik Verim Tahmini Servisi
============================

Toprak verisi, hava koşulları ve geçmiş verim verilerine dayalı
verim tahmini modeli. Tüm mantık `ai/` modülü içinde tutulur.
"""

from datetime import UTC
from datetime import datetime
from typing import Any


class YieldPredictor:
    """
    Çiftlik verimini tahmin eden servis.

    Girdiler:
        - soil_moisture: Toprak nemi (%)
        - temperature: Ortalama sıcaklık (°C)
        - humidity: Ortalama hava nemi (%)
        - ph: Toprak pH değeri
        - nitrogen: Azot seviyesi (kg/da)
        - phosphorus: Fosfor seviyesi (kg/da)
        - potassium: Potasyum seviyesi (kg/da)
        - rainfall: Yağış miktarı (mm)
        - crop_type: Ürün tipi (string)
        - field_area_da: Alan büyüklüğü (dekar)

    Çıktı:
        - predicted_yield_kg_da: Tahmini verim (kg/da)
        - confidence: Güven skoru (0-1)
        - risk_factors: Risk faktörleri listesi
        - recommendations: İyileştirme önerileri
    """

    # Ürün bazlı ideal aralıklar ve baz verimler (kg/da)
    CROP_PROFILES: dict[str, dict] = {
        "buğday": {
            "base_yield": 450,
            "ideal_ph": (6.0, 7.5),
            "ideal_nitrogen": (80, 120),
            "ideal_phosphorus": (40, 80),
            "ideal_potassium": (60, 100),
            "ideal_temp": (15, 24),
            "ideal_humidity": (50, 70),
            "ideal_rainfall": (350, 550),
        },
        "mısır": {
            "base_yield": 1100,
            "ideal_ph": (5.8, 7.0),
            "ideal_nitrogen": (150, 220),
            "ideal_phosphorus": (60, 100),
            "ideal_potassium": (100, 140),
            "ideal_temp": (21, 30),
            "ideal_humidity": (60, 80),
            "ideal_rainfall": (500, 800),
        },
        "domates": {
            "base_yield": 8000,
            "ideal_ph": (6.0, 6.8),
            "ideal_nitrogen": (200, 300),
            "ideal_phosphorus": (80, 120),
            "ideal_potassium": (250, 350),
            "ideal_temp": (18, 27),
            "ideal_humidity": (60, 75),
            "ideal_rainfall": (400, 600),
        },
        "patates": {
            "base_yield": 3500,
            "ideal_ph": (5.0, 6.5),
            "ideal_nitrogen": (120, 180),
            "ideal_phosphorus": (60, 100),
            "ideal_potassium": (200, 300),
            "ideal_temp": (15, 20),
            "ideal_humidity": (60, 80),
            "ideal_rainfall": (450, 650),
        },
        "soğan": {
            "base_yield": 2500,
            "ideal_ph": (6.0, 7.0),
            "ideal_nitrogen": (100, 150),
            "ideal_phosphorus": (50, 90),
            "ideal_potassium": (150, 220),
            "ideal_temp": (13, 24),
            "ideal_humidity": (65, 80),
            "ideal_rainfall": (300, 500),
        },
        "biber": {
            "base_yield": 4000,
            "ideal_ph": (5.5, 7.0),
            "ideal_nitrogen": (150, 200),
            "ideal_phosphorus": (70, 110),
            "ideal_potassium": (200, 300),
            "ideal_temp": (18, 27),
            "ideal_humidity": (60, 70),
            "ideal_rainfall": (400, 600),
        },
    }

    def __init__(self):
        self.version = "1.0.0"

    def predict(self, conditions: dict) -> dict:
        """
        Verim tahmini yapar.

        Args:
            conditions: Çiftlik ve sensör koşulları dict'i

        Returns:
            Tahmin sonucu dict'i
        """
        crop_type = conditions.get("crop_type", "buğday").lower()
        profile = self.CROP_PROFILES.get(crop_type, self.CROP_PROFILES["buğday"])

        base_yield = float(profile["base_yield"])

        # Her faktör için 0-1 arası puan (1 = ideal)
        scores = {
            "ph": self._score_range(
                conditions.get("ph", 6.5),
                profile["ideal_ph"],
            ),
            "nitrogen": self._score_range(
                conditions.get("nitrogen", 100),
                profile["ideal_nitrogen"],
            ),
            "phosphorus": self._score_range(
                conditions.get("phosphorus", 70),
                profile["ideal_phosphorus"],
            ),
            "potassium": self._score_range(
                conditions.get("potassium", 120),
                profile["ideal_potassium"],
            ),
            "temperature": self._score_range(
                conditions.get("temperature", 20),
                profile["ideal_temp"],
            ),
            "humidity": self._score_range(
                conditions.get("humidity", 60),
                profile["ideal_humidity"],
            ),
            "rainfall": self._score_range(
                conditions.get("rainfall", 500),
                profile["ideal_rainfall"],
            ),
            "soil_moisture": self._score_range(
                conditions.get("soil_moisture", 50),
                (40, 70),
            ),
        }

        # Ağırlıklı ortalama güven skoru (ph ve nitrogen daha ağırlıklı)
        weights = {
            "ph": 0.15,
            "nitrogen": 0.15,
            "phosphorus": 0.10,
            "potassium": 0.10,
            "temperature": 0.15,
            "humidity": 0.10,
            "rainfall": 0.15,
            "soil_moisture": 0.15,
        }
        confidence = round(
            sum(scores[k] * weights[k] for k in weights), 2
        )

        # Verim tahmini: base_yield * confidence * küçük varyans
        predicted_yield = round(base_yield * confidence, 1)

        # Risk faktörleri
        risk_factors = []
        for factor, score in scores.items():
            if score < 0.5:
                risk_factors.append(
                    {
                        "factor": factor,
                        "score": round(score, 2),
                        "severity": "high" if score < 0.3 else "medium",
                    }
                )

        # İyileştirme önerileri
        recommendations = self._generate_recommendations(
            conditions, profile, scores
        )

        return {
            "crop_type": crop_type,
            "predicted_yield_kg_da": predicted_yield,
            "predicted_yield_total_kg": round(
                predicted_yield * conditions.get("field_area_da", 1), 1
            ),
            "field_area_da": conditions.get("field_area_da", 1),
            "confidence": confidence,
            "factor_scores": {k: round(v, 2) for k, v in scores.items()},
            "risk_factors": risk_factors,
            "recommendations": recommendations,
            "model_version": self.version,
            "timestamp": datetime.now(UTC).isoformat(),
        }

    @staticmethod
    def _score_range(value: float, ideal: tuple[float, float]) -> float:
        """Değerin ideal aralıktaki konumuna göre 0-1 arası puan."""
        try:
            value = float(value)
        except (TypeError, ValueError):
            return 0.0

        lo, hi = float(ideal[0]), float(ideal[1])
        if lo <= value <= hi:
            return 1.0
        if value < lo:
            return max(0.0, 1.0 - (lo - value) / max(lo, 1.0))
        return max(0.0, 1.0 - (value - hi) / max(hi, 1.0))

    def _generate_recommendations(
        self, conditions: dict, profile: dict, scores: dict
    ) -> list[str]:
        """İyileştirme önerileri üretir."""
        recs = []

        if scores.get("ph", 1.0) < 0.5:
            recs.append(
                f"Toprak pH'{conditions.get('ph')}' ideal aralık ({profile['ideal_ph'][0]}–{profile['ideal_ph'][1]}) dışında."
            )
        if scores.get("nitrogen", 1.0) < 0.5:
            recs.append(
                f"Azot gübresi önerilir (hedef: {profile['ideal_nitrogen'][0]}–{profile['ideal_nitrogen'][1]} kg/da)."
            )
        if scores.get("phosphorus", 1.0) < 0.5:
            recs.append(
                f"Fosfor gübresi önerilir (hedef: {profile['ideal_phosphorus'][0]}–{profile['ideal_phosphorus'][1]} kg/da)."
            )
        if scores.get("potassium", 1.0) < 0.5:
            recs.append(
                f"Potasyum gübresi önerilir (hedef: {profile['ideal_potassium'][0]}–{profile['ideal_potassium'][1]} kg/da)."
            )
        if scores.get("temperature", 1.0) < 0.5:
            recs.append(
                f"Sıcaklık ideal aralık dışında ({profile['ideal_temp'][0]}–{profile['ideal_temp'][1]} °C)."
            )
        if scores.get("rainfall", 1.0) < 0.5:
            recs.append(
                f"Yağış miktarı ideal aralık dışında ({profile['ideal_rainfall'][0]}–{profile['ideal_rainfall'][1]} mm). Sulama planlaması önerilir."
            )

        if not recs:
            recs.append("Koşullar ideal. Mevcut verim seviyesi sürdürülebilir.")

        return recs

    def predict_batch(self, conditions_list: list[dict]) -> list[dict]:
        """Birden fazla çiftlik için toplu tahmin."""
        return [self.predict(c) for c in conditions_list]