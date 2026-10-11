# -*- coding: utf-8 -*-
"""§10.1 otomatik senkronizasyon tetikleyici (`app/sync/sync_scheduler.py`).

`evaluate_trigger` saf karar mantığı + `SyncScheduler` çakışma/debounce
korumasını test eder. Senaryo C (bağlantı geri gelince otomatik sync) ve
§10.1'in iki zorunlu koruması (sürekli tetiklemeyi önle, çakışmayı önle)
burada kilitlenir. Gerçek donanım/ağ gerektirmez (Kural 13/15).
"""

import pytest

from app.sync.sync_scheduler import SyncScheduler
from app.sync.sync_scheduler import SyncTrigger
from app.sync.sync_scheduler import evaluate_trigger

# ===== evaluate_trigger: saf koşul değerlendirmesi (§10.1) =====


def test_first_connect_when_never_synced():
    assert (
        evaluate_trigger(
            SyncTrigger.FIRST_CONNECT,
            pending_count=0,
            queue_threshold=100,
            seconds_since_last_sync=None,
            sync_interval_seconds=300,
        )
        is True
    )


def test_first_connect_false_after_previous_sync():
    assert (
        evaluate_trigger(
            SyncTrigger.FIRST_CONNECT,
            pending_count=0,
            queue_threshold=100,
            seconds_since_last_sync=10,
            sync_interval_seconds=300,
        )
        is False
    )


def test_reconnect_syncs_when_pending_data():
    """Senaryo C — bağlantı geri geldi, kuyrukta yüzlerce mesaj var -> sync."""
    assert (
        evaluate_trigger(
            SyncTrigger.RECONNECT,
            pending_count=250,
            queue_threshold=100,
            seconds_since_last_sync=3600,
            sync_interval_seconds=300,
        )
        is True
    )


def test_reconnect_skipped_when_queue_empty():
    assert (
        evaluate_trigger(
            SyncTrigger.RECONNECT,
            pending_count=0,
            queue_threshold=100,
            seconds_since_last_sync=3600,
            sync_interval_seconds=300,
        )
        is False
    )


def test_queue_threshold_boundary():
    assert (
        evaluate_trigger(
            SyncTrigger.QUEUE_THRESHOLD,
            pending_count=99,
            queue_threshold=100,
            seconds_since_last_sync=1,
            sync_interval_seconds=300,
        )
        is False
    )
    assert (
        evaluate_trigger(
            SyncTrigger.QUEUE_THRESHOLD,
            pending_count=100,
            queue_threshold=100,
            seconds_since_last_sync=1,
            sync_interval_seconds=300,
        )
        is True
    )


def test_interval_boundary():
    base = dict(
        pending_count=0,
        queue_threshold=100,
        seconds_since_last_sync=299,
        sync_interval_seconds=300,
    )
    assert evaluate_trigger(SyncTrigger.INTERVAL, **base) is False
    base["seconds_since_last_sync"] = 300
    assert evaluate_trigger(SyncTrigger.INTERVAL, **base) is True


def test_critical_always_triggers():
    """Kritik mesaj diğer eşiklerden bağımsız tetikler (§12)."""
    assert (
        evaluate_trigger(
            SyncTrigger.CRITICAL,
            pending_count=0,
            queue_threshold=100,
            seconds_since_last_sync=0,
            sync_interval_seconds=10_000,
        )
        is True
    )


def test_retry_due_requires_previous_failure():
    base = dict(
        pending_count=1,
        queue_threshold=100,
        seconds_since_last_sync=120,
        sync_interval_seconds=300,
        last_sync_failed=True,
        retry_delay_seconds=60,
    )
    assert evaluate_trigger(SyncTrigger.RETRY_DUE, **base) is True
    base["last_sync_failed"] = False
    assert evaluate_trigger(SyncTrigger.RETRY_DUE, **base) is False


def test_retry_due_respects_delay():
    assert (
        evaluate_trigger(
            SyncTrigger.RETRY_DUE,
            pending_count=1,
            queue_threshold=100,
            seconds_since_last_sync=30,
            sync_interval_seconds=300,
            last_sync_failed=True,
            retry_delay_seconds=60,
        )
        is False
    )


# ===== SyncScheduler: çakışma kilidi (§10.1) =====


def test_scheduler_runs_when_admitted():
    scheduler = SyncScheduler(min_interval_seconds=0)
    calls = []
    out = scheduler.maybe_sync(
        "dev-1",
        trigger=SyncTrigger.RECONNECT,
        run_sync=lambda: calls.append(1) or {"sent": 2},
        pending_count=250,
        queue_threshold=100,
        sync_interval_seconds=300,
    )
    assert out["status"] == "synced"
    assert out["result"] == {"sent": 2}
    assert calls == [1]


