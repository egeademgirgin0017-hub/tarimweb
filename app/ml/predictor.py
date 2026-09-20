"""ML-based crop yield prediction and disease detection."""

import logging

logger = logging.getLogger(__name__)


class CropPredictor:
    """Simple rule-based crop prediction (placeholder for ML model)."""

    # Optimal growing conditions for common crops
    CROP_CONDITIONS = {
        "misir": {
            "temp_min": 15,
            "temp_max": 35,
            "humidity_min": 50,
            "humidity_max": 80,
            "soil_moisture_min": 40,
        },
        "bugday": {
            "temp_min": 10,
            "temp_max": 30,
            "humidity_min": 40,
            "humidity_max": 70,
            "soil_moisture_min": 35,
        },
        "pamuk": {
            "temp_min": 20,
            "temp_max": 40,
            "humidity_min": 40,
            "humidity_max": 65,
            "soil_moisture_min": 30,
        },
        "domates": {
            "temp_min": 18,
            "temp_max": 32,
            "humidity_min": 50,
            "humidity_max": 75,
            "soil_moisture_min": 45,
        },
        "biber": {
            "temp_min": 18,
            "temp_max": 35,
            "humidity_min": 50,
            "humidity_max": 70,
            "soil_moisture_min": 40,
        },
        "patates": {
            "temp_min": 10,
            "temp_max": 25,
            "humidity_min": 60,
            "humidity_max": 80,
            "soil_moisture_min": 50,
        },
        "cilek": {
            "temp_min": 10,
            "temp_max": 28,
            "humidity_min": 60,
            "humidity_max": 80,
            "soil_moisture_min": 50,
        },
        "havuc": {
            "temp_min": 8,
            "temp_max": 25,
            "humidity_min": 50,
            "humidity_max": 75,
            "soil_moisture_min": 45,
        },
        "sogan": {
            "temp_min": 8,
            "temp_max": 25,
            "humidity_min": 50,
            "humidity_max": 70,
            "soil_moisture_min": 40,
        },
        "saraplik_uzum": {
            "temp_min": 15,
            "temp_max": 35,
            "humidity_min": 40,
            "humidity_max": 60,
            "soil_moisture_min": 30,
        },
    }

    # Turkce karakterleri ASCII karsiliklarina esler; DB'de "Mısır"/"Buğday"
    # gibi kayitli urun adlari CROP_CONDITIONS anahtarlariyla eslesebilsin.
    TR_MAP = str.maketrans(
        {
            "ı": "i",
            "İ": "i",
            "ş": "s",
            "Ş": "s",
            "ğ": "g",
            "Ğ": "g",
            "ü": "u",
            "Ü": "u",
            "ö": "o",
            "Ö": "o",
            "ç": "c",
            "Ç": "c",
            "â": "a",
            "î": "i",
            "û": "u",
        }
    )

    @classmethod
    def normalise_crop(cls, crop_type: str) -> str:
        """Urun adini CROP_CONDITIONS anahtar formatina cevir.

        ``"Mısır"`` -> ``"misir"``, ``"Sarımsak Uzumu"`` -> ``"sarimsak_uzumu"``.
        """
        if not isinstance(crop_type, str):
            return ""
        cleaned = crop_type.strip().translate(cls.TR_MAP).lower()
        return cleaned.replace(" ", "_").replace("-", "_")

    @classmethod
    def predict_yield(cls, crop_type: str, sensor_data: dict) -> dict:
        """Predict crop yield based on current conditions."""
        crop = cls.normalise_crop(crop_type)
        conditions = cls.CROP_CONDITIONS.get(crop)

        if not conditions:
            return {"error": f"Bilinmeyen urun: {crop_type}"}

        temp = sensor_data.get("temperature", 0)
        humidity = sensor_data.get("humidity", 0)
        soil_moisture = sensor_data.get("soil_moisture", 0)

        # Calculate health score (0-100)
        score = 100
        issues = []

        # Temperature check
        if temp < conditions["temp_min"]:
            score -= 20
            issues.append(
                f"Sicaklik cok dusuk ({temp}C, min: {conditions['temp_min']}C)"
            )
        elif temp > conditions["temp_max"]:
            score -= 20
            issues.append(
                f"Sicaklik cok yuksek ({temp}C, max: {conditions['temp_max']}C)"
            )

        # Humidity check
        if humidity < conditions["humidity_min"]:
            score -= 15
            issues.append(
                f"Nem cok dusuk ({humidity}%, min: {conditions['humidity_min']}%)"
            )
        elif humidity > conditions["humidity_max"]:
            score -= 15
            issues.append(
                f"Nem cok yuksek ({humidity}%, max: {conditions['humidity_max']}%)"
            )

        # Soil moisture check
        if soil_moisture < conditions["soil_moisture_min"]:
            score -= 25
            issues.append(
                f"Toprak nemi cok dusuk ({soil_moisture}%, min: {conditions['soil_moisture_min']}%)"
            )

        # Determine status
        if score >= 80:
            status = "iyi"
            recommendation = "Kosullar optimal, mevcut bakim programina devam edin."
        elif score >= 60:
            status = "orta"
            recommendation = "Kosullar kabul edilir, kucuk iyilestirmeler onerilir."
        elif score >= 40:
            status = "zayif"
            recommendation = "Dikkatli olun, aksiyon onerilir."
        else:
            status = "kritik"
            recommendation = "Acil aksiyon gerekli!"

        return {
            "crop": crop_type,
            "health_score": max(0, score),
            "status": status,
            "issues": issues,
            "recommendation": recommendation,
            "current_conditions": {
                "temperature": temp,
                "humidity": humidity,
                "soil_moisture": soil_moisture,
            },
            "optimal_conditions": conditions,
        }

    @classmethod
    def detect_disease_risk(cls, sensor_data: dict, crop_type: str) -> dict:
        """Detect disease risk based on environmental conditions."""
        temp = sensor_data.get("temperature", 0)
        humidity = sensor_data.get("humidity", 0)
        leaf_wetness = sensor_data.get("leaf_wetness", 0)

        risk_score = 0
        risks = []

        # High humidity + warm temp = fungal disease risk
        if humidity > 85 and temp > 20:
            risk_score += 40
            risks.append("Yuksek nem ve sicaklik: Mantar hastaligi riski")

        # Leaf wetness duration
        if leaf_wetness > 6:  # hours
            risk_score += 30
            risks.append("Yaprak islakligi cok uzun: Bakteri/fungi riski")

        # Temperature stress
        if temp < 5 or temp > 40:
            risk_score += 20
            risks.append("Sicaklik stresi: Bitki savunmasi zayiflar")

        # Determine risk level
        if risk_score >= 60:
            level = "yuksek"
            action = "Acil onlem alin! Ilaclama dusunun."
        elif risk_score >= 30:
            level = "orta"
            action = "Dikkatli takip edin, onleyici onlem alin."
        else:
            level = "dusuk"
            action = "Risk dusuk, normal bakim devam etsin."

        return {
            "crop": crop_type,
            "risk_score": min(100, risk_score),
            "risk_level": level,
            "risks": risks,
            "recommended_action": action,
        }

    @classmethod
    def irrigation_recommendation(
        cls, sensor_data: dict, crop_type: str, forecast_rain: bool = False
    ) -> dict:
        """Recommend irrigation based on soil and weather data."""
        soil_moisture = sensor_data.get("soil_moisture", 0)
        temp = sensor_data.get("temperature", 0)

        crop = cls.normalise_crop(crop_type)
        conditions = cls.CROP_CONDITIONS.get(crop, {})
        min_moisture = conditions.get("soil_moisture_min", 40)

        recommendation = {
            "crop": crop_type,
            "current_soil_moisture": soil_moisture,
            "target_soil_moisture": min_moisture + 10,
            "should_irrigate": False,
            "duration_minutes": 0,
            "reason": "",
        }

        if soil_moisture < min_moisture * 0.5:
            recommendation["should_irrigate"] = True
            recommendation["duration_minutes"] = 30
            recommendation["reason"] = "Toprak nemi kritik seviyede!"
        elif soil_moisture < min_moisture:
            recommendation["should_irrigate"] = True
            recommendation["duration_minutes"] = 15
            recommendation["reason"] = "Toprak nemi dusuk, sulama onerilir."
        elif forecast_rain:
            recommendation["should_irrigate"] = False
            recommendation["reason"] = "Yagis bekleniyor, sulama ertelenebilir."
        elif temp > 35 and soil_moisture < min_moisture * 1.2:
            recommendation["should_irrigate"] = True
            recommendation["duration_minutes"] = 10
            recommendation["reason"] = "Yuksek sicaklik, ek sulama gerekli."
        else:
            recommendation["reason"] = "Toprak nemi yeterli, sulama gerekli degil."

        return recommendation
