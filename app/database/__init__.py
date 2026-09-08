"""
TOPRAK - Database Connection Module
MongoDB bağlantısı ve koleksiyon erişimi.
"""
import os
from flask import current_app, g
from pymongo import MongoClient
from pymongo.errors import ConnectionFailure


class Database:
    """MongoDB veritabanı bağlantısı yöneticisi."""
    
    def __init__(self):
        self.client = None
        self._db = None
    
    def init_app(self, app):
        """Flask uygulaması ile başlat (idempotent - çift init'e dayanıklı)."""
        if self.client is not None and self._db is not None:
            app.logger.info(
                "MongoDB zaten bagli (%s) - yeniden init atlandi", self._db.name
            )
            return

        mongo_uri = app.config.get("MONGO_URI", "mongodb://localhost:27017/")
        db_name = app.config.get("MONGO_DB_NAME", "tarim_web")
        
        try:
            self.client = MongoClient(
                mongo_uri,
                serverSelectionTimeoutMS=5000,
                maxPoolSize=50,
                minPoolSize=10,
                maxIdleTimeMS=30000,
                retryWrites=True,
                retryReads=True,
            )
            # Bağlantıyı test et
            self.client.admin.command("ping")
            self._db = self.client[db_name]
            app.logger.info("MongoDB baglandi: %s/%s", mongo_uri, db_name)
        except ConnectionFailure as e:
            app.logger.error("MongoDB baglanti hatasi: %s", e)
            raise
    
    @property
    def db(self):
        """Veritabanı instance'ını döndür."""
        return self._db
    
    def command(self, *args, **kwargs):
        """MongoDB komutu çalıştır."""
        return self._db.command(*args, **kwargs)
    
    def get_collection(self, name):
        """Koleksiyon al."""
        return self._db[name]
    
    def close(self):
        """Bağlantıyı kapat."""
        if self.client:
            self.client.close()


# Global database instance
db_instance = Database()


def get_db():
    """Mevcut veritabanı instance'ını al."""
    return db_instance.db


# Koleksiyon erişimi için kolay erişim
class Collections:
    @property
    def users(self):
        return db_instance.db.users
    
    @property
    def farms(self):
        return db_instance.db.farms
    
    @property
    def fields(self):
        return db_instance.db.fields
    
    @property
    def crops(self):
        return db_instance.db.crops
    
    @property
    def devices(self):
        return db_instance.db.devices
    
    @property
    def sensors(self):
        return db_instance.db.sensors
    
    @property
    def sensor_data(self):
        return db_instance.db.sensor_data
    
    @property
    def sensor_readings(self):
        return db_instance.db.sensor_readings
    
    @property
    def irrigation_records(self):
        return db_instance.db.irrigation_records
    
    @property
    def notifications(self):
        return db_instance.db.notifications
    
    @property
    def weather_data(self):
        return db_instance.db.weather_data
    
    @property
    def email_tokens(self):
        return db_instance.db.email_tokens
    
    @property
    def revoked_tokens(self):
        return db_instance.db.revoked_tokens
    
    @property
    def push_subscriptions(self):
        return db_instance.db.push_subscriptions
    
    @property
    def audit_logs(self):
        return db_instance.db.audit_logs
    
    @property
    def heartbeats(self):
        return db_instance.db.heartbeats
    
    @property
    def sehirler(self):
        return db_instance.db.sehirler
    
    @property
    def daily_reports(self):
        return db_instance.db.daily_reports
    
    @property
    def device_logs(self):
        return db_instance.db.device_logs
    
    @property
    def api_logs(self):
        return db_instance.db.api_logs
    
    @property
    def sessions(self):
        return db_instance.db.sessions
    
    @property
    def token_blacklist(self):
        return db_instance.db.token_blacklist
    
    @property
    def iot_devices(self):
        return db_instance.db.iot_devices
    
    @property
    def irrigation_rules(self):
        return db_instance.db.irrigation_rules
    
    
    @property
    def alerts(self):
        return db_instance.db.alerts
    
    @property
    def anomalies(self):
        return db_instance.db.anomalies
    
    @property
    def firmware(self):
        return db_instance.db.firmware
    
    @property
    def ota_updates(self):
        return db_instance.db.ota_updates
    
    @property
    def harvests(self):
        return db_instance.db.harvests
    
    @property
    def irrigation_logs(self):
        return db_instance.db.irrigation_logs
    
    @property
    def device_commands(self):
        return db_instance.db.device_commands
    
    @property
    def irrigation(self):
        return db_instance.db.irrigation
    
    @property
    def automation_rules(self):
        return db_instance.db.automation_rules

    @property
    def weather_cache(self):
        return db_instance.db.weather_cache

    @property
    def search_history(self):
        return db_instance.db.search_history

    @property
    def reports(self):
        return db_instance.db.reports

    @property
    def analytics(self):
        return db_instance.db.analytics

    @property
    def images(self):
        return db_instance.db.images
    
    @property
    def fs(self):
        return db_instance.db.fs


db = Collections()
