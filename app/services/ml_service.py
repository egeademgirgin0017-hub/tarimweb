"""
Machine Learning Service - Tarımsal tahmin ve analiz.

Bu modül:
- Verim tahmini (yield prediction)
- Hastalık riski tespiti
- Sulama optimizasyonu
- Anomali tespiti
- Toprak kalitesi analizi
"""

import logging
from datetime import UTC
from datetime import datetime
from datetime import timedelta
from typing import cast

from app.database import db
from app.services.cache import cache

logger = logging.getLogger(__name__)


class YieldPredictor:
    """Verim tahmini - sensör verilerine dayalı."""

    @staticmethod
    def predict_yield(
        field_id: str,
        crop_type: str,
        sensor_data: dict | None = None,
    ) -> dict:
        """
        Mevcut verilere dayalı verim tahmini.

        Args:
            field_id: Tarla ID
            crop_type: Ürün tipi (buğday, mısır, domates, vb.)
            sensor_data: Son sensör verileri (opsiyonel)

        Returns:
            dict: Tahmin sonucu
        """
        # Sensör verisi verilmemişse son 7 günün ortalamasını al
        if sensor_data is None:
            sensor_data = YieldPredictor._get_weekly_averages(field_id)

        # Basit regresyon modeli (gerçek ML modeli ile değiştirilebilir)
        # Bu bir placeholder - production'da scikit-learn veya tensorflow kullanılmalı
        base_yield = YieldPredictor._get_base_yield(crop_type)

        # Toprak nem etkisi
        soil_moisture = sensor_data.get("soil_moisture", 50)
        moisture_factor = YieldPredictor._moisture_impact(soil_moisture, crop_type)

        # Sıcaklık etkisi
        temperature = sensor_data.get("temperature", 22)
        temp_factor = YieldPredictor._temperature_impact(temperature, crop_type)

        # pH etkisi
        ph = sensor_data.get("ph", 6.5)
        ph_factor = YieldPredictor._ph_impact(ph, crop_type)

        predicted_yield = base_yield * moisture_factor * temp_factor * ph_factor

        # Güven aralığı
        confidence = 0.75  # %75 güven
        margin = predicted_yield * 0.15  # ±15% hata payı

        return {
            "field_id": field_id,
            "crop_type": crop_type,
            "predicted_yield_tons_per_hectare": round(predicted_yield, 2),
            "confidence": confidence,
            "range": {
                "low": round(predicted_yield - margin, 2),
                "high": round(predicted_yield + margin, 2),
            },
            "factors": {
                "soil_moisture": round(moisture_factor, 3),
                "temperature": round(temp_factor, 3),
                "ph": round(ph_factor, 3),
            },
            "sensor_data_used": sensor_data,
            "generated_at": datetime.now(UTC).replace(tzinfo=None).isoformat(),
        }

    @staticmethod
    def _get_weekly_averages(field_id: str) -> dict:
        """Son 7 günlük sensör ortalamalarını getir."""
        cache_key = f"tarim:ml:weekly:{field_id}"
        cached = cache.get(cache_key)
        if cached:
            return cast(dict, cached)

        week_ago = datetime.now(UTC).replace(tzinfo=None) - timedelta(days=7)

        # Tarlaya bağlı cihazları bul
        devices = list(db.devices.find({"field_id": field_id}))
        device_ids = [d["device_id"] for d in devices]

        if not device_ids:
            return {}

        # Okumalar `sensor_readings`ten yapılır: dokümanlar geniş (wide) satırlar,
        # cihaz/sahiplik `metadata` altında, ölçümler ayrı alanlarda.
        # Eski hali `sensor_data` + `sensor_type`/`value`/`valid` arıyordu —
        # bu alanlar hiçbir yazıcıda üretilmediği için ortalamalar hep boş
        # dönüyor ve tahminler varsayılan değerlere düşüyordu (9.20/P0-8).
        pipeline = [
            {
                "$match": {
                    "metadata.device_id": {"$in": device_ids},
                    "timestamp": {"$gte": week_ago},
                }
            },
            {
                "$group": {
                    "_id": None,
                    "temperature": {"$avg": "$temperature"},
                    "humidity": {"$avg": "$humidity"},
                    "soil_moisture": {"$avg": "$soil_moisture"},
                    "light": {"$avg": "$light"},
                    "ph": {"$avg": "$ph"},
                }
            },
        ]
        results = list(db.sensor_readings.aggregate(pipeline))
        averages: dict = {}
        if results:
            for key in ("temperature", "humidity", "soil_moisture", "light", "ph"):
                if results[0].get(key) is not None:
                    averages[key] = round(results[0][key], 2)

        if averages:
            cache.set(cache_key, averages, ttl=3600)
        return averages

    @staticmethod
    def _get_base_yield(crop_type: str) -> float:
        """Ürün tipi için baz verim (ton/hektar)."""
        base_yields = {
            "buğday": 4.5,
            "mısır": 10.0,
            "domates": 60.0,
            "patates": 35.0,
            "soğan": 40.0,
            "biber": 25.0,
            "havuç": 30.0,
            "arpacık": 3.5,
            "yulaf": 3.8,
            "çavdar": 3.2,
        }
        return base_yields.get(crop_type.lower(), 5.0)

    @staticmethod
    def _moisture_impact(moisture: float, crop_type: str) -> float:
        """Toprak neminin verime etkisi (0.5 - 1.2 arası)."""
        # Optimal nem aralıkları
        optimal = {
            "buğday": (40, 60),
            "mısır": (50, 70),
            "domates": (60, 80),
            "patates": (55, 75),
        }
        opt_min, opt_max = optimal.get(crop_type.lower(), (45, 65))

        if opt_min <= moisture <= opt_max:
            return 1.0  # Optimal
        elif moisture < opt_min:
            return max(0.5, 0.7 + (moisture / opt_min) * 0.3)
        else:
            return max(0.6, 1.0 - (moisture - opt_max) / 100)

    @staticmethod
    def _temperature_impact(temp: float, crop_type: str) -> float:
        """Sıcaklığın verime etkisi (0.5 - 1.1 arası)."""
        optimal = {
            "buğday": (15, 25),
            "mısır": (20, 30),
            "domates": (20, 28),
            "patates": (15, 22),
        }
        opt_min, opt_max = optimal.get(crop_type.lower(), (18, 28))

        if opt_min <= temp <= opt_max:
            return 1.0
        elif temp < opt_min:
            return max(0.5, 0.8 + (temp / opt_min) * 0.2)
        else:
            return max(0.5, 1.0 - (temp - opt_max) / 50)

    @staticmethod
    def _ph_impact(ph: float, crop_type: str) -> float:
        """pH'ın verime etkisi (0.6 - 1.0 arası)."""
        optimal = {
            "buğday": (6.0, 7.5),
            "mısır": (5.8, 7.0),
            "domates": (6.0, 6.8),
            "patates": (5.0, 6.5),
        }
        opt_min, opt_max = optimal.get(crop_type.lower(), (6.0, 7.0))

        if opt_min <= ph <= opt_max:
            return 1.0
        elif ph < opt_min:
            return max(0.6, 0.8 + (ph / opt_min) * 0.2)
        else:
            return max(0.6, 1.0 - (ph - opt_max) / 10)


