"""``app/services/scheduler.py`` — planlanmis gorev testleri.

Zamanlayici isleri dogrudan cagrilarak (saat beklemeden) test edilir.
"""

import json
from datetime import datetime
from datetime import timezone

import pytest

from app.database import db
from app.database import db_instance
from app.services.scheduler import _check_device_health
from app.services.scheduler import _cleanup_expired_tokens
from app.services.scheduler import _cleanup_old_sensor_data
from app.services.scheduler import _generate_daily_reports
from app.services.scheduler import _run_nightly_backup
from app.services.scheduler import _send_weekly_summaries
from app.services.scheduler import _update_weather_cache
from app.services.scheduler import start_scheduler


@pytest.fixture(autouse=True)
def _clean_scheduler_collections(mongodb):
    """Her test oncesi zamanlayicinin dokundugu koleksiyonlari temizle.

    Session genelinde tek bir test DB'si paylasilir; diger dosyalarin
    biraktigi kalintilar (orn. revoked_tokens) bu testleri bozmasin.
    """
    for name in (
        "revoked_tokens",
        "sensor_readings",
        "sensor_data",
        "devices",
        "alerts",
        "users",
        "daily_reports",
        "weather_caches",
    ):
        mongodb[name].delete_many({})


def _utcnow():
    return datetime.now(timezone.utc)


class TestStartScheduler:
    def test_scheduler_registers_all_jobs(self, app):
        start_scheduler(app)

        sched = app.extensions.get("scheduler")
        assert sched is not None

        job_ids = {job.id for job in sched.get_jobs()}
        assert job_ids == {
            "cleanup_tokens",
            "cleanup_sensor_data",
            "weekly_summaries",
            "device_health",
            "weather_cache",
            "daily_weather_collection",
            "daily_reports",
            "nightly_backup",
        }
        assert len(job_ids) == 8

        sched.shutdown(wait=False)

    def test_scheduler_failure_is_swallowed(self, app, monkeypatch, caplog):
        class _Boom:
            def add_job(self, *args, **kwargs):
                raise RuntimeError("patla")

        monkeypatch.setattr(
            "apscheduler.schedulers.background.BackgroundScheduler", _Boom
        )

        start_scheduler(app)  # exception loglanip yutulmali

        assert app.extensions.get("scheduler") is None
        assert any(
            "Scheduler baslatilamadi" in rec.getMessage() for rec in caplog.records
        )


class TestCleanupExpiredTokens:
    def test_deletes_only_expired_tokens(self, app):
        from datetime import UTC
        from datetime import datetime
        from datetime import timedelta

        now = datetime.now(UTC).replace(tzinfo=None)
        db.revoked_tokens.insert_many(
            [
                {"jti": "eski", "expires_at": now - timedelta(days=1)},
                {"jti": "gecerli", "expires_at": now + timedelta(days=1)},
            ]
        )

        _cleanup_expired_tokens(app)

        remaining = {t["jti"] for t in db.revoked_tokens.find({})}
        assert remaining == {"gecerli"}

    def test_nothing_to_delete(self, app):
        _cleanup_expired_tokens(app)  # hata vermemeli
        assert db.revoked_tokens.count_documents({}) == 0


class TestCleanupOldSensorData:
    def test_deletes_readings_older_than_90_days(self, app):
        from datetime import UTC
        from datetime import datetime
        from datetime import timedelta

        now = datetime.now(UTC).replace(tzinfo=None)
        db.sensor_readings.insert_many(
            [
                {"device_id": "d1", "timestamp": now - timedelta(days=120)},
                {"device_id": "d1", "timestamp": now},
            ]
        )

        _cleanup_old_sensor_data(app)

        assert db.sensor_readings.count_documents({}) == 1


class TestSendWeeklySummaries:
    def test_runs_without_error(self, app, caplog):
        """Haftalık özet **dürüst uyarı** basmalı — "mail gidiyor" sanmamak için.

        `_send_weekly_summaries` henüz implement edilmedi; üretim kodu
        "sessiz başarı" yerine açık uyarı loglar (scheduler.py:123).
        Önce yalnız çağrılıyordu, uyarının basıldığı ölçülmüyordu.
        """
        import logging

        with caplog.at_level(logging.WARNING):
            _send_weekly_summaries(app)
        assert any(
            (
                "SKIPPED" in record.message % record.args
                if record.args
                else "SKIPPED" in record.message
            )
            for record in caplog.records
        ), "implement edilmemiş özet sessizce geçti — dürüst uyarı basılmalı"


class TestCheckDeviceHealth:
    def test_marks_stale_active_devices_offline(self, app, caplog):
        from datetime import UTC
        from datetime import datetime
        from datetime import timedelta

        now = datetime.now(UTC).replace(tzinfo=None)
        db.devices.insert_many(
            [
                {
                    "device_id": "dev-stale",
                    "status": "online",
                    "last_seen": now - timedelta(hours=2),
                },
                {"device_id": "dev-fresh", "status": "online", "last_seen": now},
                {
                    "device_id": "dev-off",
                    "status": "offline",
                    "last_seen": now - timedelta(hours=5),
                },
            ]
        )

        _check_device_health(app)

        assert db.devices.find_one({"device_id": "dev-stale"})["status"] == "offline"
        assert db.devices.find_one({"device_id": "dev-fresh"})["status"] == "online"
        assert db.devices.find_one({"device_id": "dev-off"})["status"] == "offline"
        assert any(
            "Device health check completed" in rec.getMessage()
            for rec in caplog.records
        )


