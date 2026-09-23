"""
TOPRAK - ML Prediction Service
=================================
Verim tahmini, hastalık tespiti ve otomatik sulama önerileri için
basit makine öğrenmesi modelleri.
"""

import math
from datetime import UTC
from datetime import datetime
from datetime import timedelta
from typing import Optional

from bson import ObjectId
from bson.errors import InvalidId

from app.database import db
from app.services.cache import cache

# Opsiyonel import - scikit-learn yoksa basit hesaplamalar kullanılır
try:
    from sklearn.linear_model import LinearRegression

    HAS_SKLEARN = True
except ImportError:
    HAS_SKLEARN = False


def _find_field(field_id):
    """Alanı ``_id`` ile bul: ObjectId ve string id'yi birlikte destekler.

    Bu modül alan kimliğini string olarak alır (URL parametresi), ancak
    ``fields`` koleksiyonundaki ``_id`` gerçek MongoDB'de ObjectId'dir.
    Eskiden yalnızca string karşılaştırıldığı için arama hep başarısız
    oluyor ve ``optimize_schedule`` her zaman "Alan bulunamadı" dönüyordu.
    """
    candidates = []
    try:
        candidates.append(ObjectId(str(field_id)))
    except (InvalidId, TypeError, ValueError):
        pass
    candidates.append(field_id)

    for candidate in candidates:
        field = db.fields.find_one({"_id": candidate})
        if field:
            return field
    return None


class CropYieldPredictor:
    """Verim tahmin modeli - geçmiş veriler ile gelecek tahmini."""

    @staticmethod
    @cache.memoize(timeout=3600)  # type: ignore[attr-defined]
    def predict_yield(field_id: str, crop_type: str) -> dict:
        """Belirli bir alan ve ürün için verim tahmini yap.

        Args:
            field_id: Alan ID'si
            crop_type: Ürün tipi (mısır, buğday, pirinç vb.)

        Returns:
            dict: Tahmini verim, güven aralığı ve öneriler
        """
        # Geçmiş verileri al
        historical = list(
            db.harvests.find({"field_id": field_id, "crop_type": crop_type})
            .sort("year", -1)
            .limit(5)
        )

        if not historical:
            return {
                "predicted_yield": None,
                "confidence": 0,
                "recommendations": [
                    "Yeterli geçmiş veri yok. En az 2 yıl hasat verisi gerekli."
                ],
            }

        # Mevcut sensör verileri
        latest_sensor = db.sensors.find_one(
            {"field_id": field_id}, sort=[("timestamp", -1)]
        )

        # Hava durumu tahmini
        weather_forecast = CropYieldPredictor._get_weather_forecast(field_id)

        # Tahmin hesapla
        if HAS_SKLEARN and len(historical) >= 3:
            prediction = CropYieldPredictor._ml_predict(
                historical, latest_sensor, weather_forecast
            )
        else:
            prediction = CropYieldPredictor._heuristic_predict(
                historical, latest_sensor, weather_forecast
            )

        # Öneriler
        recommendations = CropYieldPredictor._generate_recommendations(
            prediction, latest_sensor, weather_forecast
        )

        return {
            "field_id": field_id,
            "crop_type": crop_type,
            "predicted_yield": round(prediction["yield"], 2),
            "unit": prediction["unit"],
            "confidence": round(prediction["confidence"], 2),
            "historical_avg": round(prediction["historical_avg"], 2),
            "recommendations": recommendations,
            "generated_at": datetime.now(UTC).isoformat(),
        }

    @staticmethod
    def _get_weather_forecast(field_id: str) -> dict:
        """Hava durumu tahmini al."""
        field = _find_field(field_id)
        if not field:
            return {}

        # Son 7 günlük hava durumu ortalaması
        seven_days_ago = datetime.now(UTC) - timedelta(days=7)
        weather_data = list(
            db.weather_data.find(
                {"field_id": field_id, "date": {"$gte": seven_days_ago}}
            )
        )

        if not weather_data:
            return {}

        temps = [w.get("temp_avg", 0) for w in weather_data]
        rainfalls = [w.get("rainfall", 0) for w in weather_data]

        return {
            "avg_temp": sum(temps) / len(temps) if temps else 20,
            "total_rainfall": sum(rainfalls),
            "forecast_days": len(weather_data),
        }

    @staticmethod
    def _ml_predict(historical: list, sensor: Optional[dict], weather: dict) -> dict:
        """ML ile tahmin (scikit-learn varsa)."""
        # Özellikler: sıcaklık, nem, yağış, geçmiş verim
        X = []
        y = []

        for i, h in enumerate(historical):
            features = [
                h.get("temperature_avg", 20),
                h.get("rainfall", 0),
                i,  # Zaman indeksi (trend için)
            ]
            X.append(features)
            y.append(h.get("yield_per_hectare", 0))

        # Basit lineer regresyon
        model = LinearRegression()
        model.fit(X, y)

        # Gelecek için tahmin
        next_features = [
            [
                weather.get("avg_temp", 20),
                weather.get("total_rainfall", 0),
                len(historical),
            ]
        ]

        predicted = model.predict(next_features)[0]

        # Güven aralığı (basit hesaplama)
        if len(y) > 1:
            mean_y = sum(y) / len(y)
            variance = sum((yi - mean_y) ** 2 for yi in y) / len(y)
            std_dev = math.sqrt(variance)
            confidence = max(0.5, 1 - (std_dev / mean_y if mean_y > 0 else 0.5))
        else:
            confidence = 0.5

        return {
            "yield": max(0, predicted),
            "unit": "kg/da",
            "confidence": min(1.0, confidence),
            "historical_avg": sum(y) / len(y) if y else 0,
        }

    @staticmethod
    def _heuristic_predict(
        historical: list, sensor: Optional[dict], weather: dict
    ) -> dict:
        """Sezgisel tahmin (scikit-learn yoksa)."""
        # Geçmiş verilerin ortalaması
        yields = [
            h.get("yield_per_hectare", 0)
            for h in historical
            if h.get("yield_per_hectare")
        ]
        avg_yield = sum(yields) / len(yields) if yields else 0

        # Hava durumu düzeltme faktörü
        temp_factor = 1.0
        rainfall_factor = 1.0

        if weather:
            optimal_temp = 22  # Çoğu tarım ürünü için optimum sıcaklık
            actual_temp = weather.get("avg_temp", 20)
            temp_diff = abs(actual_temp - optimal_temp)
            temp_factor = max(0.7, 1 - (temp_diff / 50))

            # Yağış faktörü (yeterli yağış = 1.0)
            optimal_rainfall = 50  # haftalık mm
            actual_rainfall = weather.get("total_rainfall", 0)
            if actual_rainfall < optimal_rainfall * 0.5:
                rainfall_factor = 0.8  # Düşük yağış
            elif actual_rainfall > optimal_rainfall * 2:
                rainfall_factor = 0.9  # Aşırı yağış
            else:
                rainfall_factor = 1.0

        predicted = avg_yield * temp_factor * rainfall_factor

        return {
            "yield": predicted,
            "unit": "kg/da",
            "confidence": 0.6 if len(historical) >= 3 else 0.4,
            "historical_avg": avg_yield,
        }

    @staticmethod
    def _generate_recommendations(
        prediction: dict, sensor: Optional[dict], weather: dict
    ) -> list:
        """Tahmin sonucuna göre öneriler oluştur."""
        recommendations = []

        if prediction["yield"] < prediction["historical_avg"] * 0.8:
            recommendations.append(
                "⚠️ Tahmini verim geçmiş ortalamadan düşük. Sulama ve gübreleme planını gözden geçirin."
            )

        if sensor:
            soil_moisture = sensor.get("soil_moisture", 50)
            if soil_moisture < 30:
                recommendations.append("💧 Toprak nem düşük. Sulama önerilir.")
            elif soil_moisture > 80:
                recommendations.append(
                    "💧 Toprak nem yüksek. Sulamayı azaltın, kök çürümesi riski var."
                )

        if weather and weather.get("total_rainfall", 0) < 10:
            recommendations.append("🌧️ Yağış düşük. Sulama ihtiyacı artabilir.")

        if prediction["confidence"] < 0.5:
            recommendations.append(
                "📊 Güven düzeyi düşük. Daha fazla veri toplandıkça tahmin iyileşecek."
            )

        if not recommendations:
            recommendations.append(
                "✅ Koşullar normal. Mevcut planınızı sürdürebilirsiniz."
            )

        return recommendations


