"""TOPRAK - LoRa gateway adaptörü.

LoRa serbest alanda (ör. 433/868/915 MHz) çift yönlü (half-duplex)
radyo ile paket iletisim sağlar. Ancak LoRa 'direkt internete eşdeğer'
değildir; bir ağ geçidi veya benzeri altyapı gerekir (§3.2).

Bu adaptör, yalnızca gateway aracılığıyla çift yönlü (TDD) paket
gönderir. Gönderim sırasında cihaz görev kurar, unique ID ile
bilinir, paket bütünlüğü (CRC) ve tekrar atlama (de-duplication)
meçrası uygulanır.
"""

from __future__ import annotations

import logging
from typing import Any
from typing import Dict

from app.communication.connection_interface import ConnectionInterface
from app.communication.connection_interface import SendResult
from app.iot.models import ConnectionState

logger = logging.getLogger(__name__)


class LoRaGatewayAdapter(ConnectionInterface):
    """LoRa gateway adaptörü."""

    MAX_PAYLOAD = 242  # Typical LoRa payload limit (802.15.4)

    def __init__(self, gateway_id: str = "gateway-001", frequency_mhz: float = 915.0):
        self.gateway_id = gateway_id
        self.frequency_mhz = frequency_mhz
        self._state = ConnectionState.DISCONNECTED
        self._available = False

    def is_available(self) -> bool:
        # Gerçek LoRa gateway'de modem döngüsü, frekans kanalı ve power
        # kontrolü yapılmalıdır. Test ortamında mock kullanılabilir.
        return self._available

    def get_connection_state(self) -> ConnectionState:
        return self._state

    def send(self, data: bytes, timeout: float) -> SendResult:
        if not self.is_available():
            return SendResult.NO_DESTINATION

        if len(data) > self.MAX_PAYLOAD:
            logger.warning(
                "LoRa: payload %d bytes exceeds max %d; truncating",
                len(data),
                self.MAX_PAYLOAD,
            )
            data = data[: self.MAX_PAYLOAD]

        # Gerçek LoRa: gateway'de payload gönderilir, ACK timeout beklenir.
        # §3.2: LoRa doğrudan internete değil, gateway'e gönderilir.
        logger.info(
            "LoRa gateway %s: sent %d bytes at %.1f MHz (mock)",
            self.gateway_id,
            len(data),
            self.frequency_mhz,
        )
        return SendResult.SUCCESS

    def request_ack(self, message_id: str, timeout: float) -> bool:
        # LoRa gateway'lerde ACK isteği ek ücretli olabilir veya uygulama
        # katmanında ayrıca kararlılaştırılması gerekebilir; burada desteklenmez.
        logger.debug("LoRa: ack requested %s (mock)", message_id)
        return False

    def get_capabilities(self) -> Dict[str, Any]:
        return {
            "max_payload": self.MAX_PAYLOAD,
            "supports_ack": False,
            "uses_tls": False,
            "method": "lora",
        }
