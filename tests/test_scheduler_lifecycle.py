"""Scheduler lifecycle: no import-time jobs, one start per app.

Round 10.7 regression guard. ``app/__init__.py`` creates a module-level app,
so ``wsgi.py`` calling ``create_app()`` again produced two apps and two
schedulers. These tests pin the single-entry-point contract.
"""

import pytest

from app import create_app
from app.services.scheduler import start_scheduler

EXPECTED_JOBS = {
    "cleanup_tokens",
    "cleanup_sensor_data",
    "weekly_summaries",
    "device_health",
    "weather_cache",
    "daily_weather_collection",
    "daily_reports",
    "nightly_backup",
}


def test_importing_scheduler_module_starts_nothing():
    import app.services.scheduler as scheduler_module

    # Modül import edildiğinde global bir scheduler/job listesi olmamalı.
    assert not hasattr(scheduler_module, "scheduler")


def test_testing_factory_does_not_start_scheduler(app):
    assert "scheduler" not in app.extensions


def test_wsgi_reuses_the_module_level_app():
    import app as app_package
    import wsgi

    assert wsgi.app is app_package.app
    assert wsgi.application is app_package.app


def test_start_scheduler_is_idempotent(app):
    first = start_scheduler(app)
    second = start_scheduler(app)
    try:
        assert first is second
        job_ids = {job.id for job in first.get_jobs()}
        assert job_ids == EXPECTED_JOBS
    finally:
        first.shutdown(wait=False)


def test_multiple_apps_have_independent_schedulers(monkeypatch):
    monkeypatch.setenv("TESTING", "true")
    first_app = create_app()
    second_app = create_app()
    first = start_scheduler(first_app)
    second = start_scheduler(second_app)
    try:
        assert first is not second
        assert {j.id for j in first.get_jobs()} == EXPECTED_JOBS
        assert {j.id for j in second.get_jobs()} == EXPECTED_JOBS
    finally:
        first.shutdown(wait=False)
        second.shutdown(wait=False)


def test_shutdown_stops_the_scheduler(app):
    scheduler = start_scheduler(app)
    scheduler.shutdown(wait=False)
    try:
        assert scheduler.running is False
    finally:
        # Extension stays attached; ensure a later test app is unaffected.
        app.extensions.pop("scheduler", None)


@pytest.mark.parametrize("job_id", sorted(EXPECTED_JOBS))
def test_each_production_job_is_registered(app, job_id):
    scheduler = start_scheduler(app)
    try:
        assert scheduler.get_job(job_id) is not None
    finally:
        scheduler.shutdown(wait=False)
        app.extensions.pop("scheduler", None)
