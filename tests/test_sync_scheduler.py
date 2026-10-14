# -*- coding: utf-8 -*-
"""TOPRAK — Otomatik senkronizasyon tetikleyici birim testleri (şartname §10.1, §11, §12).

`app/sync/sync_scheduler.py` iki parçadan oluşur:
    * `evaluate_trigger` — saf karar mantığı (IO yok, donanım yok).
    * `SyncScheduler`     — durumsal korumalar: çakışma kilidi (in_flight),
      debounce penceresi (`min_interval_seconds`) ve Senaryo H restart
      kurtarması (`recover_in_flight`).

Motor (kuyruk→sunucu aktarımı) bir **callable** olarak enjekte edilir; testlerde
sahte bir db ya da basit yardımcı sınıflar kullanılır — gerçek MongoDB/ağ
gerektirmez (Kural 13/15).
"""

import pytest

from app.sync.sync_scheduler import SyncScheduler
from app.sync.sync_scheduler import SyncTrigger
from app.sync.sync_scheduler import evaluate_trigger

# ===== evaluate_trigger: saf koşul mantığı (altı tetikleyici) =====


def test_first_connect_only_when_never_synced():
    """FIRST_CONNECT: hiç sync yapılmadıysa (None) tetikler; değilse tetiklemez."""
    assert evaluate_trigger(
        SyncTrigger.FIRST_CONNECT,
        pending_count=0,
        queue_threshold=10,
        seconds_since_last_sync=None,
        sync_interval_seconds=300.0,
    )
    assert not evaluate_trigger(
        SyncTrigger.FIRST_CONNECT,
        pending_count=0,
        queue_threshold=10,
        seconds_since_last_sync=5.0,
        sync_interval_seconds=300.0,
    )


def test_reconnect_requires_pending_data():
    """RECONNECT: bağlantı geldi ama kuyruk boşsa sync'e gerek yok (Senaryo C)."""
    assert evaluate_trigger(
        SyncTrigger.RECONNECT,
        pending_count=1,
        queue_threshold=10,
        seconds_since_last_sync=0.0,
        sync_interval_seconds=300.0,
    )
    assert not evaluate_trigger(
        SyncTrigger.RECONNECT,
        pending_count=0,
        queue_threshold=10,
        seconds_since_last_sync=0.0,
        sync_interval_seconds=300.0,
    )


def test_queue_threshold_boundary():
    """QUEUE_THRESHOLD: eşik değerine eşitse tetikler (>=), altında tetiklemez."""
    assert evaluate_trigger(
        SyncTrigger.QUEUE_THRESHOLD,
        pending_count=100,
        queue_threshold=100,
        seconds_since_last_sync=0.0,
        sync_interval_seconds=300.0,
    )
    assert not evaluate_trigger(
        SyncTrigger.QUEUE_THRESHOLD,
        pending_count=99,
        queue_threshold=100,
        seconds_since_last_sync=0.0,
        sync_interval_seconds=300.0,
    )


def test_interval_fires_when_elapsed():
    """INTERVAL: hiç sync yoksa tetikler; aralık dolduysa tetikler, dolmadıysa tetiklemez."""
    assert evaluate_trigger(
        SyncTrigger.INTERVAL,
        pending_count=0,
        queue_threshold=10,
        seconds_since_last_sync=None,
        sync_interval_seconds=300.0,
    )
    assert evaluate_trigger(
        SyncTrigger.INTERVAL,
        pending_count=0,
        queue_threshold=10,
        seconds_since_last_sync=301.0,
        sync_interval_seconds=300.0,
    )
    assert not evaluate_trigger(
        SyncTrigger.INTERVAL,
        pending_count=0,
        queue_threshold=10,
        seconds_since_last_sync=120.0,
        sync_interval_seconds=300.0,
    )


def test_critical_always_fires():
    """CRITICAL: kritik mesaj diğer tüm koşullardan bağımsız tetikler (§12)."""
    assert evaluate_trigger(
        SyncTrigger.CRITICAL,
        pending_count=0,
        queue_threshold=100,
        seconds_since_last_sync=0.0,
        sync_interval_seconds=10_000.0,
    )


