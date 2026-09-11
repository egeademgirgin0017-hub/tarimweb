#!/usr/bin/env python3
"""Veritabanı başlatma scripti."""

import os
from pymongo import MongoClient

def init_database():
    """MongoDB koleksiyonları ve indekslerini oluştur."""
    uri = os.getenv("MONGO_URI", "mongodb://localhost:27017")
    client = MongoClient(uri)
    db = client["tarim_platform"]
    
    # Koleksiyonlar
    collections = [
        "users",
        "devices",
        "farms",
        "fields",
        "sensors",
        "sensor_readings",
        "crops",
        "irrigation_logs",
        "weather_data",
        "notifications",
        "audit_logs",
        "ai_predictions",
        "reports",
        "images",
        "push_subscriptions"
    ]
    
    for col in collections:
        if col not in db.list_collection_names():
            db.create_collection(col)
            print(f"  ✅ {col} oluşturuldu")
    
    # İndeksler
    db.users.create_index("email", unique=True)
    db.devices.create_index("device_id", unique=True)
    db.sensor_readings.create_index([("device_id", 1), ("timestamp", -1)])
    db.audit_logs.create_index([("user_id", 1), ("timestamp", -1)])
    db.ai_predictions.create_index([("device_id", 1), ("timestamp", -1)])
    
    print("✅ Veritabanı başlatıldı!")

if __name__ == "__main__":
    init_database()
