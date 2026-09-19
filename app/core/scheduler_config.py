#!/usr/bin/env python
"""
APScheduler entegrasyonu: Arka planda düzenli backup ve maintenance işleri.
Flask uygulamasından startup'da çağrılır: app/core/scheduler.py
"""

import logging
from apscheduler.triggers.cron import CronTrigger
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from scripts.backup_manager import BackupManager

logger = logging.getLogger(__name__)

scheduler = BackgroundScheduler()


def init_scheduler(app):
    """Scheduler'ı Flask uygulaması ile başlat."""
    
    if app.config.get("TESTING"):
        logger.info("⏭️  Scheduler disabled in TESTING mode")
        return
    
    if scheduler.running:
        logger.warning("⚠️  Scheduler already running")
        return
    
    # ===== BACKUP JOBS =====
    
    # Her gün saat 2:00 UTC'de MongoDB backup
    scheduler.add_job(
        BackupManager.backup_mongodb,
        trigger=CronTrigger(hour=2, minute=0),
        id="backup_mongodb_daily",
        name="Daily MongoDB Backup",
        replace_existing=True,
        misfire_grace_time=300
    )
    
    # Her gün saat 3:00 UTC'de Redis backup
    scheduler.add_job(
        BackupManager.backup_redis,
        trigger=CronTrigger(hour=3, minute=0),
        id="backup_redis_daily",
        name="Daily Redis Backup",
        replace_existing=True,
        misfire_grace_time=300
    )
    
    # ===== MAINTENANCE JOBS =====
    
    # Her saat eski yedekleri temizle
    scheduler.add_job(
        BackupManager._cleanup_old_backups,
        args=[BackupManager.MONGO_BACKUP_DIR],
        trigger=CronTrigger(minute=0),
        id="cleanup_old_backups_hourly",
        name="Hourly Backup Cleanup",
        replace_existing=True,
        misfire_grace_time=300
    )
    
    # ===== START SCHEDULER =====
    try:
        scheduler.start()
        logger.info("✅ APScheduler started successfully")
        logger.info(f"   📋 Jobs scheduled:")
        for job in scheduler.get_jobs():
            logger.info(f"      - {job.name} (trigger: {job.trigger})")
    except Exception as e:
        logger.error(f"❌ Failed to start scheduler: {e}")
        raise


def stop_scheduler():
    """Scheduler'ı durdur (graceful shutdown)."""
    if scheduler.running:
        scheduler.shutdown()
        logger.info("✅ APScheduler stopped")
