"""
Mahsul Öneri Sistemi
====================
Toprak ve hava koşullarına göre en uygun mahsulleri önerir.
"""


class CropRecommender:
    """Mahsul öneri sistemi."""
    
    # Mahsul veritabanı
    CROPS = {
        "buğday": {
            "name": "Buğday",
            "temp_range": (10, 25),
            "soil_moisture_range": (40, 70),
            "humidity_range": (40, 60),
            "season": "kış",
            "icon": "🌾"
        },
        "mısır": {
            "name": "Mısır",
            "temp_range": (18, 33),
            "soil_moisture_range": (50, 80),
            "humidity_range": (50, 70),
            "season": "yaz",
            "icon": "🌽"
        },
        "domates": {
            "name": "Domates",
            "temp_range": (18, 30),
            "soil_moisture_range": (60, 80),
            "humidity_range": (40, 60),
            "season": "yaz",
            "icon": "🍅"
        },
        "salatalık": {
            "name": "Salatalık",
            "temp_range": (18, 28),
            "soil_moisture_range": (70, 90),
            "humidity_range": (60, 80),
            "season": "yaz",
            "icon": "🥒"
        },
        "patates": {
            "name": "Patates",
            "temp_range": (15, 22),
            "soil_moisture_range": (60, 80),
            "humidity_range": (60, 80),
            "season": "ilkbahar",
            "icon": "🥔"
        },
        "pamuk": {
            "name": "Pamuk",
            "temp_range": (21, 37),
            "soil_moisture_range": (50, 70),
            "humidity_range": (40, 60),
            "season": "yaz",
            "icon": "☁️"
        },
        "çay": {
            "name": "Çay",
            "temp_range": (15, 30),
            "soil_moisture_range": (70, 90),
            "humidity_range": (70, 90),
            "season": "yaz",
            "icon": "🍵"
        }
    }
    
    def recommend(self, conditions: dict, top_n: int = 3) -> list:
        """
        Koşullara göre mahsul öner.
        
        Args:
            conditions: Toprak ve hava koşulları
                - temperature: Sıcaklık (°C)
                - soil_moisture: Toprak nemı (%)
                - humidity: Hava nemi (%)
            top_n: Döndürülecek öneri sayısı
        
        Returns:
            Önerilen mahsulleri listesi
        """
        temp = conditions.get("temperature", 20)
        soil = conditions.get("soil_moisture", 50)
        humidity = conditions.get("humidity", 50)
        
        scores = []
        
        for crop_id, crop in self.CROPS.items():
            score = 0
            
            # Sıcaklık uyumu
            temp_min, temp_max = crop["temp_range"]
            if temp_min <= temp <= temp_max:
                score += 40
            elif abs(temp - temp_min) <= 5 or abs(temp - temp_max) <= 5:
                score += 20
            
            # Toprak nemı uyumu
            soil_min, soil_max = crop["soil_moisture_range"]
            if soil_min <= soil <= soil_max:
                score += 35
            elif abs(soil - soil_min) <= 10 or abs(soil - soil_max) <= 10:
                score += 15
            
            # Hava nemı uyumu
            hum_min, hum_max = crop["humidity_range"]
            if hum_min <= humidity <= hum_max:
                score += 25
            elif abs(humidity - hum_min) <= 10 or abs(humidity - hum_max) <= 10:
                score += 10
            
            scores.append({
                "id": crop_id,
                "name": crop["name"],
                "icon": crop["icon"],
                "score": score,
                "season": crop["season"],
                "match_percent": min(score, 100)
            })
        
        # Sırala ve en iyi N tanesini döndür
        scores.sort(key=lambda x: x["score"], reverse=True)
        return scores[:top_n]
    
    def get_crop_details(self, crop_id: str) -> dict:
        """Mahsul detaylarını getir."""
        return self.CROPS.get(crop_id, {})
