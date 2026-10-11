"""TOPRAK - Bağlantı yönetim ve yönlendirme.

ConnectionManager, desteklenen haberleşme yöntemleri arasında
öncelik, gecikme, kullanılabilirlik ve güvenilirlik ölçütlerine
göre uygun aktarım yolu seçer:

1. Kullanılabilir bağlantıların durumunu öğrenir.
2. Veri taşıma yeteneklerini değerlendirir.
3. Önceliğe göre aktarım yolunu seçer.
4. Başarısız girişimleri yönetir.
5. Gerektiğinde başka bir bağlantıya geçer.
6. Başarılı gönderim sonuçlarını doğrular.
7. Bağlantı değişikliklerini loglar.
8. Yeniden bağlantı sonrası senkronizasyonu başlatır.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from dataclasses import field
from typing import TYPE_CHECKING
from typing import Any
from typing import Dict
from typing import List
from typing import Optional

from pymongo.errors import PyMongoError

from app.communication.connection_interface import SendResult
from app.database import db
from app.iot.models import CommunicationMethod
from app.iot.models import ConnectionState

if TYPE_CHECKING:
    from app.communication.connection_interface import ConnectionInterface

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class FailoverAttempt:
    """Tek bir gönderim denemesinin kaydı (§4.1, otomatik geçiş izi).

    `method` denen yöntem, `result` o yöntemin `SendResult` sonucudur.
    Başarılı deneme de dahil tüm denemeler sırayla burada tutulur; böylece
    bağlantı geçişleri (Wi-Fi → GSM → uydu) sonradan izlenebilir (§4.2).
    """

    method: CommunicationMethod
    result: SendResult


@dataclass(frozen=True)
class FailoverResult:
    """`send_with_failover` çıktısı.

    * `method`: gönderimin başarılı olduğu yöntem; hiçbiri başarılı olmazsa
      `CommunicationMethod.LOCAL_STORAGE` (veri kuyruğa alınmalı — §8).
    * `result`: kullanılan yöntemin `SendResult`'ı; hiçbiri denenemediyse
      `SendResult.NO_DESTINATION`.
    * `attempts`: denenmiş tüm yöntemler ve sonuçları (geçiş kaydı).
    * `response`: gönderimi yapan adaptörün taşıdığı sunucu yanıtı
      (`results[]`, §13.1); adaptör desteklemiyorsa `None`. `None` ise
      çağıran sunucu kabulünü doğrulayamaz ve hiçbir mesajı kabul
      saymamalıdır (§10.2).
    """

    method: CommunicationMethod
    result: SendResult
    attempts: tuple[FailoverAttempt, ...] = field(default_factory=tuple)
    response: Optional[Dict[str, Any]] = None

    @property
    def succeeded(self) -> bool:
        """Gönderim başarılı oldu mu (SUCCESS)?"""
        return self.result == SendResult.SUCCESS


class ConnectionManager:
    """Bir cihazın her haberleşme yöntemini tek bir yönetici üzerinden yönetir."""

    DEFAULT_PRIORITY = [
        CommunicationMethod.WIFI,
        CommunicationMethod.GSM,
        CommunicationMethod.LORA,
        CommunicationMethod.SATELLITE,
        CommunicationMethod.LOCAL_STORAGE,
    ]

    @staticmethod
    def get_communication_priority(device_id: str) -> List[CommunicationMethod]:
        """Cihazın yapılandırılmış öncelik sırasını veritabanından alır."""
        try:
            config = db.communication_config.find_one({"device_id": device_id})
            if config:
                stored = config.get("priority_order")
                if stored:
                    return list(stored)
        except (
            PyMongoError,
            TypeError,
            ValueError,
            KeyError,
            AttributeError,
        ):
            logger.exception("communication_config okunamadı")
        return list(ConnectionManager.DEFAULT_PRIORITY)

    @staticmethod
    def select_best_method(
        device_id: str,
        available_methods: List[CommunicationMethod],
    ) -> CommunicationMethod:
        """En yüksek önceliğinde kullanılabilir yöntemi seçer."""
        priority = ConnectionManager.get_communication_priority(device_id)
        for method in priority:
            if method in available_methods:
                logger.info(
                    "Device %s: selected %s (priority order: %s)",
                    device_id,
                    method.value,
                    [m.value for m in priority],
                )
                return method
        logger.warning(
            "Device %s: no suitable method; fallback LOCAL_STORAGE",
            device_id,
        )
        return CommunicationMethod.LOCAL_STORAGE

    @staticmethod
    def select_connected_method(
        device_id: str,
        method_states: Dict[CommunicationMethod, ConnectionState],
    ) -> Optional[CommunicationMethod]:
        """Veri taşıyabilecek, gerçekten bağlı yöntemi seçer (§4.2)."""
        for method, state in method_states.items():
            if state in (ConnectionState.CONNECTED, ConnectionState.DEGRADED):
                return method
        return None

    @staticmethod
    def send_with_failover(
        device_id: str,
        adapters: Dict[CommunicationMethod, "ConnectionInterface"],
        data: bytes,
        *,
        timeout: float = 30.0,
    ) -> FailoverResult:
        """Veriyi öncelik sırasına göre dener; biri düşerse sıradakine geçer (§4.1).

        Aşama 6 "otomatik bağlantı değiştirme" (failover) mantığı. Senaryo F
        (Wi-Fi kesilir → GSM) ve Senaryo G (GSM başarısız → uydu) bu yolla
        karşılanır.

        Kurallar:
        * Yöntemler cihazın **yapılandırılmış öncelik sırasına** göre denenir
          (`get_communication_priority`). `LOCAL_STORAGE` fiziksel bir aktarım
          değildir, atlanır.
        * Bir adaptör yalnızca `is_available()` ise denenir; kapalıysa atlanır.
        * `send()` **SUCCESS** dönerse gönderim tamamdır, döngü biter.
        * `TEMPORARY_FAILURE`/`PERMANENT_FAILURE`/`NO_DESTINATION` durumunda
          sıradaki yönteme geçilir; hiçbiri başarılı olmazsa sonuç
          `LOCAL_STORAGE` + `NO_DESTINATION` olur (veri kalıcı kuyruğa
          alınmalıdır — §8, §10.3).

        Bu metot veriyi kuyruğa almaz; yalnızca hangi yöntemin gönderdiğini
        (veya hiçbirinin gönderemediğini) bildirir. Kuyruğa alma çağranın
        sorumluluğundadır (§21 — bağlantı katmanı saf muhafaza alanı).

        Args:
            device_id: cihaz kimliği (öncelik yapılandırması için).
            adapters: yöntem → adaptör eşlemesi (donanımdan bağımsız; testlerde
                sahte adaptör verilebilir — §21).
            data: gönderilecek bayt dizisi.
            timeout: her deneme için azami süre (saniye).

        Returns:
            FailoverResult: kullanılan yöntem, son sonuç ve tüm denemeler.
        """
        priority = ConnectionManager.get_communication_priority(device_id)
        attempts: list[FailoverAttempt] = []
        previous = "none"

        for method in priority:
            if method == CommunicationMethod.LOCAL_STORAGE:
                continue  # fiziksel aktarım değil; son çare aşağıda

            adapter = adapters.get(method)
            if adapter is None:
                continue
            if not adapter.is_available():
                logger.debug(
                    "Device %s: %s unavailable, skipping",
                    device_id,
                    method.value,
                )
                continue

            result = adapter.send(data, timeout)
            attempts.append(FailoverAttempt(method=method, result=result))
            ConnectionManager.log_transition(device_id, previous, method.value)
            previous = method.value

            if result == SendResult.SUCCESS:
                logger.info(
                    "Device %s: sent via %s after %d attempt(s)",
                    device_id,
                    method.value,
                    len(attempts),
                )
                return FailoverResult(
                    method=method,
                    result=result,
                    attempts=tuple(attempts),
                    # Sunucunun mesaj-bazlı kabul yanıtı (§13.1) çağırana
                    # taşınır; adaptör desteklemiyorsa None (§10.2 güvenli taraf).
                    response=adapter.get_last_response(),
                )
            logger.warning(
                "Device %s: %s failed (%s), trying next",
                device_id,
                method.value,
                result.value,
            )

        logger.warning(
            "Device %s: no connection sent the payload (%d attempt(s)); "
            "buffer locally",
            device_id,
            len(attempts),
        )
        return FailoverResult(
            method=CommunicationMethod.LOCAL_STORAGE,
            result=SendResult.NO_DESTINATION,
            attempts=tuple(attempts),
        )

    @staticmethod
    def log_transition(device_id: str, old: str, new: str) -> None:
        """Bağlantı geçişini loglar."""
        logger.info("Device %s: connection %s -> %s", device_id, old, new)
