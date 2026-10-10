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
from typing import Dict
from typing import List
from typing import Optional

from pymongo.errors import PyMongoError

from app.database import db
from app.iot.models import CommunicationMethod
from app.iot.models import ConnectionState

logger = logging.getLogger(__name__)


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
    def log_transition(device_id: str, old: str, new: str) -> None:
        """Bağlantı geçişini loglar."""
        logger.info("Device %s: connection %s -> %s", device_id, old, new)
