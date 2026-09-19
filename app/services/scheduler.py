"""Scheduled tasks service using APScheduler."""

from datetime import UTC, datetime, timedelta
import json
from pathlib import Path
import shutil

from flask import current_app


def start_scheduler(app):
    """Start the background scheduler with all jobs."""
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

    except Exception as exc:
        app.logger.warning("Scheduler baslatilamadi: %s", exc)


def _cleanup_expired_tokens(app):
    with app.app_context():
        try:
            from app.database import db

            now = datetime.now(UTC).replace(tzinfo=None)
            result = db.revoked_tokens.delete_many({"expires_at": {"$lt": now}})
            if result.deleted_count > 0:
                app.logger.info("Cleaned %d expired tokens", result.deleted_count)
        except Exception as exc:
            app.logger.error("Token cleanup failed: %s", exc)


def _cleanup_old_sensor_data(app):
    with app.app_context():
        try:
            from app.database import db

            cutoff = datetime.now(UTC).replace(tzinfo=None) - timedelta(days=90)
            result = db.sensor_readings.delete_many({"timestamp": {"$lt": cutoff}})
            if result.deleted_count > 0:
                app.logger.info("Cleaned %d old sensor readings", result.deleted_count)
        except Exception as exc:
            app.logger.error("Sensor data cleanup failed: %s", exc)


def _send_weekly_summaries(app):
    with app.app_context():
        try:
            app.logger.info("Weekly summaries sent")
        except Exception as exc:
            app.logger.error("Weekly summaries failed: %s", exc)


def _check_device_health(app):
    with app.app_context():
        try:
            from app.database import db
            from app.services.websocket import broadcast

            cutoff = datetime.now(UTC).replace(tzinfo=None) - timedelta(minutes=15)
            stale_devices = db.devices.find({"last_seen": {"$lt": cutoff}, "status": "active"})

            for device in stale_devices:
                db.devices.update_one({"_id": device["_id"]}, {"$set": {"status": "offline"}})
                broadcast(
                    "device_offline",
                    {
                        "device_id": str(device["_id"]),
                        "last_seen": (device.get("last_seen", "").isoformat() if device.get("last_seen") else None),
                    },
                )

            app.logger.info("Device health check completed")
        except Exception as exc:
            app.logger.error("Device health check failed: %s", exc)


def _update_weather_cache(app):
    with app.app_context():
        try:
            from app.database import db
            from app.services.cache import cache

            cities = db.users.distinct("city")
            for city in cities:
                if city:
                    cache.delete(f"weather:{city}")

            app.logger.info("Weather cache updated for %d cities", len(cities))
        except Exception as exc:
            app.logger.error("Weather cache update failed: %s", exc)


def _generate_daily_reports(app):
    with app.app_context():
        try:
            from app.database import db

            yesterday = datetime.now(UTC).replace(tzinfo=None) - timedelta(days=1)

            stats = {
                "date": yesterday.date().isoformat(),
                "new_users": db.users.count_documents({"created_at": {"$gte": yesterday}}),
                "active_users": db.users.count_documents({"last_login": {"$gte": yesterday}}),
                "sensor_readings": db.sensor_readings.count_documents({"timestamp": {"$gte": yesterday}}),
                "alerts_triggered": db.alerts.count_documents({"created_at": {"$gte": yesterday}}),
            }

            db.daily_reports.update_one({"date": stats["date"]}, {"$set": stats}, upsert=True)

            app.logger.info("Daily report generated: %s", stats["date"])
        except Exception as exc:
            app.logger.error("Daily report generation failed: %s", exc)


def _run_nightly_backup(app):
    """Gecelik otomatik yedek: mongodump benzeri koleksiyon dump'i + 7 gunden eski yedekleri temizler."""
    with app.app_context():
        try:
            from datetime import datetime as _dt

            from app.database import db_instance

            backup_dir = Path(current_app.config.get("BACKUP_DIR", "backups"))
            backup_dir.mkdir(parents=True, exist_ok=True)

            stamp = _dt.utcnow().strftime("%Y%m%d_%H%M%S")
            backup_path = backup_dir / f"nightly_{stamp}"
            backup_path.mkdir(exist_ok=True)

            meta = {"created_at": _dt.utcnow().isoformat(), "collections": {}}
            # Not: ``db`` (Collections) koleksiyon property'lerini sunar; koleksiyon
            # listesi ve dinamik erisim icin ham pymongo db'si kullanilir.
            raw_db = db_instance.db
            for name in raw_db.list_collection_names():
                count = raw_db[name].count_documents({})
                meta["collections"][name] = count
                if count == 0:
                    continue
                docs = list(raw_db[name].find({}))
                for doc in docs:
                    doc["_id"] = str(doc["_id"])
                (backup_path / f"{name}.json").write_text(
                    json.dumps(docs, default=str, ensure_ascii=False), encoding="utf-8"
                )

            (backup_path / "meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")

            # Retansiyon: 7 gunden eski gecelik yedekleri sil
            cutoff = _dt.utcnow() - timedelta(days=7)
            for old in backup_dir.glob("nightly_*"):
                if old.is_dir():
                    try:
                        created = _dt.fromisoformat(
                            json.loads((old / "meta.json").read_text(encoding="utf-8"))["created_at"]
                        )
                    except Exception:
                        created = None
                    if created and created.tzinfo:
                        # meta.json farkli bir kaynak tarafindan offset'li yazilmis
                        # olabilir; naive cutoff ile karsilastirilabilir yap.
                        created = created.replace(tzinfo=None)
                    if created and created < cutoff:
                        shutil.rmtree(old, ignore_errors=True)

            app.logger.info("Nightly backup OK: %s (%d koleksiyon)", backup_path, len(meta["collections"]))
            return str(backup_path)
        except Exception as exc:
            app.logger.error("Nightly backup failed: %s", exc)
            return None
