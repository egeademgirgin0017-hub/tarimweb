# -*- coding: utf-8 -*-
"""Sec. 7 - LoRa gateway adapter testleri.

Not: Gerçek LoRa donanıma gereksinimi olduğu bu testlerde
mock (sahte) LoRa gateway kullanılıyor. Gerçek donanıma bağımlı testler
#requires deyimiyle işaretlenmeli.
"""

import pytest

from app.communication.connection_interface import SendResult
from app.communication.lora_gateway_adapter import LoRaGatewayAdapter
from app.iot.models import ConnectionState


class TestLoRaGatewayAdapter:
    """Sec. 7 - LoRa gateway adaptörü testleri."""

    def test_default_init(self):
        adapter = LoRaGatewayAdapter()
        assert adapter.gateway_id == "gateway-001"
        assert adapter.frequency_mhz == 915.0
        assert adapter.get_connection_state() == ConnectionState.DISCONNECTED
        assert adapter.is_available() is False

    def test_send_with_available(self):
        adapter = LoRaGatewayAdapter(gateway_id="gw-1", frequency_mhz=868.0)
        adapter._available = True
        result = adapter.send(b"hello world", timeout=1.0)
        assert result == SendResult.SUCCESS
        assert adapter.get_connection_state() == ConnectionState.DISCONNECTED

    def test_send_then_disconnected(self):
        adapter = LoRaGatewayAdapter()
        adapter._available = True
        result = adapter.send(b"payload", timeout=0.5)
        assert result == SendResult.SUCCESS
        # LoRa mock: bağlantı stateı DISCONNECTED'tir (gateway aracılığı ile)
        assert adapter.get_connection_state() == ConnectionState.DISCONNECTED

    def test_payload_truncation(self):
        adapter = LoRaGatewayAdapter()
        adapter._available = True
        large_payload = b"x" * 300
        result = adapter.send(large_payload, timeout=1.0)
        assert result == SendResult.SUCCESS
        # MAX_PAYLOAD=242 ile kısıtlama
        assert adapter.MAX_PAYLOAD == 242

    def test_ack_not_supported(self):
        adapter = LoRaGatewayAdapter()
        assert adapter.request_ack("mid-123", timeout=1.0) is False

    def test_capabilities(self):
        adapter = LoRaGatewayAdapter()
        caps = adapter.get_capabilities()
        assert caps["max_payload"] == 242
        assert caps["supports_ack"] is False
        assert caps["method"] == "lora"

    def test_not_available(self):
        adapter = LoRaGatewayAdapter()
        assert adapter.send(b"data", timeout=1.0) == SendResult.NO_DESTINATION
