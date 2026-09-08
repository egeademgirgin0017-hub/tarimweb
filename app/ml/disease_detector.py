"""
TOPRAK Platform - Plant Disease Detection
Detects plant diseases based on sensor data patterns and image analysis.
"""
import logging
from typing import Optional
from datetime import datetime, UTC

logger = logging.getLogger(__name__)


class DiseaseDetector:
    """Rule-based disease detection from sensor patterns."""
    
    # Disease patterns based on environmental conditions
    DISEASE_PATTERNS = {
        "mildew": {
            "name": "Küfürt (Mildew)",
            "conditions": {
                "humidity_min": 70,
                "temp_min": 15,
                "temp_max": 25,
                "leaf_wetness_hours": 6
            },
            "risk_factors": ["Yüksek nem", "Düşük sıcaklık", "Yaprak nemliliği"],
            "prevention": ["Havalandırma artır", "Sulama azalt", "Fungisit uygulama"],
            "severity": "medium"
        },
        "powdery_mildew": {
            "name": "Un küfü (Powdery Mildew)",
            "conditions": {
                "humidity_min": 50,
                "temp_min": 20,
                "temp_max": 30,
                "humidity_max": 70
            },
            "risk_factors": ["Orta nem", "Yüksek sıcaklık", "Kuru yapraklar"],
            "prevention": ["Kükürt ilaçlama", "Düzenli sulama", "Havalandırma"],
            "severity": "medium"
        },
        "root_rot": {
            "name": "Kök çürüklüğü (Root Rot)",
            "conditions": {
                "soil_moisture_min": 80,
                "temp_min": 20,
                "temp_max": 35
            },
            "risk_factors": ["Aşırı sulama", "Yüksek toprak nemi", "Yavaş drenaj"],
            "prevention": ["Sulama azalt", "Drenaj iyileştir", "Fungisit uygulama"],
            "severity": "high"
        },
        "blight": {
            "name": "Yanıklık (Blight)",
            "conditions": {
                "temp_min": 24,
                "temp_max": 35,
                "humidity_min": 85,
                "rainfall_mm": 20
            },
            "risk_factors": ["Sıcak ve nemli hava", "Yağış", "Rüzgar"],
            "prevention": ["Fungisit uygulama", "Hastalıklı bitkirleri temizle", "Rotasyon"],
            "severity": "high"
        },
        "chlorosis": {
            "name": "Kloroz (Sarılık)",
            "conditions": {
                "ph_min": 8.0,
                "iron_level_max": 2.0,
                "nitrogen_level_max": 20
            },
            "risk_factors": ["Yüksek pH", "Demir eksikliği", "Azot dengesizliği"],
            "prevention": ["Demir gübreleme", "pH düşürek", "Kompost uygulama"],
            "severity": "low"
        }
    }
    
    @classmethod
    def analyze_conditions(cls, sensor_data: dict) -> dict:
        """
        Analyze sensor data for disease risk.
        
        Args:
            sensor_data: Dict with temperature, humidity, soil_moisture, ph, etc.
            
        Returns:
            Dict with detected risks and recommendations
        """
        detected_risks = []
        
        for disease_id, pattern in cls.DISEASE_PATTERNS.items():
            risk_score = cls._calculate_risk_score(sensor_data, pattern["conditions"])
            
            if risk_score > 0.5:
                detected_risks.append({
                    "disease_id": disease_id,
                    "name": pattern["name"],
                    "risk_score": round(risk_score, 2),
                    "severity": pattern["severity"],
                    "risk_factors": pattern["risk_factors"],
                    "prevention": pattern["prevention"]
                })
        
        # Sort by risk score
        detected_risks.sort(key=lambda x: x["risk_score"], reverse=True)
        
        return {
            "timestamp": datetime.now(UTC).isoformat(),
            "sensor_data_summary": {
                "temperature": sensor_data.get("temperature"),
                "humidity": sensor_data.get("humidity"),
                "soil_moisture": sensor_data.get("soil_moisture"),
                "ph": sensor_data.get("ph"),
            },
            "detected_risks": detected_risks,
            "overall_risk_level": cls._get_overall_risk(detected_risks),
            "recommendations": cls._get_top_recommendations(detected_risks)
        }
    
    @classmethod
    def _calculate_risk_score(cls, sensor_data: dict, conditions: dict) -> float:
        """Calculate risk score (0.0 to 1.0) for a disease pattern."""
        score = 0.0
        conditions_met = 0
        total_conditions = 0
        
        # Temperature check
        temp = sensor_data.get("temperature")
        if temp is not None:
            total_conditions += 1
            temp_min = conditions.get("temp_min", -999)
            temp_max = conditions.get("temp_max", 999)
            if temp_min <= temp <= temp_max:
                conditions_met += 1
        
        # Humidity check
        humidity = sensor_data.get("humidity")
        if humidity is not None:
            total_conditions += 1
            hum_min = conditions.get("humidity_min", 0)
            hum_max = conditions.get("humidity_max", 100)
            if hum_min <= humidity <= hum_max:
                conditions_met += 1
        
        # Soil moisture check
        soil_moisture = sensor_data.get("soil_moisture")
        if soil_moisture is not None:
            total_conditions += 1
            sm_min = conditions.get("soil_moisture_min", 0)
            if soil_moisture >= sm_min:
                conditions_met += 1
        
        # pH check
        ph = sensor_data.get("ph")
        if ph is not None:
            total_conditions += 1
            ph_min = conditions.get("ph_min", 0)
            ph_max = conditions.get("ph_max", 14)
            if ph_min <= ph <= ph_max:
                conditions_met += 1
        
        if total_conditions > 0:
            score = conditions_met / total_conditions
        
        return score
    
    @classmethod
    def _get_overall_risk(cls, detected_risks: list) -> str:
        """Determine overall risk level."""
        if not detected_risks:
            return "low"
        
        max_risk = max(r["risk_score"] for r in detected_risks)
        
        if max_risk >= 0.8:
            return "critical"
        elif max_risk >= 0.6:
            return "high"
        elif max_risk >= 0.4:
            return "medium"
        return "low"
    
    @classmethod
    def _get_top_recommendations(cls, detected_risks: list) -> list:
        """Get top recommendations from detected risks."""
        recommendations = []
        for risk in detected_risks[:3]:
            recommendations.extend(risk["prevention"])
        return list(set(recommendations))[:5]
    
    @classmethod
    def get_disease_info(cls, disease_id: str) -> Optional[dict]:
        """Get detailed information about a specific disease."""
        pattern = cls.DISEASE_PATTERNS.get(disease_id)
        if pattern:
            return {
                "id": disease_id,
                "name": pattern["name"],
                "severity": pattern["severity"],
                "risk_factors": pattern["risk_factors"],
                "prevention": pattern["prevention"]
            }
        return None
    
    @classmethod
    def get_all_diseases(cls) -> list:
        """Get list of all tracked diseases."""
        return [
            {
                "id": disease_id,
                "name": pattern["name"],
                "severity": pattern["severity"]
            }
            for disease_id, pattern in cls.DISEASE_PATTERNS.items()
        ]