def test_retry_due_requires_failure_and_delay():
    """RETRY_DUE: önceki sync başarılıysa hiç tetiklenmez; başarısızsa gecikme
    dolduğunda tetikler, dolmadıysa tetiklemez (§11)."""
    # Önceki sync başarılı → asla retry yok.
    assert not evaluate_trigger(
        SyncTrigger.RETRY_DUE,
        pending_count=5,
        queue_threshold=10,
        seconds_since_last_sync=999.0,
        sync_interval_seconds=300.0,
        last_sync_failed=False,
        retry_delay_seconds=30.0,
    )
    # Başarısız + hiç sync zamanı yok → hemen dene.
    assert evaluate_trigger(
        SyncTrigger.RETRY_DUE,
        pending_count=5,
        queue_threshold=10,
        seconds_since_last_sync=None,
        sync_interval_seconds=300.0,
        last_sync_failed=True,
        retry_delay_seconds=30.0,
    )
    # Başarısız + gecikme doldu → dene.
    assert evaluate_trigger(
        SyncTrigger.RETRY_DUE,
        pending_count=5,
        queue_threshold=10,
        seconds_since_last_sync=31.0,
        sync_interval_seconds=300.0,
        last_sync_failed=True,
        retry_delay_seconds=30.0,
    )
    # Başarısız + gecikme dolmadı → bekle.
    assert not evaluate_trigger(
        SyncTrigger.RETRY_DUE,
        pending_count=5,
        queue_threshold=10,
        seconds_since_last_sync=10.0,
        sync_interval_seconds=300.0,
        last_sync_failed=True,
        retry_delay_seconds=30.0,
    )


def test_unknown_trigger_is_safe_false():
    """Bilinmeyen tetikleyici güvenli tarafta False döner (saf fonksiyon)."""
    assert not evaluate_trigger(
        None,
        pending_count=999,
        queue_threshold=1,
        seconds_since_last_sync=None,
        sync_interval_seconds=0.0,
    )


# ===== SyncScheduler.maybe_sync: motor yalnızca koşul uygunsa çalışır =====


def _sync_call(pending_count, queue_threshold, **kwargs):
    """`maybe_sync` için yaygın çağrı parametrelerini hazırlar (RECONNECT)."""
    params = dict(
        trigger=SyncTrigger.RECONNECT,
        run_sync=lambda: {"ok": True},
        pending_count=pending_count,
        queue_threshold=queue_threshold,
        sync_interval_seconds=300.0,
    )
    params.update(kwargs)
    return params


def test_maybe_sync_runs_engine_when_admitted():
    """Koşullar uygunsa motor çalışır; sonuç 'synced' olarak taşınır."""
    scheduler = SyncScheduler()
    result = scheduler.maybe_sync("dev-1", **_sync_call(50, 10))

    assert result["status"] == "synced"
    assert result["device_id"] == "dev-1"
    assert result["trigger"] == "reconnect"
    assert result["result"] == {"ok": True}


def test_maybe_sync_skips_when_condition_not_met():
    """Koşullar uygunsa (kuyruk boş) motor hiç çalışmaz; 'skipped' döner."""
    scheduler = SyncScheduler()
    calls = []

    result = scheduler.maybe_sync(
        "dev-1",
        trigger=SyncTrigger.RECONNECT,
        run_sync=lambda: calls.append(1) or {"ok": True},
        pending_count=0,
        queue_threshold=10,
        sync_interval_seconds=300.0,
    )

    assert result["status"] == "skipped"
    assert result["device_id"] == "dev-1"
    assert result["trigger"] == "reconnect"
    assert calls == []  # motor hiç çağrılmadı.


def test_maybe_sync_carries_engine_result():
    """Motorun özeti (ör. gönderilen mesaj sayısı) sonuca taşınır."""
    scheduler = SyncScheduler()
    result = scheduler.maybe_sync(
        "dev-1",
        trigger=SyncTrigger.CRITICAL,
        run_sync=lambda: {"sent": 7, "failed": 0},
        pending_count=0,
        queue_threshold=10,
        sync_interval_seconds=300.0,
    )
    assert result["status"] == "synced"
    assert result["result"] == {"sent": 7, "failed": 0}