class DiseaseRiskAnalyzer:
    """Hastalık riski analizi."""

    @staticmethod
    def analyze_risk(field_id: str, crop_type: str) -> dict:
        """
        Mevcut koşullara dayalı hastalık riski değerlendirmesi.

        Returns:
            dict: Risk analizi sonucu
        """
        # Son 48 saatlik veriler
        two_days_ago = datetime.now(UTC).replace(tzinfo=None) - timedelta(hours=48)

        devices = list(db.devices.find({"field_id": field_id}))
        device_ids = [d["device_id"] for d in devices]

        if not device_ids:
            return {"error": "Cihaz verisi yok"}

        pipeline = [
            {
                "$match": {
                    "metadata.device_id": {"$in": device_ids},
                    "timestamp": {"$gte": two_days_ago},
                }
            },
            {
                "$group": {
                    "_id": None,
                    "humidity": {"$avg": "$humidity"},
                    "temperature": {"$avg": "$temperature"},
                    # Aşağıdaki kontroller ph ve soil_moisture'ı da okuyor;
                    # pipeline bunları toplamazsa o kontroller hep varsayılan
                    # değerde kalıp riskleri sessizce atlıyordu.
                    "ph": {"$avg": "$ph"},
                    "soil_moisture": {"$avg": "$soil_moisture"},
                }
            },
        ]
        results = list(db.sensor_readings.aggregate(pipeline))
        agg = results[0] if results else {}
        conditions = {
            key: {"avg": agg.get(key)}
            for key in ("humidity", "temperature", "ph", "soil_moisture")
        }

        risks = []

        # Yüksek nem + sıcaklık = Mantar hastalığı riski
        humidity = conditions.get("humidity", {}).get("avg") or 50
        temperature = conditions.get("temperature", {}).get("avg") or 20

        if humidity > 80 and temperature > 20:
            risks.append(
                {
                    "disease": "mantar",
                    "risk_level": "yüksek",
                    "factors": ["yüksek nem", "ılıman sıcaklık"],
                    "recommendation": "Fungisit uygulaması düşünün, havalandırma sağlayın",
                }
            )
        elif humidity > 70 and temperature > 15:
            risks.append(
                {
                    "disease": "mantar",
                    "risk_level": "orta",
                    "factors": ["yüksek nem"],
                    "recommendation": "Nem seviyelerini takip edin",
                }
            )

        # Toprak pH anomalisi
        ph = conditions.get("ph", {}).get("avg") or 6.5
        if ph < 5.0 or ph > 8.5:
            risks.append(
                {
                    "disease": "besin eksikliği",
                    "risk_level": "yüksek",
                    "factors": [f"pH anomalisi: {ph}"],
                    "recommendation": "Toprak analizi yaptırın, k düzeltmesi yapın",
                }
            )

        # Aşırı sulama riski
        soil_moisture = conditions.get("soil_moisture", {}).get("avg") or 50
        if soil_moisture > 90:
            risks.append(
                {
                    "disease": "kök çürüklüğü",
                    "risk_level": "yüksek",
                    "factors": ["aşırı sulama", "yüksek toprak nem"],
                    "recommendation": "Sulama sıklığını azaltın, drenajı kontrol edin",
                }
            )

        # Genel risk skoru
        risk_score = (
            sum({"düşük": 1, "orta": 2, "yüksek": 3}[r["risk_level"]] for r in risks) / max(len(risks) * 3, 1) * 100  # type: ignore[misc,index]
            if risks
            else 0
        )

        return {
            "field_id": field_id,
            "crop_type": crop_type,
            "risk_score": round(risk_score, 1),
            "risk_level": (
                "yüksek"
                if risk_score > 60
                else ("orta" if risk_score > 30 else "düşük")
            ),
            "risks": risks,
            "conditions": {k: v.get("avg") for k, v in conditions.items()},
            "analyzed_at": datetime.now(UTC).replace(tzinfo=None).isoformat(),
        }


