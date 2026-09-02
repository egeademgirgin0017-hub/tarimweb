"""Koleksiyon adları ve veritabanı indeksleri.

Uygulama doğrudan PyMongo üzerinden çalışır; bu modül koleksiyon adlarını
tek noktada toplar ve uygulama başlarken oluşturulması gereken indeksleri
tanımlar. Yeni kullanıcı/cihaz/okuma sayıları artınca sorguların hızlı
kalması için kritik alanlarda indeks kurulması önemlidir.
"""
from app.database import db


def init_db_indexes():
    """Kritik sorgu alanları için MongoDB indekslerini oluşturur (idempotent)."""
    db.users.create_index("email", unique=True)
    db.devices.create_index("device_token", unique=True)
    db.devices.create_index([("user_id", 1)])
    db.farms.create_index([("user_id", 1)])
    db.fields.create_index([("user_id", 1), ("farm_id", 1)])
    db.crops.create_index([("user_id", 1), ("created_at", -1)])
    db.irrigation.create_index([("user_id", 1)])
    db.sensor_readings.create_index([("metadata.device_id", 1), ("timestamp", -1)])
    db.sensor_readings.create_index([("metadata.user_id", 1), ("timestamp", -1)])
    db.notifications.create_index([("user_id", 1), ("created_at", -1)])
    db.irrigation_rules.create_index([("user_id", 1)])
    db.irrigation_rules.create_index([("enabled", 1)])
    db.email_tokens.create_index("token", unique=True)
    db.email_tokens.create_index([("expires_at", 1)], expireAfterSeconds=0)
