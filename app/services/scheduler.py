"""Scheduled tasks service using APScheduler."""

import json
import shutil
from datetime import UTC
from datetime import datetime
from datetime import timedelta
from pathlib import Path

import requests
from flask import current_app
from pymongo.errors import PyMongoError

from app.services.weather_collector import collect_weather_for_all_cities


def start_scheduler(app):
    """Start the background scheduler with all jobs.

    Idempotent per app: if a scheduler is already attached (debug reloader or
    a second factory call), reuse it instead of starting a duplicate.
    """
    existing = app.extensions.get("scheduler")
    if existing is not None:
        app.logger.debug("Scheduler zaten calisiyor - yeniden baslatma atlandi")
        return existing

    try:
        from apscheduler.schedulers.background import BackgroundScheduler
        from apscheduler.triggers.cron import CronTrigger
        from apscheduler.triggers.interval import IntervalTrigger

        scheduler = BackgroundScheduler()

        # Clean up expired tokens every hour
        scheduler.add_job(
            _cleanup_expired_tokens,
            trigger=IntervalTrigger(hours=1),
            args=[app],
            id="cleanup_tokens",
            name="Clean expired JWT tokens",
        )

        # Clean up old sensor data (keep 90 days)
        scheduler.add_job(
            _cleanup_old_sensor_data,
            trigger=CronTrigger(hour=3, minute=0),
            args=[app],
            id="cleanup_sensor_data",
            name="Clean old sensor data",
        )

        # Send weekly summary emails (Monday 9 AM)
        scheduler.add_job(
            _send_weekly_summaries,
            trigger=CronTrigger(day_of_week="mon", hour=9, minute=0),
            args=[app],
            id="weekly_summaries",
            name="Send weekly summary emails",
        )

        # Check device health every 5 minutes
        scheduler.add_job(
            _check_device_health,
            trigger=IntervalTrigger(minutes=5),
            args=[app],
            id="device_health",
            name="Check IoT device health",
        )

        # Update weather cache every 30 minutes
        scheduler.add_job(
            _update_weather_cache,
            trigger=IntervalTrigger(minutes=30),
            args=[app],
            id="weather_cache",
            name="Update weather cache",
        )

        # Collect daily weather for all Turkish cities (06:00 AM every day)
        scheduler.add_job(
            _collect_daily_weather,
            trigger=CronTrigger(hour=6, minute=0),
            args=[app],
            id="daily_weather_collection",
            name="Daily weather collection for Turkish cities",
        )

        # Generate daily reports at midnight
        scheduler.add_job(
            _generate_daily_reports,
            trigger=CronTrigger(hour=0, minute=5),
            args=[app],
            id="daily_reports",
            name="Generate daily reports",
        )

        # Nightly backup at 02:30 AM + 7-day retention inside the job
        scheduler.add_job(
            _run_nightly_backup,
            trigger=CronTrigger(hour=2, minute=30),
            args=[app],
            id="nightly_backup",
            name="Nightly MongoDB backup",
        )

        scheduler.start()
        app.logger.info("Scheduler started with %d jobs", len(scheduler.get_jobs()))
        app.extensions["scheduler"] = scheduler
        return scheduler

    except (ImportError, OSError, RuntimeError, TypeError, ValueError) as exc:
        app.logger.warning("Scheduler baslatilamadi: %s", exc)


def _collect_daily_weather(app):
    """Gunluk hava durumu toplama gorevi. Tum Turk iller icin veri ceker."""
    with app.app_context():
        try:
            result = collect_weather_for_all_cities(fresh=True)
            app.logger.info(
                "Gunluk hava toplama tamam: %d basarili, %d basarisiz (tarih: %s)",
                result.get("collected", 0),
                result.get("failed", 0),
                result.get("date", "bilinmiyor"),
            )
        except (
            requests.RequestException,
            PyMongoError,
            ValueError,
            TypeError,
            KeyError,
            AttributeError,
            OSError,
        ) as exc:
            app.logger.error("Gunluk hava toplama hatasi: %s", exc)


def _cleanup_expired_tokens(app):
    with app.app_context():
        try:
            from app.database import db

            now = datetime.now(UTC).replace(tzinfo=None)
            result = db.revoked_tokens.delete_many({"expires_at": {"$lt": now}})
            if result.deleted_count > 0:
                app.logger.info("Cleaned %d expired tokens", result.deleted_count)
        except PyMongoError as exc:
            app.logger.error("Token cleanup failed: %s", exc)


def _cleanup_old_sensor_data(app):
    with app.app_context():
        try:
            from app.database import db

            cutoff = datetime.now(UTC).replace(tzinfo=None) - timedelta(days=90)
            result = db.sensor_readings.delete_many({"timestamp": {"$lt": cutoff}})
            if result.deleted_count > 0:
                app.logger.info("Cleaned %d old sensor readings", result.deleted_count)
        except PyMongoError as exc:
            app.logger.error("Sensor data cleanup failed: %s", exc)


def _send_weekly_summaries(app):
    # Haftalık özet e-postaları henüz implement edilmedi. Sessiz başarı logu
    # yerine dürüst uyarı basılır, böylece kimse "mail gidiyor" sanmaz.
    with app.app_context():
        app.logger.warning("Weekly summaries SKIPPED: e-posta özeti implement edilmedi")


