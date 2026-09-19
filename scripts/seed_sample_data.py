#!/usr/bin/env python
"""
Tarım platformu için örnek veri (seed data) oluşturur.
Kullanım: docker-compose exec api python scripts/seed_sample_data.py
"""

import os
import sys
from datetime import datetime, timedelta
from pymongo import MongoClient

# MongoDB bağlantı
mongo_uri = os.getenv("MONGO_URI", "mongodb://localhost:27017/")
db_name = os.getenv("MONGO_DB_NAME", "tarim_web")

client = MongoClient(mongo_uri)
db = client[db_name]


def seed_data():
    """Örnek veri ekler."""
    
    # Veritabanı koleksiyonlarını temizle (test için)
    print("🗑️  Clearing existing data...")
    db.users.delete_many({})
    db.farms.delete_many({})
    db.devices.delete_many({})
    db.irrigation_schedules.delete_many({})
    db.sensor_data.delete_many({})
    
    # ===== ADMIN USER =====
    print("👤 Creating admin user...")
    admin_user = {
        "email": "admin@tarim.com",
        "username": "admin",
        "password_hash": "hashed_password_here",
        "role": "admin",
        "is_verified": True,
        "created_at": datetime.utcnow()
    }
    admin_result = db.users.insert_one(admin_user)
    admin_id = admin_result.inserted_id
    print(f"   ✓ Admin: admin@tarim.com")
    
    # ===== FARMER USER =====
    print("🚜 Creating farmer user...")
    farmer_user = {
        "email": "farmer@tarim.com",
        "username": "farmer",
        "password_hash": "hashed_password_here",
        "role": "user",
        "is_verified": True,
        "created_at": datetime.utcnow()
    }
    farmer_result = db.users.insert_one(farmer_user)
    farmer_id = farmer_result.inserted_id
    print(f"   ✓ Farmer: farmer@tarim.com")
    
    # ===== TEST FARM =====
    print("🌾 Creating test farm...")
    test_farm = {
        "name": "Test Çiftliği",
        "description": "Tarım platformu test ortamı için örnek çiftlik",
        "owner_id": farmer_id,
        "location": {
            "type": "Point",
            "coordinates": [32.8597, 39.9334]
        },
        "area_hectares": 25.5,
        "soil_type": "Killi",
        "irrigation_type": "Damla Sulama",
        "created_at": datetime.utcnow()
    }
    farm_result = db.farms.insert_one(test_farm)
    farm_id = farm_result.inserted_id
    print(f"   ✓ Farm: Test Çiftliği")
    
    # ===== IoT DEVICES =====
    print("📡 Creating IoT devices...")
    
    devices_data = [
        {
            "name": "Toprak Nemi Sensörü #1",
            "device_type": "soil_moisture_sensor",
            "device_id": "device_001",
            "device_token": "token_soil_001"
        },
        {
            "name": "Sıcaklık Sensörü #1",
            "device_type": "temperature_sensor",
            "device_id": "device_002",
            "device_token": "token_temp_001"
        },
        {
            "name": "Sulama Kontrol Cihazı #1",
            "device_type": "watering_controller",
            "device_id": "device_003",
            "device_token": "token_water_001"
        }
    ]
    
    device_ids = []
    for i, dev_data in enumerate(devices_data):
        device = {
            **dev_data,
            "farm_id": farm_id,
            "location": {
                "type": "Point",
                "coordinates": [32.8597 + (i * 0.003), 39.9334 + (i * 0.001)]
            },
            "status": "active",
            "battery_level": 85 + (i * 5),
            "last_reading": datetime.utcnow(),
            "created_at": datetime.utcnow()
        }
        dev_result = db.devices.insert_one(device)
        device_ids.append(dev_result.inserted_id)
        print(f"   ✓ Device: {dev_data['name']}")
    
    # ===== IRRIGATION SCHEDULES =====
    print("💧 Creating irrigation schedule...")
    
    schedule = {
        "farm_id": farm_id,
        "device_id": device_ids[2],  # Watering controller
        "start_time": "06:00",
        "end_time": "10:00",
        "frequency": "daily",
        "days_of_week": ["monday", "wednesday", "friday"],
        "duration_minutes": 30,
        "water_volume_liters": 1000,
        "status": "active",
        "created_at": datetime.utcnow()
    }
    db.irrigation_schedules.insert_one(schedule)
    print(f"   ✓ Schedule created")
    
    # ===== SENSOR DATA (14 data points) =====
    print("📊 Creating sensor data...")
    
    sensor_readings = []
    
    # Toprak nemi (device 1) - 7 gün
    for i in range(7):
        reading_time = datetime.utcnow() - timedelta(days=i)
        sensor_readings.append({
            "device_id": device_ids[0],
            "farm_id": farm_id,
            "sensor_type": "soil_moisture",
            "value": 45.5 + (i * 2.3),
            "unit": "%",
            "timestamp": reading_time,
            "location": {
                "type": "Point",
                "coordinates": [32.8597, 39.9334]
            }
        })
    
    # Sıcaklık (device 2) - 7 gün
    for i in range(7):
        reading_time = datetime.utcnow() - timedelta(days=i)
        sensor_readings.append({
            "device_id": device_ids[1],
            "farm_id": farm_id,
            "sensor_type": "temperature",
            "value": 22.5 + (i * 0.8),
            "unit": "°C",
            "timestamp": reading_time,
            "location": {
                "type": "Point",
                "coordinates": [32.8600, 39.9335]
            }
        })
    
    if sensor_readings:
        db.sensor_data.insert_many(sensor_readings)
        print(f"   ✓ {len(sensor_readings)} sensor readings created")
    
    # ===== SUMMARY =====
    print("\n" + "=" * 60)
    print("✅ Seed data başarıyla oluşturuldu!")
    print("=" * 60)
    print(f"👤 Users: 2 (1 admin, 1 farmer)")
    print(f"🌾 Farms: 1")
    print(f"📡 Devices: 3 (soil, temp, water)")
    print(f"💧 Schedules: 1")
    print(f"📊 Sensor readings: {len(sensor_readings)}")
    print("\n🔑 Test credentials:")
    print(f"   Admin:  admin@tarim.com")
    print(f"   Farmer: farmer@tarim.com")
    print("\n💡 API: http://localhost:8090")


if __name__ == "__main__":
    try:
        seed_data()
    except Exception as e:
        print(f"❌ Hata: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc()
        sys.exit(1)
