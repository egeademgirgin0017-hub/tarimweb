"""
Mahsul Öneri Servisi
====================
Toprak ve hava koşullarına göre mahsul önerisi.
"""

from typing import Any
from typing import Dict
from typing import List

# Mahsul veritabanı
CROPS = {
    "buğday": {
        "name": "Buğday",
        "soil_moisture_range": (30, 60),
        "temp_range": (10, 25),
        "humidity_range": (40, 70),
        "season": "kış",
        "icon": "🌾",
    },
    "mısır": {
        "name": "Mısır",
        "soil_moisture_range": (40, 70),
        "temp_range": (20, 35),
        "humidity_range": (50, 80),
        "season": "yaz",
        "icon": "🌽",
    },
    "domates": {
        "name": "Domates",
        "soil_moisture_range": (50, 80),
        "temp_range": (20, 30),
        "humidity_range": (40, 60),
        "season": "yaz",
        "icon": "🍅",
    },
    "salatalık": {
        "name": "Salatalık",
        "soil_moisture_range": (60, 90),
        "temp_range": (18, 28),
        "humidity_range": (50, 70),
        "season": "yaz",
        "icon": "🥒",
    },
    "patates": {
        "name": "Patates",
        "soil_moisture_range": (40, 70),
        "temp_range": (15, 22),
        "humidity_range": (60, 80),
        "season": "ilkbahar",
        "icon": "🥔",
    },
    "soğan": {
        "name": "Soğan",
        "soil_moisture_range": (35, 65),
        "temp_range": (12, 25),
        "humidity_range": (40, 60),
        "season": "ilkbahar",
        "icon": "🧅",
    },
    "biber": {
        "name": "Biber",
        "soil_moisture_range": (45, 75),
        "temp_range": (20, 30),
        "humidity_range": (40, 65),
        "season": "yaz",
        "icon": "🌶️",
    },
    "havuç": {
        "name": "Havuç",
        "soil_moisture_range": (40, 70),
        "temp_range": (15, 25),
        "humidity_range": (50, 70),
        "season": "ilkbahar",
        "icon": "🥕",
    },
    "çavdar": {
        "name": "Çavdar",
        "soil_moisture_range": (25, 55),
        "temp_range": (8, 22),
        "humidity_range": (35, 65),
        "season": "kış",
        "icon": "🌾",
    },
    "yulaf": {
        "name": "Yulaf",
        "soil_moisture_range": (30, 60),
        "temp_range": (10, 20),
        "humidity_range": (45, 70),
        "season": "kış",
        "icon": "🌾",
    },
}


class CropRecommender:
    """Mahsul öneri sistemi."""

    def recommend(self, conditions: dict, top_n: int = 5) -> List[Dict]:
        """
        Koşullara göre mahsul öner.

        Args:
            conditions: Toprak/hava koşulları
            top_n: Kaç öneri dönecek

        Returns:
            Önerilen mahsulleri ve uyumluluk skorları
        """
        soil_moisture = conditions.get("soil_moisture", 50)
        temperature = conditions.get("temperature", 20)
        humidity = conditions.get("humidity", 50)

        scored_crops: List[Dict[str, Any]] = []

        for crop_id, crop in CROPS.items():
            score = self._calculate_score(crop, soil_moisture, temperature, humidity)
            scored_crops.append(
                {
                    "id": crop_id,
                    "name": crop["name"],
                    "icon": crop["icon"],
                    "score": score,
                    "season": crop["season"],
                    "details": crop,
                }
            )

        # Skora göre sırala
        scored_crops.sort(key=lambda x: float(x["score"]), reverse=True)

        return scored_crops[:top_n]

    def _calculate_score(
        self, crop: dict, moisture: float, temp: float, humidity: float
    ) -> float:
        """Uyumluluk skoru hesapla (0-100)."""
        score = 0

        # Toprak nemi kontrolü
        m_min, m_max = crop["soil_moisture_range"]
        if m_min <= moisture <= m_max:
            score += 40
        else:
            dist = min(abs(moisture - m_min), abs(moisture - m_max))
            score += max(0, 40 - dist)

        # Sıcaklık kontrolü
        t_min, t_max = crop["temp_range"]
        if t_min <= temp <= t_max:
            score += 35
        else:
            dist = min(abs(temp - t_min), abs(temp - t_max))
            score += max(0, 35 - dist * 2)

        # Nem kontrolü
        h_min, h_max = crop["humidity_range"]
        if h_min <= humidity <= h_max:
            score += 25
        else:
            dist = min(abs(humidity - h_min), abs(humidity - h_max))
            score += max(0, 25 - dist)

        return round(score, 1)

    def get_crop_details(self, crop_id: str) -> dict:
        """Mahsul detaylarını getir."""
        return CROPS.get(crop_id, {})

    def get_all_crops(self) -> list:
        """Tüm mahsulleri getir."""
        return [
            {"id": k, "name": v["name"], "icon": v["icon"], "season": v["season"]}
            for k, v in CROPS.items()
        ]