class TestUpdateWeatherCache:
    def test_clears_inprocess_caches(self, app, monkeypatch):
        """Weather cache process-ici LRU + forecast'tur; Redis weather:{city} kullanilmaz."""
        import app.services.weather as wsvc

        cleared = []

        class _FakeLRU:
            def cache_clear(self):
                cleared.append("lru")

        class _FakeForecast(list):
            def clear(self):
                cleared.append("forecast")

        monkeypatch.setattr(wsvc, "_get_weather_cached", _FakeLRU())
        monkeypatch.setattr(wsvc, "_forecast_cache", _FakeForecast())

        db.users.insert_many(
            [
                {"email": "w1@test.local", "city": "Konya"},
                {"email": "w2@test.local", "city": "Ankara"},
                {"email": "w3@test.local", "city": None},
            ]
        )

        _update_weather_cache(app)

        assert sorted(cleared) == ["forecast", "lru"]

    def test_no_users(self, app, monkeypatch):
        """Hava cache'i gerçekten **temizlenmeli** (işareti ölçülmeli).

        Önce yalnız "hata vermemeli" diye çağrılıyordu, hiçbir şey
        doğrulanmıyordu. `_update_weather_cache` iki cache'i de temizler.
        """
        import app.services.weather as wsvc

        cleared: list[str] = []

        class _FakeLRU:
            def cache_clear(self):
                cleared.append("lru")

        class _FakeForecast(list):
            def clear(self):
                cleared.append("forecast")

        monkeypatch.setattr(wsvc, "_get_weather_cached", _FakeLRU())
        monkeypatch.setattr(wsvc, "_forecast_cache", _FakeForecast())

        _update_weather_cache(app)  # kullanıcı olsa da olmasa da hata vermemeli
        assert cleared == ["lru", "forecast"], f"cache temizlenmedi: {cleared}"


class TestGenerateDailyReports:
    def test_writes_daily_stats(self, app):
        from datetime import UTC
        from datetime import datetime
        from datetime import timedelta

        # Fonksiyon kendi "dun" degerini hesaplar; pencereye kesin dusen bir
        # zaman (son 23 saat) kullanarak karsilastirma yarisi onlenir.
        inside_window = datetime.now(UTC).replace(tzinfo=None) - timedelta(hours=23)
        db.users.insert_one(
            {"email": "a@b.c", "created_at": inside_window, "last_login": inside_window}
        )
        db.sensor_readings.insert_one({"timestamp": inside_window, "device_id": "d1"})
        db.alerts.insert_one({"created_at": inside_window})

        _generate_daily_reports(app)

        report = db.daily_reports.find_one({})
        assert report is not None
        assert report["new_users"] == 1
        assert report["active_users"] == 1
        assert report["sensor_readings"] == 1
        assert report["alerts_triggered"] == 1
        assert report["date"]

    def test_upserts_existing_date(self, app):
        from datetime import UTC
        from datetime import datetime
        from datetime import timedelta

        yesterday = datetime.now(UTC).replace(tzinfo=None) - timedelta(days=1)
        date_str = yesterday.date().isoformat()
        db.daily_reports.insert_one({"date": date_str, "new_users": 999})

        _generate_daily_reports(app)

        assert db.daily_reports.count_documents({"date": date_str}) == 1
        assert db.daily_reports.find_one({"date": date_str})["new_users"] == 0


class TestRunNightlyBackup:
    def test_creates_backup_with_meta_and_retention(self, app, tmp_path):
        from datetime import timedelta

        app.config["BACKUP_DIR"] = str(tmp_path)

        db.users.insert_one({"email": "backup@test.local", "name": "Yedek"})
        db.devices.insert_one({"device_id": "dev-b1"})
        empty = db_instance.db["bos_koleksiyon"]
        empty.insert_one({"_id": "x"})
        empty.delete_one({"_id": "x"})  # bos koleksiyon: count == 0 dali

        # Eski yedek klasoru (retansiyon silmeli)
        old_dir = tmp_path / "nightly_20000101_000000"
        old_dir.mkdir()
        (old_dir / "meta.json").write_text(
            json.dumps({"created_at": (_utcnow() - timedelta(days=30)).isoformat()}),
            encoding="utf-8",
        )

        result = _run_nightly_backup(app)

        assert result is not None
        backup_path = tmp_path / result
        assert backup_path.exists()
        meta = json.loads((backup_path / "meta.json").read_text(encoding="utf-8"))
        assert meta["collections"]["users"] == 1
        assert meta["collections"]["devices"] == 1
        assert meta["collections"]["bos_koleksiyon"] == 0
        # Bos koleksiyon dump edilmez (JSONL formatinda yazilir)
        assert not (backup_path / "bos_koleksiyon.jsonl").exists()
        users_backup = [
            json.loads(line)
            for line in (backup_path / "users.jsonl")
            .read_text(encoding="utf-8")
            .splitlines()
            if line.strip()
        ]
        assert users_backup[0]["email"] == "backup@test.local"
        assert not old_dir.exists()  # retansiyon sildi

    def test_backup_failure_returns_none(self, app, tmp_path, caplog):
        # Hedef bir dosya oldugu icin mkdir basarisiz olur -> exception yakalanir
        blocker = tmp_path / "nightly_blocker"
        blocker.write_text("bu bir dosya", encoding="utf-8")
        app.config["BACKUP_DIR"] = str(blocker)

        result = _run_nightly_backup(app)

        assert result is None
        assert any(
            "Nightly backup failed" in rec.getMessage() for rec in caplog.records
        )