class IrrigationOptimizer:
    """Sulama optimizasyonu."""

    @staticmethod
    def get_irrigation_advice(field_id: str, crop_type: str) -> dict:
        """
        Optulama önerisi.

        Returns:
            dict: Sulama tavsiyesi
        """
        # Son 24 saatlik veriler
        day_ago = datetime.now(UTC).replace(tzinfo=None) - timedelta(hours=24)

        devices = list(db.devices.find({"field_id": field_id}))
        device_ids = [d["device_id"] for d in devices]

        if not device_ids:
            return {"error": "Cihaz verisi yok"}

        pipeline = [
            {
                "$match": {
                    "metadata.device_id": {"$in": device_ids},
                    "timestamp": {"$gte": day_ago},
                }
            },
            {
                "$group": {
                    "_id": None,
                    "soil_moisture": {"$avg": "$soil_moisture"},
                    "temperature": {"$avg": "$temperature"},
                }
            },
        ]
        results = list(db.sensor_readings.aggregate(pipeline))
        agg = results[0] if results else {}
        conditions = {
            "soil_moisture": {"avg": agg.get("soil_moisture")},
            "temperature": {"avg": agg.get("temperature")},
        }

        soil_moisture = conditions.get("soil_moisture", {}).get("avg") or 50
        temperature = conditions.get("temperature", {}).get("avg") or 22

        # Sulama eşik değerleri
        thresholds = {
            "buğday": {"min": 35, "max": 55},
            "mısır": {"min": 45, "max": 65},
            "domates": {"min": 55, "max": 75},
            "patates": {"min": 50, "max": 70},
        }
        threshold = thresholds.get(crop_type.lower(), {"min": 40, "max": 60})

        if soil_moisture < threshold["min"]:
            action = "sulama_gerekli"
            duration = round((threshold["min"] - soil_moisture) * 2)  # Dakika cinsinden
            priority = "yüksek" if soil_moisture < threshold["min"] - 10 else "orta"
        elif soil_moisture > threshold["max"]:
            action = "sulama_durdur"
            duration = 0
            priority = "yüksek"
        else:
            action = "sulama_optimal"
            duration = 0
            priority = "düşük"

        return {
            "field_id": field_id,
            "crop_type": crop_type,
            "action": action,
            "suggested_duration_minutes": duration,
            "priority": priority,
            "current_soil_moisture": soil_moisture,
            "threshold": threshold,
            "temperature": temperature,
            "generated_at": datetime.now(UTC).replace(tzinfo=None).isoformat(),
        }