class DiseaseDetector:
    """Bitki hastalığı tespiti - sıcaklık/nem kombinasyonlarına göre."""

    # Hastalık risk haritası (sıcaklık, nem) -> hastalık ismi
    DISEASE_RISKS = {
        (25, 85): "Yaprak yanığı (Early Blight)",
        (30, 90): "Küçük yaprak spotsu (Septoria)",
        (20, 80): "Çükürt mantarı (Powdery Mildew)",
        (28, 75): "Fusarium solgunluğu",
        (35, 60): "Kuruluğa dayanıklı stres",
    }

    @staticmethod
    @cache.memoize(timeout=1800)  # type: ignore[attr-defined]
    def check_disease_risk(field_id: str) -> dict:
        """Belirli bir alan için hastalık riskini kontrol et.

        Args:
            field_id: Alan ID'si

        Returns:
            dict: Hastalık riskleri ve önlemler
        """
        # Son sensör verileri
        latest = db.sensors.find_one({"field_id": field_id}, sort=[("timestamp", -1)])

        if not latest:
            return {
                "risk_level": "unknown",
                "diseases": [],
                "message": "Sensör verisi bulunamadı.",
            }

        temperature = latest.get("temperature", 25)
        humidity = latest.get("humidity", 60)
        soil_moisture = latest.get("soil_moisture", 50)

        diseases = []

        # Risk kontrolü
        for (
            temp_thresh,
            hum_thresh,
        ), disease_name in DiseaseDetector.DISEASE_RISKS.items():
            if temperature >= temp_thresh and humidity >= hum_thresh:
                risk_score = min(
                    1.0,
                    ((temperature / temp_thresh) * 0.5 + (humidity / hum_thresh) * 0.5),
                )
                diseases.append(
                    {
                        "name": disease_name,
                        "risk_score": round(risk_score, 2),
                        "conditions": {
                            "temperature": temperature,
                            "humidity": humidity,
                        },
                    }
                )

        # Risk seviyesi belirle
        if any(d["risk_score"] > 0.8 for d in diseases):
            risk_level = "critical"
        elif any(d["risk_score"] > 0.6 for d in diseases):
            risk_level = "high"
        elif diseases:
            risk_level = "medium"
        else:
            risk_level = "low"

        # Önlemler
        precautions = DiseaseDetector._get_precautions(diseases, soil_moisture)

        return {
            "field_id": field_id,
            "risk_level": risk_level,
            "diseases": diseases,
            "conditions": {
                "temperature": temperature,
                "humidity": humidity,
                "soil_moisture": soil_moisture,
            },
            "precautions": precautions,
            "checked_at": datetime.now(UTC).isoformat(),
        }

    @staticmethod
    def _get_precautions(diseases: list, soil_moisture: float) -> list:
        """Hastalıklara göre önlemleri oluştur."""
        precautions = []

        if not diseases:
            precautions.append("✅ Hastalık riski düşük. Mevcut bakımınızı sürdürün.")
            return precautions

        disease_names = [d["name"].lower() for d in diseases]

        if any("mantar" in name or "blight" in name for name in disease_names):
            precautions.append(
                "🍄 Mantar hastalığı riski! Havalandırma sağlayın, yaprakları ılatmayın."
            )
            precautions.append(
                "💊 Gerekirse bakirli fungisit uygulayın (demir sülfat veya bakır oksiklorür)."
            )

        if any("fusarium" in name for name in disease_names):
            precautions.append(
                "🦠 Fusarium riski! Sulama suyu köklere direkt temas etmesin."
            )

        if soil_moisture > 70:
            precautions.append(
                "💧 Toprak nem yüksek. Hastalık riskini azaltmak için sulamayı azaltın."
            )

        precautions.append(
            "🌱 Düzenli bitki kontrolü yapın. Erken müdahale en etkili çözümdür."
        )

        return precautions


