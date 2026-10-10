"""
MongoDB Index Definitions

This module defines all MongoDB indexes for optimal query performance.
Run init_db_indexes() on application startup to ensure all indexes exist.
"""

from pymongo.errors import PyMongoError

# Degistirilen index'lerin eski versiyonlari: startup'ta dusurulur,
# ayni key'lerle yeni tanim gereksiz skip edilmesin.
LEGACY_INDEX_DROPS = {
    "users": ["idx_users_phone_unique"],
}

INDEX_DEFINITIONS = {
    "users": [
        {"keys": [("email", 1)], "unique": True, "name": "idx_users_email_unique"},
        # NOT: sparse yerine partialFilterExpression — sparse index, phone: ""
        # (bos string) alanini da indeksledigi icin ikinci phone'suz kullanici
        # kaydinda E11000 DuplicateKeyError firlatiyordu. Partial index yalnizca
        # dolu ("" dan buyuk) string phone alanlarini indeksler.
        {
            "keys": [("phone", 1)],
            "unique": True,
            "partialFilterExpression": {"phone": {"$type": "string", "$gt": ""}},
            "name": "idx_users_phone_unique_v2",
        },
        {"keys": [("created_at", -1)], "name": "idx_users_created_at"},
        {"keys": [("last_login", -1)], "name": "idx_users_last_login"},
        {"keys": [("city", 1)], "name": "idx_users_city"},
        {"keys": [("email_verified", 1)], "name": "idx_users_email_verified"},
    ],
    "farms": [
        # Kod user_id ile sorguluyor (owner_id değil) — bkz. app/farms/routes.py
        {"keys": [("user_id", 1)], "name": "idx_farms_user_id"},
        {
            "keys": [("user_id", 1), ("created_at", -1)],
            "name": "idx_farms_user_created",
        },
        {"keys": [("city", 1)], "name": "idx_farms_city"},
        {"keys": [("name", "text")], "name": "idx_farms_name_text"},
    ],
    "fields": [
        {"keys": [("farm_id", 1)], "name": "idx_fields_farm_id"},
        {"keys": [("user_id", 1)], "name": "idx_fields_user_id"},
        {
            "keys": [("farm_id", 1), ("created_at", -1)],
            "name": "idx_fields_farm_created",
        },
        # Yazıcı alan adı `crop_name` (fields/__init__.py:63)
        {"keys": [("crop_name", 1)], "name": "idx_fields_crop_name"},
    ],
    "crops": [
        # Kod user_id + farm_id (str) ile sorguluyor; field_id/planting_date
        # alanları hiçbir yazıcı tarafından üretilmiyor (crops/routes.py:53-62).
        {"keys": [("farm_id", 1)], "name": "idx_crops_farm_id"},
        {"keys": [("user_id", 1)], "name": "idx_crops_user_id"},
        {"keys": [("crop_name", 1)], "name": "idx_crops_crop_name"},
        {"keys": [("plant_date", -1)], "name": "idx_crops_plant_date"},
        {"keys": [("harvest_date", 1)], "name": "idx_crops_harvest_date"},
        {"keys": [("status", 1)], "name": "idx_crops_status"},
    ],
    "devices": [
        {"keys": [("user_id", 1)], "name": "idx_devices_user_id"},
        {"keys": [("farm_id", 1)], "name": "idx_devices_farm_id"},
        # ESP32 heartbeat / admin kayıt çakışma kontrolü device_id ile yapılır
        {
            "keys": [("device_id", 1)],
            "unique": True,
            "name": "idx_devices_device_id_unique",
        },
        {"keys": [("status", 1)], "name": "idx_devices_status"},
        {"keys": [("last_seen", -1)], "name": "idx_devices_last_seen"},
        {"keys": [("user_id", 1), ("status", 1)], "name": "idx_devices_user_status"},
        {"keys": [("authorized", 1)], "name": "idx_devices_authorized"},
    ],
    # Platformun en çok sorgulanan koleksiyonu — tüm okumalar metadata uzerinden
    "sensor_readings": [
        {
            "keys": [("metadata.device_id", 1), ("timestamp", -1)],
            "name": "idx_readings_device_ts",
        },
        {
            "keys": [("metadata.user_id", 1), ("timestamp", -1)],
            "name": "idx_readings_user_ts",
        },
        {"keys": [("timestamp", -1)], "name": "idx_readings_timestamp"},
        # TTL index: 1 yildan eski okumalari otomatik sil
        {
            "keys": [("timestamp", 1)],
            "expireAfterSeconds": 31536000,
            "name": "idx_readings_ttl",
        },
    ],
    "sensors": [
        {"keys": [("device_id", 1)], "name": "idx_sensors_device_id"},
        {"keys": [("user_id", 1)], "name": "idx_sensors_user_id"},
        {"keys": [("sensor_type", 1)], "name": "idx_sensors_type"},
        {"keys": [("timestamp", -1)], "name": "idx_sensors_timestamp"},
        {
            "keys": [("device_id", 1), ("timestamp", -1)],
            "name": "idx_sensors_device_timestamp",
        },
    ],
    "sensor_data": [
        {"keys": [("sensor_id", 1)], "name": "idx_sensor_data_sensor_id"},
        {"keys": [("device_id", 1)], "name": "idx_sensor_data_device_id"},
        {"keys": [("timestamp", -1)], "name": "idx_sensor_data_timestamp"},
        {
            "keys": [("sensor_id", 1), ("timestamp", -1)],
            "name": "idx_sensor_data_sensor_timestamp",
        },
        # TTL index: auto-delete data older than 1 year
        {
            "keys": [("timestamp", 1)],
            "expireAfterSeconds": 31536000,
            "name": "idx_sensor_data_ttl",
        },
        # Mükerrer önleme (§9): mesaj kimliği (UUID) tekil. Yeniden gönderimde
        # sunucu aynı message_id'yi görünce ikinci kayıt yazmaz. `sparse` +
        # `partialFilterExpression`: message_id'si olmayan ESKİ kayıtlar
        # indekslenmez (mevcut veri uyumluluğu korunur; Aşama 2 öncesi paketlerde
        # alan yok). Yeni ölçümler (Aşama 2) message_id taşır.
        {
            "keys": [("device_id", 1), ("message_id", 1)],
            "unique": True,
            "sparse": True,
            "name": "idx_sensor_data_device_message_unique",
        },
    ],
    "critical_events": [
        {"keys": [("device_id", 1)], "name": "idx_critical_events_device_id"},
        {"keys": [("timestamp", -1)], "name": "idx_critical_events_timestamp"},
        {
            "keys": [("device_id", 1), ("severity", 1)],
            "name": "idx_critical_events_device_severity",
        },
        # Mükerrer önleme (§9): kritik olaylar da message_id ile tekil.
        # Alarma konu tekrar gönderim ikinci bir olay kaydı üretmez.
        {
            "keys": [("device_id", 1), ("message_id", 1)],
            "unique": True,
            "sparse": True,
            "name": "idx_critical_events_device_message_unique",
        },
    ],
    "irrigation": [
        # Yazıcı (irrigation/service.py:162-171) farm_id (str) ve schedule
        # saklıyor; field_id/start_time alanları hiç üretilmiyor.
        {"keys": [("farm_id", 1)], "name": "idx_irrigation_farm_id"},
        {"keys": [("user_id", 1)], "name": "idx_irrigation_user_id"},
        {"keys": [("created_at", -1)], "name": "idx_irrigation_created_at"},
        {"keys": [("status", 1)], "name": "idx_irrigation_status"},
    ],
    "notifications": [
        {"keys": [("user_id", 1)], "name": "idx_notifications_user_id"},
        {"keys": [("user_id", 1), ("read", 1)], "name": "idx_notifications_user_read"},
        {"keys": [("created_at", -1)], "name": "idx_notifications_created_at"},
        {"keys": [("type", 1)], "name": "idx_notifications_type"},
    ],
    "weather_cache": [
        {"keys": [("location", 1)], "name": "idx_weather_location"},
        {
            "keys": [("cached_at", 1)],
            "expireAfterSeconds": 3600,
            "name": "idx_weather_ttl",
        },
    ],
    "revoked_tokens": [
        {"keys": [("jti", 1)], "unique": True, "name": "idx_revoked_tokens_jti"},
        {
            "keys": [("expires_at", 1)],
            "expireAfterSeconds": 0,
            "name": "idx_revoked_tokens_ttl",
        },
    ],
    "email_tokens": [
        {"keys": [("token", 1)], "unique": True, "name": "idx_email_tokens_token"},
        {
            "keys": [("expires_at", 1)],
            "expireAfterSeconds": 0,
            "name": "idx_email_tokens_ttl",
        },
    ],
    "images": [
        {"keys": [("user_id", 1)], "name": "idx_images_user_id"},
        {"keys": [("field_id", 1)], "name": "idx_images_field_id"},
        {"keys": [("uploaded_at", -1)], "name": "idx_images_uploaded_at"},
    ],
    "reports": [
        {"keys": [("user_id", 1)], "name": "idx_reports_user_id"},
        {"keys": [("created_at", -1)], "name": "idx_reports_created_at"},
        {"keys": [("type", 1)], "name": "idx_reports_type"},
    ],
}


