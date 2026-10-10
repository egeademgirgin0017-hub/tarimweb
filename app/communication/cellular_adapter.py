"""TOPRAK - GSM/4G (cellular) adaptörü.

GSM/4G modem üzerinden HTTP/SMS veya MQTT ile haberleşme sağlar.

Not: Belirli bir modem yoksa, üretim düşükken gerçek donanım
sorgulaması yapılmalı, sahte başarı döndürmemelidir.
"""

from __future__ import annotations

import logging
from typing import Any
from typing import Dict

from app.communication.connection_interface import ConnectionInterface
from app.communication.connection_interface import SendResult
from app.iot.models import ConnectionState

logger = logging.getLogger(__name__)


class CellularAdapter(ConnectionInterface):
    """GSM/4G adaptörü."""

    MANUFACTURER = "unknown"
    MODEL = "unknown"

    def __init__(self, apn: str | None = None):
        self.apn = apn
        self._state = ConnectionState.DISCONNECTED
        self._available = False

    def is_available(self) -> bool:
        # Gerçek modemde Simpson/AT komutları ile kablo bağlantısı kontrol edilir.
        # Testte mock kullanılabilir.
        return self._available

    def get_connection_state(self) -> ConnectionState:
        return self._state

    def send(self, data: bytes, timeout: float) -> SendResult:
        if not self.is_available():
            return SendResult.NO_DESTINATION
        # Gerçek: HTTP POST through cellular gateway veya SMS
        logger.debug(
            "Cellular: send %d bytes (mock) to %s", len(data), self.apn or "default"
        )
        return SendResult.SUCCESS

    def request_ack(self, message_id: str, timeout: float) -> bool:
        # SMS YAPILI İŞLEMDE APN/PROTOKOL BAĞLANTISI KULLANILAMAZ.
        # Saf HTTP/HTTPS üzerinden gönderim varsayılsa, ACK request edilebilir.
        logger.debug("Cellular: ack requested (mock) %s", message_id)
        return False

    def get_capabilities(self) -> Dict[str, Any]:
        return {
            "max_payload": 1400,
            "supports_ack": False,
            "uses_tls": True,
            "method": "cellular",
        }