class IrrigationOptimizer:
    """Otomatik sulama optimizasyonu."""

    @staticmethod
    @cache.memoize(timeout=1800)  # type: ignore[attr-defined]
    def optimize_schedule(field_id: str) -> dict:
        """Belirli bir alan için en iyi sulama zamanını hesapla.

        Args:
            field_id: Alan ID'si

        Returns:
            dict: Sulama önerileri
        """
        # Alan bilgisi
        field = _find_field(field_id)
        if not field:
            return {"error": "Alan bulunamadı"}

        # Son sensör verileri
        latest = db.sensors.find_one({"field_id": field_id}, sort=[("timestamp", -1)])

        # Hava durumu tahmini
        weather = CropYieldPredictor._get_weather_forecast(field_id)

        if not latest:
            return {
                "field_id": field_id,
                "recommendation": "no_data",
                "message": "Sensör verisi yok. Manuel sulama önerilir.",
            }

        soil_moisture = latest.get("soil_moisture", 50)
        temperature = latest.get("temperature", 25)

        # Sulama kararı
        should_irrigate = False
        reason = ""
        duration_minutes = 0

        if soil_moisture < 25:
            should_irrigate = True
            reason = "Toprak nem kritik seviyede"
            duration_minutes = 30
        elif soil_moisture < 40 and temperature > 30:
            should_irrigate = True
            reason = "Toprak nem düşük ve sıcaklık yüksek"
            duration_minutes = 20
        elif soil_moisture < 50 and weather.get("total_rainfall", 0) < 5:
            should_irrigate = True
            reason = "Toprak nem düşük ve yağış beklenmiyor"
            duration_minutes = 15
        else:
            reason = "Sulama gerekli değil"
            duration_minutes = 0

        # Optimum sulama zamanı
        now = datetime.now(UTC)
        hour = now.hour

        if 5 <= hour <= 8 or 18 <= hour <= 21:
            optimal_time = "Şu an (sabak veya akşam)"
        elif 12 <= hour <= 15:
            optimal_time = "Akşam saatlerine ertelenmeli (sıcaklık çok yüksek)"
        else:
            optimal_time = "Sabah erken saatler"

        return {
            "field_id": field_id,
            "should_irrigate": should_irrigate,
            "urgency": (
                "critical"
                if soil_moisture < 25
                else ("medium" if soil_moisture < 40 else "low")
            ),
            "recommended_duration_minutes": duration_minutes,
            "reason": reason,
            "optimal_time": optimal_time,
            "current_conditions": {
                "soil_moisture": soil_moisture,
                "temperature": temperature,
                "weather_forecast_rain": weather.get("total_rainfall", 0),
            },
            "generated_at": datetime.now(UTC).isoformat(),
        }
