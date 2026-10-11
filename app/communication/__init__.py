"""TOPRAK - İletişim modülünün paket başlatıcısı.

Arazi sensör cihazları ile merkezi sunucu arasındaki haberleşmeyi
destekleyen katmanları içerir. Tek tek modüller:

* connection_interface.py  - Bağlantı sözleşmeleri (interface)
* connection_manager.py    - Bağlantı yönetim ve yönlendirme
* wifi_adapter.py          - Wi-Fi adaptörü
* cellular_adapter.py      - GSM/4G adaptörü
* satellite_adapter.py     - Uydu adaptörü
* lora_gateway_adapter.py  - LoRa anten/araç adaptörü
* packet_protocol.py       - Paket şeması ve bütünlük kontrolü
"""

from __future__ import annotations

from app.communication.cellular_adapter import CellularAdapter
from app.communication.connection_interface import ConnectionInterface
from app.communication.connection_interface import SendResult
from app.communication.connection_manager import ConnectionManager
from app.communication.connection_manager import FailoverAttempt
from app.communication.connection_manager import FailoverResult
from app.communication.lora_gateway_adapter import LoRaGatewayAdapter
from app.communication.packet_protocol import PRIORITY_LEVELS
from app.communication.packet_protocol import SCHEMA_VERSION
from app.communication.packet_protocol import build_message
from app.communication.packet_protocol import validate_message
from app.communication.satellite_adapter import SatelliteAdapter
from app.communication.wifi_adapter import WiFiAdapter

__all__ = [
    "ConnectionInterface",
    "SendResult",
    "ConnectionManager",
    "FailoverAttempt",
    "FailoverResult",
    "WiFiAdapter",
    "CellularAdapter",
    "SatelliteAdapter",
    "LoRaGatewayAdapter",
    "build_message",
    "validate_message",
    "SCHEMA_VERSION",
    "PRIORITY_LEVELS",
]
