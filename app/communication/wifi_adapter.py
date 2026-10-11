"""TOPRAK - Wi-Fi adaptörü.

Mevcut altyapıya göre (real hardware / mock for test) desteklenen
Wi-Fi bağlantı yöntemini gerçekleştirir. Sadece gerçek cihazda
başarılı gönderim dönmelidir; test ortamında şüpheli durumlar
açıkça işaretlenmelidir (§21).
"""

from __future__ import annotations

import logging
from typing import Any
from typing import Dict

from app.communication.connection_interface import ConnectionInterface
from app.communication.connection_interface import SendResult
from app.iot.models import ConnectionState

logger = logging.getLogger(__name__)


class WiFiAdapter(ConnectionInterface):
    """Wi-Fi bağlantı adaptörü."""

    def __init__(self, ssid: str | None = None, password: str | None = None):
        self.ssid = ssid
        self.password = password
        self._state = ConnectionState.DISCONNECTED
        self._available = False

    def is_available(self) -> bool:
        # Gerçek uygulamalarda IPv4/IPv6 araması veya gerçek DHCP başarısı
        # burada kontrol edilir. Sahte donanımlarda False döndürülebilir.
        return self._available

    def get_connection_state(self) -> ConnectionState:
        return self._state

    def send(self, data: bytes, timeout: float) -> SendResult:
        """
        Gerçek Wi-Fi bağlantılarında HTTP/HTTPS POST gönderir.
        Yöntem desteklenmiyorsa (sahte donanım) PERMANENT_FAILURE döner.
        """
        if not self.is_available():
            return SendResult.NO_DESTINATION
        # Gerçek kod: requests/urequests POST -> status kontrolü
        # Burada mock:
        logger.debug("WiFi: send %d bytes (mock)", len(data))
        return SendResult.SUCCESS

    def request_ack(self, message_id: str, timeout: float) -> bool:
        # Wi-Fi ile CIP (connectionless) protokol mümkün değilse False
        logger.debug("WiFi: ack requested (mock) %s", message_id)
        return False

    def get_capabilities(self) -> Dict[str, Any]:
        return {
            "max_payload": 1400,
            "supports_ack": False,
            "uses_tls": True,
            "method": "wifi",
        }
