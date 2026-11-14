"""
TOPRAK - Database Connection Module
MongoDB bağlantısı ve koleksiyon erişimi.
"""

import os

from flask import current_app
from flask import g
from pymongo import MongoClient
from pymongo.errors import ConnectionFailure
from pymongo.errors import PyMongoError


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

        mongo_uri = app.config.get("MONGO_URI") or os.getenv(
            "MONGO_URI", "mongodb://localhost:27017/"
        )
        db_name = app.config.get("MONGO_DB_NAME") or os.getenv(
            "MONGO_DB_NAME", "tarim_web"
        )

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

    def current_app_name(self):
        """Mevcut Flask app'in adını döndür (current_app ile)."""
        if current_app:
            return current_app.name
        return None

    def flask_g_user(self):
        """Flask g nesnesinden kullanıcı bilgisini al."""
        return g.get("user") if g else None

    def ensure_indexes(self, app=None):
        """Kritik index'leri otomatik oluştur (idempotent — tekrar çalıştırılabilir).

        Args:
            app: Flask app instance (optional — loglama için).
        """
        if self._db is None:
            return

        log = app.logger.info if app else print
        created = 0
        skipped = 0

        # ── Cihazlar ──
        # `device_id` unique index'i: PARTIAL. Gerekce (9.49): eski kayitlarda
        # `device_id` null (18 kayit) oldugu icin MongoDB unique index'i
        # "E11000 duplicate key: {device_id: null}" ile KURULAMIYORDU ve her
        # acilista uyariyordu. Bu kayitlar `device_token_hash` tasimiyor, yani
        # hicbir IoT cihaziyla baglanamiyorlar (test/demo kalinti).
        #
        # Burada iki secenek vardi:
        #   a) kayitlara benzersiz device_id ATAMAK  -> canli veriye mudahale
        #   b) partial index: yalnizca string device_id'leri kapsa
        # (b) secildi: veriye HICBIR dokunulmadan ayni hizmet saglaniyor.
        # null olmayan device_id'ler icin benzersizlik garantisi degismiyor.
        indexes = [
            (
                "devices",
                [("device_id", 1)],
                {
                    "unique": True,
                    "name": "idx_devices_device_id",
                    "partialFilterExpression": {"device_id": {"$type": "string"}},
                },
            ),
            ("devices", [("farm_id", 1)], {"name": "idx_devices_farm_id"}),
            ("devices", [("user_id", 1)], {"name": "idx_devices_user_id"}),
            ("devices", [("status", 1)], {"name": "idx_devices_status"}),
        ]

        # ── Sensör okumaları ──
        indexes += [
            (
                "sensor_readings",
                [("device_id", 1), ("timestamp", -1)],
                {"name": "idx_sensor_readings_device_time"},
            ),
            (
                "sensor_readings",
                [("timestamp", -1)],
                {"name": "idx_sensor_readings_time"},
            ),
            (
                "sensor_readings",
                [("sensor_type", 1), ("device_id", 1)],
                {"name": "idx_sensor_type_device"},
            ),
            # Sahiplik sorguları `metadata.user_id` + `timestamp` kullanıyor
            # (excel_export `_sensor_rows`, reports/weekly). Bu bileşik indeks
            # olmadan her sorgu collection scan yapıyordu.
            (
                "sensor_readings",
                [("metadata.user_id", 1), ("timestamp", -1)],
                {"name": "idx_sensor_readings_user_time"},
            ),
            # Cihaz bazlı en-son-okuma (iot/routes.py, automation.py) için
            (
                "sensor_readings",
                [("metadata.device_id", 1), ("timestamp", -1)],
                {"name": "idx_sensor_readings_meta_device_time"},
            ),
        ]
        # TTL index sensör verisi otomatik temizliği için (14 gün)
        indexes.append(
            (
                "sensor_readings",
                [("timestamp", 1)],
                {
                    "expireAfterSeconds": 14 * 24 * 3600,
                    "name": "idx_sensor_readings_ttl",
                },
            )
        )

        # ── Hava durumu TTL indexleri (90 gun sonra otomatik sil) ──
        indexes.append(
            (
                "weather_history",
                [("timestamp", 1)],
                {
                    "expireAfterSeconds": 90 * 24 * 3600,
                    "name": "idx_weather_history_ttl",
                },
            )
        )
        indexes.append(
            (
                "weather_forecast",
                [("timestamp", 1)],
                {
                    "expireAfterSeconds": 90 * 24 * 3600,
                    "name": "idx_weather_forecast_ttl",
                },
            )
        )

        # ── Metin araması için test collection indexi ──
        # Text search queries require a $text index on test_collection
        indexes.append(
            (
                "test_collection",
                [("name", "text"), ("description", "text")],
                {"name": "text_search_index"},
            )
        )

        # ── Sulama ──
        indexes += [
            (
                "irrigation",
                [("farm_id", 1), ("created_at", -1)],
                {"name": "idx_irrigation_farm_time"},
            ),
            (
                "irrigation",
                [("user_id", 1), ("status", 1)],
                {"name": "idx_irrigation_user_status"},
            ),
            (
                "irrigation_records",
                [("field_id", 1), ("created_at", -1)],
                {"name": "idx_irrigation_records_field_time"},
            ),
            (
                "irrigation_records",
                [("status", 1)],
                {"name": "idx_irrigation_records_status"},
            ),
            (
                "irrigation_events",
                [("field_id", 1), ("created_at", -1)],
                {"name": "idx_irrigation_events_field_time"},
            ),
        ]

        # ── Bildirimler ──
        indexes += [
            (
                "notifications",
                [("user_id", 1), ("created_at", -1)],
                {"name": "idx_notifications_user_time"},
            ),
            (
                "notifications",
                [("user_id", 1), ("is_read", 1)],
                {"name": "idx_notifications_user_read"},
            ),
        ]

        # ── Raporlar ──
        indexes += [
            (
                "reports",
                [("user_id", 1), ("created_at", -1)],
                {"name": "idx_reports_user_time"},
            ),
            (
                "reports",
                [("farm_id", 1), ("crop_type", 1)],
                {"name": "idx_reports_farm_crop"},
            ),
        ]

        # ── Token revoke (TTL ile otomatik temizleme) ──
        indexes.append(
            (
                "revoked_tokens",
                [("expires_at", 1)],
                {"expireAfterSeconds": 0, "name": "idx_revoked_tokens_ttl"},
            )
        )

        # ── AI sohbet onay tokenlari (TTL ile otomatik temizleme) ──
        # `expires_at` BSON datetime olarak yazilir; expireAfterSeconds=0
        # alan gecmis belgeleri MongoDB arka planda siler. Uygulama yine de
        # kendi son-kullanma kontrolunu yapar (TTL silme gecikmelidir).
        indexes += [
            (
                "ai_chat_confirmations",
                [("expires_at", 1)],
                {
                    "expireAfterSeconds": 0,
                    "name": "idx_ai_chat_confirmations_ttl",
                },
            ),
            (
                "ai_chat_history_confirmations",
                [("expires_at", 1)],
                {
                    "expireAfterSeconds": 0,
                    "name": "idx_ai_chat_history_confirmations_ttl",
                },
            ),
        ]

        # ── Haritalar ──
        indexes += [
            ("fields", [("farm_id", 1)], {"name": "idx_fields_farm_id"}),
            (
                "fields",
                [("center.lat", 1), ("center.lon", 1)],
                {"name": "idx_fields_location"},
            ),
        ]

        # ── Arama ──
        indexes += [
            (
                "search_history",
                [("user_id", 1), ("created_at", -1)],
                {"name": "idx_search_history_user_time"},
            ),
        ]

        # ── Anomaliler ──
        indexes += [
            (
                "anomalies",
                [("device_id", 1), ("detected_at", -1)],
                {"name": "idx_anomalies_device_time"},
            ),
            ("anomalies", [("status", 1)], {"name": "idx_anomalies_status"}),
        ]

        # ── IoT cihaz logları ──
        indexes += [
            (
                "device_logs",
                [("device_id", 1), ("timestamp", -1)],
                {"name": "idx_device_logs_device_time"},
            ),
            ("device_logs", [("timestamp", -1)], {"name": "idx_device_logs_time"}),
        ]

        # ── Otomasyon kuralları ──
        indexes += [
            (
                "automation_rules",
                [("user_id", 1), ("is_active", 1)],
                {"name": "idx_automation_rules_user_active"},
            ),
            (
                "automation_rules",
                [("trigger_type", 1)],
                {"name": "idx_automation_rules_trigger"},
            ),
        ]

        # ── Oturumlar ──
        indexes += [
            (
                "sessions",
                [("user_id", 1), ("created_at", -1)],
                {"name": "idx_sessions_user_time"},
            ),
            (
                "sessions",
                [("expires_at", 1)],
                {"expireAfterSeconds": 0, "name": "idx_sessions_ttl"},
            ),
        ]

        # ── Bildirimler push ──
        indexes += [
            ("push_subscriptions", [("user_id", 1)], {"name": "idx_push_subs_user"}),
        ]

        # ── Mahsuller ──
        indexes += [
            (
                "crops",
                [("user_id", 1), ("season", 1)],
                {"name": "idx_crops_user_season"},
            ),
        ]

        # ── Toprak analizi & tarla dönüşü ──
        indexes += [
            (
                "soil_tests",
                [("user_id", 1), ("field_id", 1), ("created_at", -1)],
                {"name": "idx_soil_tests_user_field_time"},
            ),
            (
                "crop_rotation_history",
                [("user_id", 1), ("field_id", 1)],
                {"unique": True, "name": "idx_crop_rotation_user_field"},
            ),
            (
                "harvest_predictions",
                [("user_id", 1), ("created_at", -1)],
                {"name": "idx_harvest_predictions_user_time"},
            ),
        ]

        # ── Yedekleme ──
        indexes += [
            ("backup_logs", [("created_at", -1)], {"name": "idx_backup_logs_time"}),
        ]

        def _ensure(collection_name, keys, options=None):
            nonlocal created, skipped
            idx_name = (
                options.get("name")
                if options
                else f"idx_{collection_name}_{'_'.join(str(k[0]) for k in keys)}"
            )
            try:
                coll = self._db[collection_name]
                existing = {idx["name"]: idx for idx in coll.list_indexes()}
                if idx_name in existing:
                    skipped += 1
                    return

                # Ayni anahtar desenine sahip FARKLI ADLI bir index varsa MongoDB
                # "Index already exists with a different name" ile reddeder ve
                # her acilista gurultulu uyari uretir (9.49). Oysa index zaten
                # VAR: ayni islevi goruyor. Once esdeger aranir.
                #
                # DIKKAT: `unique` de karsilastirilir. Anahtar deseni ayni ama
                # mevcut index unique DEGILSE "atlandi" demek yanlis olurdu:
                # benzersizlik garantisi saglanmaz. O durumda eski index
                # dusurulup istenen olusturulur. Index dusurmek VERI KAYBI
                # YAPMAZ - yalnizca indekslemeyi gecici olarak kaldirir.
                key_repr = list(keys)
                want_unique = bool(options.get("unique")) if options else False
                for name, idx in existing.items():
                    if name == "_id_":
                        continue
                    if list(idx.get("key", {}).items()) != key_repr:
                        continue
                    if bool(idx.get("unique")) == want_unique:
                        skipped += 1
                        if app:
                            app.logger.info(
                                "Index atlandi (esdeger mevcut): %s.%s -> %s",
                                collection_name,
                                idx_name,
                                name,
                            )
                        else:
                            print(
                                f"Index atlandi (esdeger mevcut): "
                                f"{collection_name}.{idx_name} -> {name}"
                            )
                        return
                    if app:
                        app.logger.info(
                            "Index yeniden kuruluyor (unique farki): %s: %s -> %s",
                            collection_name,
                            name,
                            idx_name,
                        )
                    else:
                        print(
                            f"Index yeniden kuruluyor (unique farki): "
                            f"{collection_name}: {name} -> {idx_name}"
                        )
                    coll.drop_index(name)
                    break

                (
                    coll.create_index(keys, **options)
                    if options
                    else coll.create_index(keys)
                )
                created += 1
                if app:
                    app.logger.info(
                        "Index olusturuldu: %s.%s (%s)", collection_name, idx_name, keys
                    )
                else:
                    print(f"Index olusturuldu: {collection_name}.{idx_name} ({keys})")
            except (PyMongoError, TypeError, ValueError, AttributeError) as exc:
                if app:
                    app.logger.warning(
                        "Index olusturulamadi %s.%s: %s",
                        collection_name,
                        idx_name,
                        exc,
                    )
                else:
                    print(f"Index olusturulamadi {collection_name}.{idx_name}: {exc}")

        for coll_name, keys, opts in indexes:
            _ensure(coll_name, keys, opts)

        if app:
            log(
                "Index yonetimi tamamlandi: %d olusturuldu, %d atlandi (zaten var)",
                created,
                skipped,
            )
        else:
            print(
                f"Index yonetimi tamamlandi: {created} olusturuldu, {skipped} atlandi (zaten var)"
            )

    def close(self):
        """Bağlantıyı kapat."""
        if self.client:
            self.client.close()


