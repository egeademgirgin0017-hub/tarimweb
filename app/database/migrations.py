"""
Veritabanı Migrasyonları
========================
"""

import logging
from datetime import datetime

logger = logging.getLogger(__name__)


class Migration:
    """Temel migrasyon sınıfı."""
    
    def __init__(self, db):
        self.db = db
        self.applied = []
    
    def apply(self, migration_func):
        """Migrasyon uygula."""
        try:
            migration_func(self.db)
            self.applied.append(migration_func.__name__)
            logger.info(f"Migrasyon uygulandı: {migration_func.__name__}")
        except Exception as e:
            logger.error(f"Migrasyon hatası: {migration_func.__name__}: {e}")
            raise
    
    def rollback(self, migration_func):
        """Migrasyonu geri al."""
        try:
            if hasattr(migration_func, 'rollback'):
                migration_func.rollback(self.db)
                logger.info(f"Migrasyon geri alındı: {migration_func.__name__}")
        except Exception as e:
            logger.error(f"Rollback hatası: {migration_func.__name__}: {e}")


def migrate_add_user_fields(db):
    """Kullanıcı alanlarını ekle."""
    db.users.update_many(
        {"role": {"$exists": False}},
        {"$set": {"role": "viewer"}}
    )
    db.users.update_many(
        {"is_active": {"$exists": False}},
        {"$set": {"is_active": True}}
    )
    db.users.update_many(
        {"created_at": {"$exists": False}},
        {"$set": {"created_at": datetime.utcnow().isoformat()}}
    )


def migrate_add_device_status(db):
    """Cihaz durumu alanlarını ekle."""
    db.devices.update_many(
        {"status": {"$exists": False}},
        {"$set": {"status": "active"}}
    )
    db.devices.update_many(
        {"last_seen": {"$exists": False}},
        {"$set": {"last_seen": None}}
    )


def migrate_add_farm_defaults(db):
    """Çiftlik varsayılan alanlarını ekle."""
    db.farms.update_many(
        {"location": {"$exists": False}},
        {"$set": {"location": {}}}
    )
    db.farms.update_many(
        {"size": {"$exists": False}},
        {"$set": {"size": 0}}
    )


def migrate_add_sensor_metadata(db):
    """Sensör okumalarına metadata ekle."""
    db.sensor_readings.update_many(
        {"quality": {"$exists": False}},
        {"$set": {"quality": "good"}}
    )


def run_migrations(db):
    """Tüm migrasyonları çalıştır."""
    migration = Migration(db)
    
    migrations = [
        migrate_add_user_fields,
        migrate_add_device_status,
        migrate_add_farm_defaults,
        migrate_add_sensor_metadata,
    ]
    
    for m in migrations:
        migration.apply(m)
    
    return migration.applied