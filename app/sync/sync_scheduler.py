# -*- coding: utf-8 -*-
"""TOPRAK - Otomatik senkronizasyon tetikleyici (app/sync/sync_scheduler.py).

Şartname §10.1: senkronizasyon **ne zaman** başlamalı? Bu modül o kararı ve
iki korumayı somutlaştırır; kuyruk→sunucu aktarımının kendisini yapan motoru
(`app/sync/sync_engine.py` veya `app/iot/comms_manager.py::SyncManager`) ise
bir **callable** olarak alır — motoru bilmez, yalnızca zamanlamayı yönetir
(Single Responsibility; §16 "her dosyanın gerçek bir sorumluluğu olmalı").

Tetikleyiciler (§10.1):
    FIRST_CONNECT    cihaz ilk kez sunucuya bağladı
    RECONNECT        bağlantı kesildikten sonra yeniden kuruldu (Senaryo C)
    QUEUE_THRESHOLD  kuyrukta yeterli miktarda veri birikti
    INTERVAL         yapılandırılmış zamanlayıcı aralığı doldu
    CRITICAL         kritik bir mesaj oluşturuldu (öncelikli; debounce'u aşar)
    RETRY_DUE        önceki sync başarısız, yeniden deneme zamanı geldi

Ayrıca **Senaryo H** (§10 cihaz yeniden başlar): yeniden başlatma sonrası
ilk senkronizasyondan önce `IN_FLIGHT` (gönderim ortasında kesilmiş)
mesajlar `restart_recovery_queue.recover_in_flight(1)` ile `RETRY_WAIT`'e
alınır; böylece kuyrukta takılı kalmaz, yeniden gönderilebilir (§8.2/§9).

İki zorunlu koruma (§10.1):
    * **Debounce** — "her tetikleyicinin sürekli yeni senkronizasyon başlatmasına
      izin verme": aynı cihazda `min_interval_seconds` içinde yinelenen tetikleme
      reddedilir. `CRITICAL` öncelikli olduğundan muaftır.
    * **Çakışma kilidi** — "aynı kuyruk üzerinde birden fazla senkronizasyonun
      çakışmasını önle": bir cihazda sync sürerken (`in_flight`) yeni tetikleme
      kabul edilmez.

Bu karar mantığı **saftır** (`evaluate_trigger`) ve durumsal kısıtlar
(`SyncScheduler`) test edilebilir; gerçek donanım/ağ gerektirmez (Kural 13/15).
"""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass
from enum import Enum
from typing import Any
from typing import Callable
from typing import Dict
from typing import Optional

from pymongo.errors import PyMongoError

logger = logging.getLogger(__name__)


class SyncTrigger(str, Enum):
    """§10.1 otomatik senkronizasyon tetikleyici nedenleri."""

    FIRST_CONNECT = "first_connect"
    RECONNECT = "reconnect"
    QUEUE_THRESHOLD = "queue_threshold"
    INTERVAL = "interval"
    CRITICAL = "critical"
    RETRY_DUE = "retry_due"


def evaluate_trigger(
    trigger: SyncTrigger,
    *,
    pending_count: int,
    queue_threshold: int,
    seconds_since_last_sync: Optional[float],
    sync_interval_seconds: float,
    last_sync_failed: bool = False,
    retry_delay_seconds: float = 0.0,
) -> bool:
    """Verilen tetikleyici koşulu **şu an** sağlanıyor mu? (saf — IO yok).

    Girdiler:
        pending_count: kuyrukta bekleyen mesaj sayısı.
        queue_threshold: `QUEUE_THRESHOLD` için eşik (§10.1 "yeterli miktarda").
        seconds_since_last_sync: son başarılı/yapılan sync'ten bu yana geçen
            saniye; hiç sync yapılmadıysa `None`.
        sync_interval_seconds: `INTERVAL` için zamanlayıcı aralığı (§19).
        last_sync_failed: önceki sync başarısız oldu mu (RETRY_DUE için).
        retry_delay_seconds: `RETRY_DUE` için beklenecek gecikme (§11).

    Returns:
        Koşul sağlanıyorsa True. Bilinmeyen tetikleyici güvenli tarafta False.
    """
    if trigger == SyncTrigger.FIRST_CONNECT:
        return seconds_since_last_sync is None

    if trigger == SyncTrigger.RECONNECT:
        # Bağlantı geri geldi; kuyrukta birikmiş veri varsa senkronize et
        # (Senaryo C — yüzlerce mesajın kontrollü boşaltılması).
        return pending_count > 0

    if trigger == SyncTrigger.QUEUE_THRESHOLD:
        return pending_count >= queue_threshold

    if trigger == SyncTrigger.INTERVAL:
        if seconds_since_last_sync is None:
            return True
        return seconds_since_last_sync >= sync_interval_seconds

    if trigger == SyncTrigger.CRITICAL:
        # Kritik mesaj önceliklidir (§12); diğer eşiklerden bağımsız tetikler.
        return True

    if trigger == SyncTrigger.RETRY_DUE:
        if not last_sync_failed:
            return False
        if seconds_since_last_sync is None:
            return True
        return seconds_since_last_sync >= retry_delay_seconds

    return False