def init_db_indexes():
    """
    Initialize all MongoDB indexes.

    This function should be called during application startup.
    It creates all defined indexes if they don't already exist.
    Idempotent: safe to call multiple times.
    """
    import logging

    from app.database import db

    logger = logging.getLogger(__name__)
    created_count = 0
    skipped_count = 0
    error_count = 0

    for collection_name, indexes in INDEX_DEFINITIONS.items():
        collection = getattr(db, collection_name, None)
        if collection is None:
            try:
                collection = db[collection_name]
            except (TypeError, AttributeError):
                error_count += len(indexes)
                logger.warning("Koleksiyon bulunamadi: %s", collection_name)
                continue

        # Mevcut index bilgilerini al (key'leri ile birlikte)
        try:
            existing_indexes = collection.index_information()
        except PyMongoError:
            existing_indexes = {}

        # Legacy index migration: kalmis eski index'leri dusur (yerine v2 geldi)
        for legacy_name in LEGACY_INDEX_DROPS.get(collection_name, []):
            if legacy_name in existing_indexes:
                try:
                    collection.drop_index(legacy_name)
                    logger.info(
                        "Dropped legacy index %s on %s", legacy_name, collection_name
                    )
                    existing_indexes.pop(legacy_name, None)
                except PyMongoError as e:
                    logger.warning(
                        "Failed to drop legacy index %s on %s: %s",
                        legacy_name,
                        collection_name,
                        e,
                    )

        # Mevcut index'lerin key'lerini hesapla (comparison icin)
        existing_key_map = {}
        for idx_name, idx_info in existing_indexes.items():
            if idx_name == "_id_":
                continue
            key_tuple = tuple(sorted(idx_info.get("key", [])))
            existing_key_map[key_tuple] = idx_name

        for index_def in indexes:
            try:
                index_options = {k: v for k, v in index_def.items() if k != "keys"}
                keys = index_def["keys"]
                index_name = index_options.pop("name")

                # Tam eslesme: Ayni isimde index varsa skip
                if index_name in existing_indexes:
                    skipped_count += 1
                    continue

                # Key eslesme: Ayni key'lerle baska bir index varsa skip (farkli isim olabilir)
                key_tuple = tuple(sorted(keys))
                if key_tuple in existing_key_map:
                    skipped_count += 1
                    logger.debug(
                        "Index on %s with keys %s already exists as '%s', skipping '%s'",
                        collection_name,
                        keys,
                        existing_key_map[key_tuple],
                        index_name,
                    )
                    continue

                # Create the index
                collection.create_index(keys, name=index_name, **index_options)
                created_count += 1
                logger.debug("Created index %s on %s", index_name, collection_name)

            except PyMongoError as e:
                # IndexVarZaten farkli option'larla varsa (code 85) skip et
                error_code = getattr(e, "code", None) if hasattr(e, "code") else None
                if error_code == 85:
                    skipped_count += 1
                    logger.debug(
                        "Index on %s already exists with different options: %s",
                        collection_name,
                        e,
                    )
                else:
                    error_count += 1
                    logger.warning(
                        "Failed to create index %s on %s: %s",
                        index_def.get("name", "unknown"),
                        collection_name,
                        e,
                    )

    logger.info(
        "MongoDB indexes: %d created, %d skipped (already exist), %d errors",
        created_count,
        skipped_count,
        error_count,
    )

    return {
        "created": created_count,
        "skipped": skipped_count,
        "errors": error_count,
    }


def get_index_stats():
    """Get statistics about all indexes."""
    from app.database import db

    stats = {}
    for collection_name in INDEX_DEFINITIONS.keys():
        try:
            collection = db[collection_name]
            indexes = collection.index_information()  # index_info() diye bir metod yok
            stats[collection_name] = {
                "index_count": len(indexes),
                "indexes": list(indexes.keys()),
            }
        except PyMongoError:
            stats[collection_name] = {"index_count": 0, "indexes": []}

    return stats