# Global database instance
db_instance = Database()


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
    def notification_preferences(self):
        return db_instance.db.notification_preferences

    @property
    def feedback(self):
        return db_instance.db.feedback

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
    def irrigation_events(self):
        """Sulama olayları (raporlama aggregate'leri için)."""
        return db_instance.db.irrigation_events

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
    def image_stats(self):
        """Görsel yükleme sayaç/istatistik koleksiyonu."""
        return db_instance.db.image_stats

    @property
    def ai_predictions(self):
        """AI servislerinin tahmin kayitlari (``ai/data/collector.py``)."""
        return db_instance.db.ai_predictions

    @property
    def ml_predictions(self):
        """``app/ml/predictions.py`` tahmin kayitlari."""
        return db_instance.db.ml_predictions

    @property
    def energy_logs(self):
        """Enerji tuketim kayitlari (analitik aggregate'leri icin)."""
        return db_instance.db.energy_logs

    @property
    def irrigation_commands(self):
        """Sulama komut kayitlari (AI dashboard)."""
        return db_instance.db.irrigation_commands

    @property
    def irrigation_schedules(self):
        """Olusturulan sulama planlari."""
        return db_instance.db.irrigation_schedules

    @property
    def irrigation_decisions(self):
        """Akilli sulama karar kayitlari."""
        return db_instance.db.irrigation_decisions

    @property
    def device_status_history(self):
        """Cihaz durum degisiklik gecmisi (farm-scoped status endpoint'i)."""
        return db_instance.db.device_status_history

    @property
    def weather_history(self):
        """Gecmis hava durumu kayitlari."""
        return db_instance.db.weather_history

    @property
    def communication_config(self):
        """Cihaz haberlesme oncelik yapilandirmalari (ESP32 comms)."""
        return db_instance.db.communication_config

    @property
    def local_buffer(self):
        """Cevrimdisi senkronizasyon tamponu (ESP32 comms)."""
        return db_instance.db.local_buffer

    @property
    def critical_events(self):
        """Kritik cihaz olaylari (ESP32 comms)."""
        return db_instance.db.critical_events

    @property
    def sync_history(self):
        """Senkronizasyon denemesi gecmisi (ESP32 comms)."""
        return db_instance.db.sync_history

    @property
    def soil_tests(self):
        """Toprak analiz test kayitlari."""
        return db_instance.db.soil_tests

    @property
    def crop_rotation_history(self):
        """Tarla donusu gecmisi."""
        return db_instance.db.crop_rotation_history

    @property
    def harvest_predictions(self):
        """Hasat tahmini denetim kayitlari."""
        return db_instance.db.harvest_predictions

    def list_collection_names(self):
        """Veritabanindaki koleksiyon adlarini listele (``app/models`` icin)."""
        return db_instance.db.list_collection_names()

    @property
    def fs(self):
        return db_instance.db.fs


db = Collections()