@dataclass
class _DeviceSyncState:
    """Bir cihazın zamanlama durumu (bellekte; yeniden başlatmada sıfırlanır).

    Not: Kalıcı kuyruk `db.local_buffer`'dadır; bu durum yalnızca *ne zaman
    tetikleneceğini* yöneten geçici bir kontrol durumudur — veri taşımaz.
    """

    in_flight: bool = False
    last_sync_monotonic: Optional[float] = None


class SyncScheduler:
    """§10.1 otomatik senkronizasyon tetikleyici + çakışma/debounce koruması.

    Kullanım:
        scheduler = SyncScheduler(min_interval_seconds=60)
        scheduler.maybe_sync(
            "dev-1",
            trigger=SyncTrigger.RECONNECT,
            run_sync=lambda: SyncManager.run_sync_batch(...),
            pending_count=250,
            queue_threshold=100,
            sync_interval_seconds=300,
        )

    `maybe_sync`, motoru (callable) yalnızca koşullar uygunken çalıştırır ve
    çalışma boyunca cihazı `in_flight` işaretleyerek eşzamanlı sync'i engeller.
    """

    def __init__(
        self,
        *,
        min_interval_seconds: float = 0.0,
        restart_recovery_queue: Optional[Any] = None,
    ) -> None:
        # Debounce: aynı cihazda bu süre içinde tekrarlanan tetikleme reddedilir.
        self.min_interval_seconds = min_interval_seconds
        self._states: Dict[str, _DeviceSyncState] = {}
        # Çakışma kilidi: _states sözlüğüne eşzamanlı erişimi koru (Senaryo L).
        self._lock = threading.Lock()
        # Senaryo H — yeniden başlatma kurtarması: `recover_in_flight(max_attempts)`
        # çağıran bir kuyruk (ör. `LocalQueueStore`); verilmezse kurtarma atlanır.
        self._restart_recovery_queue = restart_recovery_queue
        self._recovery_done = False

    def recover_stuck_entries(self, *, max_attempts: int = 1) -> int:
        """Senaryo H — yeniden başlatmada takılı `IN_FLIGHT` mesajları kurtarır.

        Gönderim ortasında kesilen (ör. cihaz yeniden başlayan) mesajlar
        `IN_FLIGHT` durumunda takılı kalır; bu çağrı onları yeniden denenebilir
        (`RETRY_WAIT`) hâle getirir (§8.2). Kuyruk verilmediyse hiçbir şey yapmaz.

        Returns:
            Kurtarılan (yeniden kuyruğa alınan) mesaj sayısı; hata/kurulum
            yokluğunda 0. Kuyruk hata verse bile senkronizasyon başlatma
            **engellenmez** (kurtarma iyileştiricidir, yolun sahibi değildir).
        """
        queue = self._restart_recovery_queue
        if queue is None or self._recovery_done:
            return 0
        try:
            recovered = int(queue.recover_in_flight(max_attempts) or 0)
        except (PyMongoError, AttributeError, TypeError, ValueError) as exc:
            # Dar yakalama (proje kuralı: app/ ağacında broad handler yok).
            # Bu hatalar kurtarmanın kendisine ait; kurtarma asla sync'i bloklamaz.
            logger.warning("Senaryo H restart recovery failed: %s", exc)
            return 0
        self._recovery_done = True
        if recovered:
            logger.info(
                "Senaryo H: requeued %d stuck IN_FLIGHT message(s) "
                "after restart (max_attempts=%d)",
                recovered,
                max_attempts,
            )
        return recovered

    def _state(self, device_id: str) -> _DeviceSyncState:
        return self._states.setdefault(device_id, _DeviceSyncState())

    def is_in_flight(self, device_id: str) -> bool:
        """Cihazda şu anda bir senkronizasyon sürüyor mu? (çakışma kontrolü)."""
        with self._lock:
            return self._state(device_id).in_flight

    def mark_started(self, device_id: str) -> None:
        """Cihazı in_flight işaretle (çağıran motoru başlatmadan hemen önce)."""
        with self._lock:
            self._state(device_id).in_flight = True

    def mark_finished(self, device_id: str, *, now: Optional[float] = None) -> None:
        """Cihazın in_flight kilidini kaldır ve son sync zamanını işle."""
        with self._lock:
            state = self._state(device_id)
            state.in_flight = False
            if now is not None:
                state.last_sync_monotonic = now

    def admit(
        self,
        device_id: str,
        trigger: SyncTrigger,
        *,
        pending_count: int,
        queue_threshold: int,
        seconds_since_last_sync: Optional[float],
        sync_interval_seconds: float,
        last_sync_failed: bool = False,
        retry_delay_seconds: float = 0.0,
        now: Optional[float] = None,
    ) -> bool:
        """Tetikleme kabul edilmeli mi? (çakışma + debounce + koşul).

        `now` monotonic süre (test edilebilirlik için enjekte edilir); verilmezse
        `last_sync_monotonic` ile karşılaştırma yapılmaz. `CRITICAL` dışındaki
        tetikleyiciler `min_interval_seconds` debounce'una tabidir.
        """
        with self._lock:
            state = self._state(device_id)
            # 1) Çakışma kilidi: aynı kuyrukta eşzamanlı sync yasak (§10.1).
            if state.in_flight:
                logger.debug(
                    "Device %s: sync in flight, trigger %s deferred",
                    device_id,
                    trigger.value,
                )
                return False

            # 2) Debounce: sürekli tekrarlanan tetiklemeyi engelle (§10.1).
            #    Kritik tetikleyici önceliklidir, muaftır (§12).
            if trigger != SyncTrigger.CRITICAL and now is not None:
                last = state.last_sync_monotonic
                if last is not None and (now - last) < self.min_interval_seconds:
                    logger.debug(
                        "Device %s: within min interval, trigger %s deferred",
                        device_id,
                        trigger.value,
                    )
                    return False

            # 3) Tetikleyici koşulu gerçekten sağlanıyor mu? (saf)
            return evaluate_trigger(
                trigger,
                pending_count=pending_count,
                queue_threshold=queue_threshold,
                seconds_since_last_sync=seconds_since_last_sync,
                sync_interval_seconds=sync_interval_seconds,
                last_sync_failed=last_sync_failed,
                retry_delay_seconds=retry_delay_seconds,
            )

    def maybe_sync(
        self,
        device_id: str,
        *,
        trigger: SyncTrigger,
        run_sync: Callable[[], Dict[str, Any]],
        pending_count: int,
        queue_threshold: int,
        sync_interval_seconds: float,
        seconds_since_last_sync: Optional[float] = None,
        last_sync_failed: bool = False,
        retry_delay_seconds: float = 0.0,
        now: Optional[float] = None,
    ) -> Dict[str, Any]:
        """Koşullar uygunsa `run_sync()` çağırır; değilse atlar.

        Returns:
            {"status": "synced", ...}            motor çalıştırıldı.
            {"status": "skipped", "reason": ...} koşullar uygun değil.

        Motorun sonucu (ör. `run_sync_batch` özeti) `result` alanına taşınır.
        Çakışma/debounce ile reddedilirse hiçbir şey çalıştırılmaz (§10.1).
        """
        # Senaryo H — yeniden başlatmadan sonra ilk sync denemesinden önce
        # takılı IN_FLIGHT mesajları kurtar (kuyruk verilmişse, bir kez).
        self.recover_stuck_entries()

        if not self.admit(
            device_id,
            trigger,
            pending_count=pending_count,
            queue_threshold=queue_threshold,
            seconds_since_last_sync=seconds_since_last_sync,
            sync_interval_seconds=sync_interval_seconds,
            last_sync_failed=last_sync_failed,
            retry_delay_seconds=retry_delay_seconds,
            now=now,
        ):
            return {
                "status": "skipped",
                "device_id": device_id,
                "trigger": trigger.value,
            }

        self.mark_started(device_id)
        try:
            result = run_sync()
        finally:
            # Hata olsa da kilidi mutlaka kaldır; aksi hâlde cihaz kilitli kalır.
            self.mark_finished(device_id, now=now)
        return {
            "status": "synced",
            "device_id": device_id,
            "trigger": trigger.value,
            "result": result,
        }
