"""
Veritabanı Seed Verileri
========================
"""

import logging
import random
from datetime import UTC
from datetime import datetime
from datetime import timedelta

logger = logging.getLogger(__name__)


def seed_users(db):
    """Örnek kullanıcı verileri ekle."""
    users = [
        {
            "username": "admin",
            "email": "admin@tarimplatform.com",
            "first_name": "Admin",
            "last_name": "Kullanıcı",
            "role": "admin",
            "is_active": True,
            "is_verified": True,
            "created_at": datetime.now(UTC).replace(tzinfo=None).isoformat(),
        },
        {
            "username": "ciftci1",
            "email": "ciftci1@tarimplatform.com",
            "first_name": "Mehmet",
            "last_name": "Yılmaz",
            "role": "farm_manager",
            "is_active": True,
            "is_verified": True,
            "created_at": datetime.now(UTC).replace(tzinfo=None).isoformat(),
        },
    ]

    for user in users:
        if not db.users.find_one({"username": user["username"]}):
            db.users.insert_one(user)
            logger.info(f"Kullanıcı eklendi: {user['username']}")


def seed_farms(db):
    """Örnek çiftlik verileri ekle."""
    farms = [
        {
            "name": "Merkez Çiftlik",
            "owner_id": None,
            "location": {"lat": 39.9334, "lng": 32.8597, "city": "Ankara"},
            "size": 500,
            "created_at": datetime.now(UTC).replace(tzinfo=None).isoformat(),
        },
        {
            "name": "Yan Çiftlik",
            "owner_id": None,
            "location": {"lat": 41.0082, "lng": 28.9784, "city": "İstanbul"},
            "size": 200,
            "created_at": datetime.now(UTC).replace(tzinfo=None).isoformat(),
        },
    ]

    for farm in farms:
        if not db.farms.find_one({"name": farm["name"]}):
            db.farms.insert_one(farm)
            logger.info(f"Çiftlik eklendi: {farm['name']}")


def seed_devices(db):
    """Örnek cihaz verileri ekle."""
    farms = list(db.farms.find())
    if not farms:
        return

    devices = [
        {
            "device_id": "ESP32-001",
            "name": "Sensör Istasyonu 1",
            "farm_id": str(farms[0]["_id"]),
            "field_id": None,
            "status": "active",
            "sensors": ["soil_moisture", "temperature", "humidity"],
            "last_seen": datetime.now(UTC).replace(tzinfo=None).isoformat(),
            "created_at": datetime.now(UTC).replace(tzinfo=None).isoformat(),
        },
        {
            "device_id": "ESP32-002",
            "name": "Sensör Istasyonu 2",
            "farm_id": str(farms[0]["_id"]),
            "field_id": None,
            "status": "active",
            "sensors": ["soil_moisture", "temperature", "humidity", "light"],
            "last_seen": datetime.now(UTC).replace(tzinfo=None).isoformat(),
            "created_at": datetime.now(UTC).replace(tzinfo=None).isoformat(),
        },
    ]

    for device in devices:
        if not db.devices.find_one({"device_id": device["device_id"]}):
            db.devices.insert_one(device)
            logger.info(f"Cihaz eklendi: {device['device_id']}")


def seed_sensor_readings(db):
    """Örnek sensör okumaları ekle."""
    devices = list(db.devices.find())
    if not devices:
        return

    now = datetime.now(UTC).replace(tzinfo=None)

    for device in devices:
        # Son 24 saat için örnek veriler
        for i in range(24):
            reading = {
                "device_id": device["device_id"],
                "timestamp": (now - timedelta(hours=i)).isoformat(),
                "soil_moisture": random.uniform(20, 80),
                "temperature": random.uniform(15, 35),
                "humidity": random.uniform(30, 90),
                "light": random.uniform(1000, 50000),
                "quality": "good",
            }
            db.sensor_readings.insert_one(reading)

    logger.info(f"Sensör okumaları eklendi: {len(devices) * 24} kayıt")


def seed_all(db):
    """Tüm seed verilerini ekle."""
    seed_users(db)
    seed_farms(db)
    seed_devices(db)
    seed_sensor_readings(db)
    logger.info("Tüm seed verileri eklendi")