def _check_device_health(app):
    with app.app_context():
        try:
            from app.database import db
            from app.services.websocket import broadcast

            cutoff = datetime.now(UTC).replace(tzinfo=None) - timedelta(minutes=15)
            stale_devices = db.devices.find(
                {"last_seen": {"$lt": cutoff}, "status": "online"}
            )

            for device in stale_devices:
                db.devices.update_one(
                    {"_id": device["_id"]}, {"$set": {"status": "offline"}}
                )
                broadcast(
                    "device_offline",
                    {
                        "device_id": str(device["_id"]),
                        "last_seen": (
                            device.get("last_seen", "").isoformat()
                            if device.get("last_seen")
                            else None
                        ),
                    },
                )

            app.logger.info("Device health check completed")
        except (PyMongoError, OSError, TypeError, ValueError, AttributeError) as exc:
            app.logger.error("Device health check failed: %s", exc)


def _update_weather_cache(app):
    """Hava durumu cache'ini tazeler.

    weather servisi Redis'te ``weather:{city}`` anahtarı KULLANMAZ; process-içi
    LRU (``_get_weather_cached``) + ``_forecast_cache`` kullanır. Eski kod Redis'te
    hiçbir zaman yazılmayan key'leri siliyordu — ölü iş. Doğru temizlik burada.
    """
    with app.app_context():
        try:
            from app.services import weather as wsvc

            wsvc._get_weather_cached.cache_clear()
            wsvc._forecast_cache.clear()
            app.logger.info("Weather cache refreshed (in-process LRU + forecast)")
        except (ImportError, AttributeError, TypeError, ValueError) as exc:
            app.logger.error("Weather cache update failed: %s", exc)


def _generate_daily_reports(app):
    with app.app_context():
        try:
            from app.database import db

            yesterday = datetime.now(UTC).replace(tzinfo=None) - timedelta(days=1)

            stats = {
                "date": yesterday.date().isoformat(),
                "new_users": db.users.count_documents(
                    {"created_at": {"$gte": yesterday}}
                ),
                "active_users": db.users.count_documents(
                    {"last_login": {"$gte": yesterday}}
                ),
                "sensor_readings": db.sensor_readings.count_documents(
                    {"timestamp": {"$gte": yesterday}}
                ),
                "alerts_triggered": db.alerts.count_documents(
                    {"created_at": {"$gte": yesterday}}
                ),
            }

            db.daily_reports.update_one(
                {"date": stats["date"]}, {"$set": stats}, upsert=True
            )

            app.logger.info("Daily report generated: %s", stats["date"])
        except (PyMongoError, TypeError, ValueError, KeyError, AttributeError) as exc:
            app.logger.error("Daily report generation failed: %s", exc)


def _run_nightly_backup(app):
    """Gecelik yedek: koleksiyonları streaming JSON satırları ile diske yazar.

    Not: Tüm koleksiyonu list() ile RAM'e çekmez (OOM koruması). Her doküman
    JSON-lines olarak tek tek yazılır. _id string'e çevrilmez, bson tipini
    korumak için json_util kullanılır.
    """
    with app.app_context():
        try:
            from datetime import datetime as _dt

            from bson import json_util

            from app.database import db_instance

            backup_dir = Path(current_app.config.get("BACKUP_DIR", "backups"))
            backup_dir.mkdir(parents=True, exist_ok=True)

            stamp = _dt.utcnow().strftime("%Y%m%d_%H%M%S")
            backup_path = backup_dir / f"nightly_{stamp}"
            backup_path.mkdir(exist_ok=True)

            meta = {"created_at": _dt.utcnow().isoformat(), "collections": {}}
            raw_db = db_instance.db
            for name in raw_db.list_collection_names():
                count = raw_db[name].count_documents({})
                meta["collections"][name] = count
                if count == 0:
                    continue
                out_path = backup_path / f"{name}.jsonl"
                written = 0
                with out_path.open("w", encoding="utf-8") as fh:
                    for doc in raw_db[name].find({}).batch_size(500):
                        fh.write(json_util.dumps(doc, ensure_ascii=False) + "\n")
                        written += 1
                        if written % 5000 == 0:
                            app.logger.info(
                                "Backup %s: %d/%d yazıldı", name, written, count
                            )

            (backup_path / "meta.json").write_text(
                json.dumps(meta, indent=2), encoding="utf-8"
            )

            # Retansiyon: 7 gunden eski gecelik yedekleri sil
            cutoff = _dt.utcnow() - timedelta(days=7)
            for old in backup_dir.glob("nightly_*"):
                if old.is_dir():
                    try:
                        created = _dt.fromisoformat(
                            json.loads((old / "meta.json").read_text(encoding="utf-8"))[
                                "created_at"
                            ]
                        )
                    except (OSError, TypeError, ValueError, KeyError):
                        created = None
                    if created and created.tzinfo:
                        # meta.json farkli bir kaynak tarafindan offset'li yazilmis
                        # olabilir; naive cutoff ile karsilastirilabilir yap.
                        created = created.replace(tzinfo=None)
                    if created and created < cutoff:
                        shutil.rmtree(old, ignore_errors=True)

            app.logger.info(
                "Nightly backup OK: %s (%d koleksiyon)",
                backup_path,
                len(meta["collections"]),
            )
            return str(backup_path)
        except (
            PyMongoError,
            OSError,
            TypeError,
            ValueError,
            KeyError,
            AttributeError,
        ) as exc:
            app.logger.error("Nightly backup failed: %s", exc)
            return None
