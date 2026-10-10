"""TOPRAK - Uydu (satellite) adaptörü.

Uydı modemler genellikle küçük mesaj kapasitesi (SMS benzeri)
ve yüksek gecikme sahiptir. Kritik alarmlar ve kısa mesajlar için
kullanılır; büyük veri kümeleri için uygun değildir.

Gerçek donanım yokken testlerde sadece açıkça işaretlenmiş
mock kullanılmalıdır (§21).

Not: Bu klasörde bulunan uydu adaptörü, uydu komutlarını çalıştırmayan
firmware hücresel modemlerinde sahte (fake) başarı dörmemelidir.
"""

from __future__ import annotations

import logging
from typing import Any
from typing import Dict

from app.communication.connection_interface import ConnectionInterface
from app.communication.connection_interface import SendResult
from app.iot.models import ConnectionState

logger = logging.getLogger(__name__)


class SatelliteAdapter(ConnectionInterface):
    """Uydu adaptörü."""

    MAX_SHORT_MESSAGE = 128  # Uydu modemlerin genellikle kısıtlı kısa mesaj kapasitesi

    def __init__(self, satellite_name: str | None = None):
        self.satellite_name = satellite_name
        self._state = ConnectionState.DISCONNECTED
        self._available = False

    def is_available(self) -> bool:
        # Gerçek uydu modemde kablo/ant bağlantısı ve sinyal gücü kontrol edilir.
        # Desteklenmeyen bir donanıma sahipse False döndür.
        return self._available

    def get_connection_state(self) -> ConnectionState:
        return self._state

    def send(self, data: bytes, timeout: float) -> SendResult:
        if not self.is_available():
            return SendResult.NO_DESTINATION
        # Gerçek uygulama: uydu baseband'a kısaltılmış paket gönderilir.
        # Frekans, çıkış gücü vb. hedef ülke mevzuatına uygun olmalı (§3.2).
        logger.debug(
            "Satellite: sent %d bytes (mock, max %d)",
            len(data),
            self.MAX_SHORT_MESSAGE,
        )
        return SendResult.SUCCESS

    def request_ack(self, message_id: str, timeout: float) -> bool:
        # Uydu modemlerinde ACK mekanizması modül bağımlı.
        # Saf UMTS/CDMA modemlerde desteklenir; diğer durumlarda False.
        return False

    def get_capabilities(self) -> Dict[str, Any]:
        return {
            "max_payload": self.MAX_SHORT_MESSAGE,
            "supports_ack": False,
            "uses_tls": False,
            "method": "satellite",
        }