# ===== Çakışma kilidi: aynı kuyrukta eşzamanlı sync yasak (§10.1) =====


def test_in_flight_lock_blocks_concurrent_trigger():
    """Sync sürerken (in_flight) aynı cihazdaki yeni tetikleme reddedilir."""
    scheduler = SyncScheduler(min_interval_seconds=0.0)
    admitted_during_flight = {}

    def run_sync():
        # Motor çalışırken başka bir tetikleyici (hatta CRITICAL) kabul edilmemeli.
        admitted_during_flight["critical"] = scheduler.admit(
            "dev-1",
            SyncTrigger.CRITICAL,
            pending_count=1,
            queue_threshold=1,
            seconds_since_last_sync=None,
            sync_interval_seconds=0.0,
        )
        return {"ok": True}

    outer = scheduler.maybe_sync("dev-1", **_sync_call(50, 10, run_sync=run_sync))

    assert outer["status"] == "synced"
    assert admitted_during_flight["critical"] is False


def test_lock_released_after_sync():
    """Sync bitince in_flight kilidi kalkar; başka cihaz etkilenmez."""
    scheduler = SyncScheduler(min_interval_seconds=0.0)
    scheduler.maybe_sync("dev-1", **_sync_call(50, 10))
    assert scheduler.is_in_flight("dev-1") is False
    assert scheduler.is_in_flight("dev-2") is False


def test_mark_started_and_finished_manage_lock():
    """mark_started/mark_finished kilidi doğru yönetir (motor eliyle kullanım)."""
    scheduler = SyncScheduler()
    scheduler.mark_started("dev-1")
    assert scheduler.is_in_flight("dev-1") is True
    scheduler.mark_finished("dev-1")
    assert scheduler.is_in_flight("dev-1") is False


def test_maybe_sync_releases_lock_on_engine_error():
    """Motor hata verse bile kilit `finally` ile kalkar — cihaz kilitli kalmaz."""
    scheduler = SyncScheduler()

    def boom():
        raise RuntimeError("network down")

    with pytest.raises(RuntimeError):
        scheduler.maybe_sync(
            "dev-1",
            trigger=SyncTrigger.CRITICAL,
            run_sync=boom,
            pending_count=0,
            queue_threshold=10,
            sync_interval_seconds=300.0,
        )
    assert scheduler.is_in_flight("dev-1") is False


def test_devices_have_independent_state():
    """Cihazların kilit/durumları birbirinden bağımsızdır (çok cihazlı kullanım)."""
    scheduler = SyncScheduler(min_interval_seconds=60)
    scheduler.mark_started("dev-1")
    assert scheduler.is_in_flight("dev-1") is True
    assert scheduler.is_in_flight("dev-2") is False


# ===== Debounce: min_interval_seconds içinde tekrarlanan tetikleme reddedilir =====


def test_debounce_rejects_repeat_within_window():
    """Son sync'ten `min_interval_seconds` geçmeden yinelenen tetikleme reddedilir."""
    scheduler = SyncScheduler(min_interval_seconds=60)

    first = scheduler.maybe_sync("dev-1", **_sync_call(50, 10, now=1000.0))
    assert first["status"] == "synced"

    # 10 saniye sonra (pencerede) tekrar → reddedilir, motor çalışmaz.
    early = scheduler.maybe_sync("dev-1", **_sync_call(50, 10, now=1010.0))
    assert early["status"] == "skipped"

    # 61 saniye sonra (pencere dışı) → kabul edilir.
    later = scheduler.maybe_sync("dev-1", **_sync_call(50, 10, now=1061.0))
    assert later["status"] == "synced"


def test_debounce_window_boundary():
    """Pencere sınırında tam `min_interval_seconds` geçmişse tetikleme kabul edilir."""
    scheduler = SyncScheduler(min_interval_seconds=60)
    scheduler.maybe_sync("dev-1", **_sync_call(50, 10, now=1000.0))
    boundary = scheduler.maybe_sync("dev-1", **_sync_call(50, 10, now=1060.0))
    assert boundary["status"] == "synced"


