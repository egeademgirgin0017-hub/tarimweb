"""Zamanlanmis gorevler (APScheduler).

Haftaly/aaylik ozet e-postalarini otomatik gonderir ve
eski sensor verilerini temizler.
"""
import logging
from datetime import UTC, datetime, timedelta

from apscheduler.schedulers.background import BackgroundScheduler

from app.database import db

logger = logging.getLogger(__name__)

scheduler = BackgroundScheduler(timezone="UTC")

# Sensor verilerinin kac gunde bir temizlenecegi
SENSOR_RETENTION_DAYS = 180


def send_scheduled_emails(kind):
    """Tum opt-in kullanicilara ozet e-postasi gonder.

    kind: "weekly" veya "monthly"
    """
    from app.email_templates import send_weekly_summary_email

    pref_key = "weekly_email" if kind == "weekly" else "monthly_email"
    period = "Haftalik" if kind == "weekly" else "Aylik"

    users = db.users.find(
        {f"settings.{pref_key}": True},
        {"email": 1, "settings": 1},
    )
    sent = skipped = 0
    for user in users:
        email = user.get("email")
        if not email:
            continue
        try:
            if send_weekly_summary_email(email, str(user["_id"])):
                sent += 1
            else:
                skipped += 1
        except Exception:
            logger.exception("Ozet e-postasi gonderilemedi: %s", email)
            skipped += 1
    logger.info(
        "%s ozet e-postalari tamamlandi: %d gonderildi, %d atlandi",
        period, sent, skipped,
    )
    return {"sent": sent, "skipped": skipped}


def run_auto_irrigation_rules():
    """Aktif otomatik sulama kurallarini degerlendir.

    Her kural icin vananin tarlasindaki son toprak nemini kontrol eder;
    esik altina dustuyse vanayi acar ve bildirim gonderir.
    """
    from bson import ObjectId
    from bson.errors import InvalidId

    rules = list(db.irrigation_rules.find({"enabled": True}))
    triggered = 0
    for rule in rules:
        valve_id = rule.get("valve_id")
        try:
            void = ObjectId(valve_id)
        except (InvalidId, TypeError):
            continue
        valve = db.irrigation.find_one({"_id": void})
        if not valve or valve.get("status") in ("open", "açık"):
            continue  # vana zaten acik

        # Son sensor okumasini bul (vananin tarlasindaki cihazlardan)
        device_ids = []
        farm_id = valve.get("farm_id")
        if farm_id:
            device_ids = [
                str(d["_id"]) for d in db.devices.find({"farm_id": farm_id})
            ]
        if not device_ids:
            device_ids = [
                str(d["_id"]) for d in db.devices.find({"user_id": rule["user_id"]})
            ]
        if not device_ids:
            continue

        last = db.sensor_readings.find_one(
            {"metadata.device_id": {"$in": device_ids}},
            sort=[("timestamp", -1)],
        )
        if not last or last.get("soil_moisture") is None:
            continue

        if last["soil_moisture"] < rule.get("soil_below", 0):
            db.irrigation.update_one(
                {"_id": void},
                {"$set": {
                    "status": "open",
                    "opened_at": datetime.now(UTC).replace(tzinfo=None),
                }},
            )
            db.irrigation_rules.update_one(
                {"_id": rule["_id"]},
                {"$set": {"last_triggered": datetime.now(UTC).replace(tzinfo=None)}},
            )
            triggered += 1
            try:
                from app.services.notifications import create_notification
                create_notification(
                    user_id=rule["user_id"],
                    title="Otomatik sulama baslatildi",
                    message=(
                        f"Toprak nemi %{last['soil_moisture']} seviyesine dustu; "
                        f"'{rule.get('valve_name')}' vanasi otomatik acildi."
                    ),
                    type_="irrigation",
                )
            except Exception:
                logger.exception("Otomatik sulama bildirimi gonderilemedi")
    if triggered:
        logger.info("Otomatik sulama: %d vana acildi", triggered)
    return triggered


def cleanup_old_sensor_data():
    """Belirtilen gunden eski sensor okumalarini sil (TTL benzeri)."""
    cutoff = datetime.now(UTC).replace(tzinfo=None) - timedelta(
        days=SENSOR_RETENTION_DAYS
    )
    result = db.sensor_readings.delete_many({"timestamp": {"$lt": cutoff}})
    if result.deleted_count:
        logger.info(
            "%d eski sensor okumasi silindi (kesin tarih: %s)",
            result.deleted_count, cutoff.isoformat(),
        )
    return result.deleted_count


def start_scheduler(app):
    """Zamanlanmis gorevleri baslat (uygulama baslangicinda cagirin).

    Test ortaminda cagrilmamalidir; sadece production/development icindir.
    """
    if scheduler.get_jobs():
        return scheduler  # zaten baslatilmis

    # Haftalik ozet: Pazartesi 09:00 UTC (12:00 TR)
    scheduler.add_job(
        send_scheduled_emails,
        trigger="cron",
        day_of_week="mon",
        hour=9,
        minute=0,
        args=["weekly"],
        id="weekly_summary_emails",
        replace_existing=True,
    )

    # Aylik ozet: Her ayin 1'i 09:00 UTC
    scheduler.add_job(
        send_scheduled_emails,
        trigger="cron",
        day=1,
        hour=9,
        minute=0,
        args=["monthly"],
        id="monthly_summary_emails",
        replace_existing=True,
    )

    # Otomatik sulama kurallari: Her 5 dakikada bir
    scheduler.add_job(
        run_auto_irrigation_rules,
        trigger="interval",
        minutes=5,
        id="auto_irrigation_rules",
        replace_existing=True,
    )

    # Eski veri temizligi: Her gun 03:00 UTC
    scheduler.add_job(
        cleanup_old_sensor_data,
        trigger="cron",
        hour=3,
        minute=0,
        id="sensor_data_cleanup",
        replace_existing=True,
    )

    scheduler.start()
    app.logger.info("Zamanlanmis gorevler baslatildi")
    return scheduler


def stop_scheduler():
    """Zamanlayiciyi durdur (kapanista)."""
    if scheduler.running:
        scheduler.shutdown(wait=False)
