"""
Anomali Tespit Sistemi
======================
Sensör verilerindeki anormal durumları tespit eder.
"""


class AnomalyDetector:
    """Sensör anomali tespiti."""
    
    # Normal değer aralıkları
    RANGES = {
        "soil_moisture": {"min": 0, "max": 100, "unit": "%"},
        "temperature": {"min": -10, "max": 50, "unit": "°C"},
        "humidity": {"min": 0, "max": 100, "unit": "%"},
        "ph": {"min": 0, "max": 14, "unit": "pH"},
        "light": {"min": 0, "max": 100000, "unit": "lux"},
        "wind_speed": {"min": 0, "max": 100, "unit": "m/s"}
    }
    
    def check(self, sensor_data: dict) -> list:
        """
        Sensör verilerini kontrol et.
        
        Args:
            sensor_data: Sensör değerleri
        
        Returns:
            Tespit edilen anomali listesi
        """
        anomalies = []
        
        for sensor, value in sensor_data.items():
            if sensor not in self.RANGES:
                continue
            
            range_info = self.RANGES[sensor]
            
            if value < range_info["min"] or value > range_info["max"]:
                anomalies.append({
                    "sensor": sensor,
                    "value": value,
                    "unit": range_info["unit"],
                    "severity": "critical",
                    "message": f"{sensor} değeri normal dışı: {value}{range_info['unit']}"
                })
            elif value < range_info["min"] * 1.2 or value > range_info["max"] * 0.8:
                anomalies.append({
                    "sensor": sensor,
                    "value": value,
                    "unit": range_info["unit"],
                    "severity": "warning",
                    "message": f"{sensor} değeri sınırda: {value}{range_info['unit']}"
                })
        
        return anomalies
    
    def detect_sensor_failure(self, readings: list) -> dict:
        """
        Sensör arızası tespiti.
        
        Args:
            readings: Son N okuma listesi
        
        Returns:
            Arıza durumu
        """
        if not readings:
            return {"status": "no_data", "message": "Veri yok"}
        
        # Sıfır değer kontrolü
        zero_count = sum(1 for r in readings if r == 0)
        if zero_count > len(readings) * 0.8:
            return {"status": "failure", "message": "Sensör arızalı olabilir (çok fazla sıfır)"}
        
        # Değişimsizlik kontrolü
        if len(set(readings)) == 1:
            return {"status": "stuck", "message": "Sensör takılmış olabilir (değişmez değer)"}
        
        return {"status": "ok", "message": "Sensör normal çalışıyor"}
