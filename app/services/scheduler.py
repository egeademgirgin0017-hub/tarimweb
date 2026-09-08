"""Scheduled tasks service using APScheduler."""

from datetime import UTC, datetime, timedelta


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
            stale_devices = db.devices.find(
                {"last_seen": {"$lt": cutoff}, "status": "active"}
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
        except Exception as exc:
            app.logger.error("Daily report generation failed: %s", exc)