def test_critical_exempt_from_debounce():
    """CRITICAL önceliklidir: debounce penceresi içinde bile tetikler (§12)."""
    scheduler = SyncScheduler(min_interval_seconds=60)
    scheduler.maybe_sync("dev-1", **_sync_call(50, 10, now=1000.0))

    critical = scheduler.maybe_sync(
        "dev-1",
        trigger=SyncTrigger.CRITICAL,
        run_sync=lambda: {"ok": True},
        pending_count=0,
        queue_threshold=10,
        sync_interval_seconds=300.0,
        now=1005.0,
    )
    assert critical["status"] == "synced"


def test_no_now_means_no_debounce():
    """`now` verilmezse debounce karşılaştırması yapılmaz (zaman bilgisi yok)."""
    scheduler = SyncScheduler(min_interval_seconds=60)
    scheduler.maybe_sync("dev-1", **_sync_call(50, 10))
    # last_sync_monotonic None kaldığı için debounce uygulanmaz.
    second = scheduler.maybe_sync("dev-1", **_sync_call(50, 10))
    assert second["status"] == "synced"


def test_mark_finished_without_now_keeps_monotonic_none():
    """`now` verilmeden bitirilen sync debounce penceresini başlatmaz."""
    scheduler = SyncScheduler()
    scheduler.mark_started("dev-1")
    scheduler.mark_finished("dev-1")  # now=None
    # Debounce verisi yok → hemen yeni sync kabul.
    assert scheduler.admit(
        "dev-1",
        SyncTrigger.RECONNECT,
        pending_count=1,
        queue_threshold=1,
        seconds_since_last_sync=0.0,
        sync_interval_seconds=0.0,
        now=999_999.0,
    )


# ===== Senaryo H — yeniden başlatmada takılı IN_FLIGHT kurtarma =====


class _FakeRecoveryQueue:
    """`recover_in_flight(max_attempts)` çağrısını sayan sahte kuyruk."""

    def __init__(self, recovered=3):
        self.calls = []
        self.recovered = recovered

    def recover_in_flight(self, max_attempts=1):
        self.calls.append(max_attempts)
        return self.recovered


def test_recover_stuck_entries_runs_once():
    """Kurtarma yalnızca bir kez çalışır (_recovery_done); ikinci çağrı 0 döner."""
    queue = _FakeRecoveryQueue(recovered=3)
    scheduler = SyncScheduler(restart_recovery_queue=queue)

    assert scheduler.recover_stuck_entries() == 3
    assert scheduler.recover_stuck_entries() == 0
    assert queue.calls == [1]


def test_recover_stuck_entries_without_queue_is_noop():
    """Kuyruk verilmezse kurtarma hiçbir şey yapmaz (0 döner)."""
    scheduler = SyncScheduler()
    assert scheduler.recover_stuck_entries() == 0


def test_maybe_sync_triggers_restart_recovery():
    """maybe_sync, ilk sync denemesinden önce Senaryo H kurtarmasını tetikler."""
    queue = _FakeRecoveryQueue(recovered=2)
    scheduler = SyncScheduler(restart_recovery_queue=queue)

    scheduler.maybe_sync("dev-1", **_sync_call(50, 10))
    assert queue.calls == [1]


class _BrokenRecoveryQueue:
    """`recover_in_flight` hata fırlatan sahte kuyruk (dar yakalama testi)."""

    def recover_in_flight(self, max_attempts=1):
        raise ValueError("corrupt state")


def test_recover_error_does_not_block_sync():
    """Kurtarma hatası sync'i engellemez: 0 döner, motor sonrasında normal çalışır."""
    scheduler = SyncScheduler(restart_recovery_queue=_BrokenRecoveryQueue())

    assert scheduler.recover_stuck_entries() == 0

    result = scheduler.maybe_sync(
        "dev-1",
        trigger=SyncTrigger.CRITICAL,
        run_sync=lambda: {"ok": True},
        pending_count=0,
        queue_threshold=10,
        sync_interval_seconds=300.0,
    )
    assert result["status"] == "synced"
