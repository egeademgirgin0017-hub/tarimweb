"""
Test Utilities
==============
Test yardımcıları ve fixture'lar.
"""

import json
from datetime import datetime, timedelta


class TestDataFactory:
    """Test veri fabrikası."""
    
    @staticmethod
    def create_user(**overrides):
        """Test kullanıcısı oluştur."""
        return {
            "username": "testuser",
            "email": "test@example.com",
            "password_hash": "hashed_password",
            "role": "user",
            "two_factor_enabled": False,
            "is_active": True,
            "created_at": datetime.utcnow().isoformat(),
            **overrides
        }
    
    @staticmethod
    def create_farm(**overrides):
        """Test çiftliği oluştur."""
        return {
            "name": "Test Çiftliği",
            "owner_id": "test_owner_id",
            "location": {"lat": 41.0082, "lon": 28.9784},
            "area_hectares": 10.5,
            "soil_type": "killi",
            "crops": [],
            "devices": [],
            "created_at": datetime.utcnow().isoformat(),
            **overrides
        }
    
    @staticmethod
    def create_device(**overrides):
        """Test cihazı oluştur."""
        return {
            "device_id": "test_device_001",
            "name": "Test Sensör",
            "farm_id": "test_farm_id",
            "type": "sensor",
            "status": "online",
            "last_seen": datetime.utcnow().isoformat(),
            "sensors": ["soil_moisture", "temperature", "humidity"],
            "firmware_version": "1.0.0",
            "created_at": datetime.utcnow().isoformat(),
            **overrides
        }
    
    @staticmethod
    def create_sensor_reading(**overrides):
        """Test sensör okuması oluştur."""
        return {
            "device_id": "test_device_001",
            "soil_moisture": 45.5,
            "temperature": 25.3,
            "humidity": 65.0,
            "light": 12000,
            "ph": 6.5,
            "battery": 85,
            "timestamp": datetime.utcnow().isoformat(),
            **overrides
        }
    
    @staticmethod
    def create_batch_readings(device_id: str, count: int = 10):
        """Batch sensör okuması oluştur."""
        import random
        readings = []
        base_time = datetime.utcnow()
        
        for i in range(count):
            reading = {
                "device_id": device_id,
                "soil_moisture": random.uniform(20, 80),
                "temperature": random.uniform(15, 35),
                "humidity": random.uniform(40, 90),
                "light": random.uniform(1000, 50000),
                "ph": random.uniform(5.5, 7.5),
                "battery": random.uniform(20, 100),
                "timestamp": (base_time - timedelta(minutes=i * 10)).isoformat()
            }
            readings.append(reading)
        
        return readings


def assert_response_structure(response, expected_status: int = 200):
    """Yanıt yapısını doğrula."""
    assert response.status_code == expected_status
    assert response.content_type == "application/json"


def assert_success_response(response):
    """Başarılı yanıtı doğrula."""
    assert_response_structure(response, 200)
    data = json.loads(response.data)
    assert data.get("success") is True


def assert_error_response(response, expected_status: int = 400):
    """Hata yanıtını doğrula."""
    assert_response_structure(response, expected_status)
    data = json.loads(response.data)
    assert data.get("success") is False or "error" in data