def test_scheduler_skips_when_condition_not_met():
    scheduler = SyncScheduler(min_interval_seconds=0)
    calls = []
    out = scheduler.maybe_sync(
        "dev-1",
        trigger=SyncTrigger.RECONNECT,
        run_sync=lambda: calls.append(1),
        pending_count=0,  # boş kuyruk -> reconnect tetiklemez
        queue_threshold=100,
        sync_interval_seconds=300,
    )
    assert out["status"] == "skipped"
    assert calls == []


def test_concurrent_sync_is_deferred():
    """Çakışma kilidi — sync sürerken yeni tetikleme reddedilir (§10.1)."""
    scheduler = SyncScheduler(min_interval_seconds=0)
    scheduler.mark_started("dev-1")
    assert scheduler.is_in_flight("dev-1") is True
    # Aynı cihazda ikinci tetikleme kabul edilmemeli.
    assert (
        scheduler.admit(
            "dev-1",
            SyncTrigger.RECONNECT,
            pending_count=250,
            queue_threshold=100,
            seconds_since_last_sync=3600,
            sync_interval_seconds=300,
        )
        is False
    )
    scheduler.mark_finished("dev-1", now=100.0)
    assert scheduler.is_in_flight("dev-1") is False


def test_lock_released_even_if_sync_raises():
    """Motor hata verse bile in_flight kilidi kaldırılır (kilitli kalmama).

    Hata çağırana yeniden yükseltilir (Kural 8 — sessizce yutulmaz); ama
    `finally` sayesinde cihaz `in_flight` olarak kilitli kalmaz.
    """
    scheduler = SyncScheduler(min_interval_seconds=0)

    def _boom():
        raise RuntimeError("network down")

    with pytest.raises(RuntimeError, match="network down"):
        scheduler.maybe_sync(
            "dev-1",
            trigger=SyncTrigger.RECONNECT,
            run_sync=_boom,
            pending_count=10,
            queue_threshold=1,
            sync_interval_seconds=300,
        )
    # Kilit kaldırıldı -> cihaz bir sonraki tetikleyicide çalışabilir.
    assert scheduler.is_in_flight("dev-1") is False


# ===== SyncScheduler: debounce (§10.1 "sürekli başlatmasına izin verme") =====


def test_debounce_defers_repeated_trigger_within_min_interval():
    scheduler = SyncScheduler(min_interval_seconds=60)
    # İlk sync t=0'da.
    scheduler.mark_started("dev-1")
    scheduler.mark_finished("dev-1", now=0.0)
    # t=30'da tekrar reconnect -> min interval dolmadı -> ertele.
    assert (
        scheduler.admit(
            "dev-1",
            SyncTrigger.RECONNECT,
            pending_count=250,
            queue_threshold=100,
            seconds_since_last_sync=30,
            sync_interval_seconds=300,
            now=30.0,
        )
        is False
    )
    # t=60'da -> debounce doldu, koşul sağlanıyor -> kabul.
    assert (
        scheduler.admit(
            "dev-1",
            SyncTrigger.RECONNECT,
            pending_count=250,
            queue_threshold=100,
            seconds_since_last_sync=60,
            sync_interval_seconds=300,
            now=60.0,
        )
        is True
    )


def test_critical_bypasses_debounce():
    """Kritik tetikleyici debounce'u aşar (§12 öncelik)."""
    scheduler = SyncScheduler(min_interval_seconds=60)
    scheduler.mark_started("dev-1")
    scheduler.mark_finished("dev-1", now=0.0)
    # t=1'de kritik -> min interval dolmadı ama yine de kabul.
    assert (
        scheduler.admit(
            "dev-1",
            SyncTrigger.CRITICAL,
            pending_count=1,
            queue_threshold=100,
            seconds_since_last_sync=1,
            sync_interval_seconds=300,
            now=1.0,
        )
        is True
    )


def test_devices_are_isolated():
    """Bir cihazın in_flight durumu diğerini etkilemez."""
    scheduler = SyncScheduler(min_interval_seconds=0)
    scheduler.mark_started("dev-1")
    assert (
        scheduler.admit(
            "dev-2",
            SyncTrigger.RECONNECT,
            pending_count=250,
            queue_threshold=100,
            seconds_since_last_sync=3600,
            sync_interval_seconds=300,
        )
        is True
    )
