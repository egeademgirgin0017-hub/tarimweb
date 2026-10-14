# -*- coding: utf-8 -*-
"""CI simülasyon katmanı — fiziksel donanım olmadan Aşama 7–8 testi.

Bu modül sadece test ortamı içindir; üretim kodu içermez (§21/§23 uyumlu).
Amaç: LoRa gateway (Aşama 7) ve ESP32 cihaz (Aşama 8) için mock/uyarlanabilir
sınır katmanları sunarak, gerçek cihaz sesize bağımlı testlerin CI'da
tekrarlanmasını sağlamaktır.
"""

from __future__ import annotations

from typing import Any

from app.communication.connection_interface import SendResult


class _InMemoryIo:
    """Anahtar-değer hafıza; simülasyonel cihaz log'una ve durumuna veri tutar."""

    def __init__(self) -> None:
        self.buffer: dict[str, Any] = {}

    def set(self, key: str, value: Any) -> None:
        self.buffer[key] = value

    def get(self, key: str, default: Any = None) -> Any:
        return self.buffer.get(key, default)

    def pop(self, key: str, default: Any = None) -> Any:
        return self.buffer.pop(key, default)


class FakeLoRaGateway:
    """Mock LoRa gateway. Gerçek modem döngüsü olmadan agora/çıkış testi sağlar.

    Amacı: LoRa adapter'ının kapasite, payload, ACK/dedup davranışlarını
    CI'da test etmektir (§3.2 — LoRa gateway aracılığıyla gönderim).
    """

    def __init__(self, gateway_id: str = "gateway-mock-001", max_payload: int = 242):
        self.gateway_id = gateway_id
        self.max_payload = max_payload
        self._available = True
        self._state = "connected"
        self._log: list[dict[str, Any]] = []

    def is_available(self) -> bool:
        return self._available

    def get_connection_state(self) -> str:
        return self._state

    def send(self, data: bytes, timeout: float = 2.0) -> SendResult:
        if not self.is_available():
            return SendResult.NO_DESTINATION
        if data is None:
            data = b""
        if len(data) > self.max_payload:
            data = data[: self.max_payload]
        self._log.append(
            {
                "direction": "tx",
                "gateway_id": self.gateway_id,
                "payload_length": len(data),
                "timeout": timeout,
                "timestamp": None,
            }
        )
        return SendResult.SUCCESS

    def get_capabilities(self) -> dict[str, Any]:
        # Mock: LoRa adapter'ı ACK istemez (adapter.request_ack'la ayrıca).
        return {
            "max_payload": self.max_payload,
            "supports_ack": False,
            "uses_tls": False,
            "method": "lora",
        }

    def request_ack(self, message_id: str, timeout: float = 2.0) -> bool:
        self._log.append(
            {
                "direction": "ack-request",
                "message_id": message_id,
                "timeout": timeout,
            }
        )
        # Mock: ACK hemen döner, garanti değildir.
        return True

    def get_last_log(self, limit: int = 10) -> list[dict[str, Any]]:
        return self._log[-limit:]

    def get_log(self, limit: int = 50, tail: bool = True) -> list[dict[str, Any]]:
        entries = self._log if tail else list(reversed(self._log))
        return entries[-limit:]


class FakeDevice:
    """Mock ESP32 cihazı. Fiziksel board yoksa firmware testINI bu çatıdan
    soyutlar.

        Symulates: clock, heartbeat, OTA, command queue, logging.
    """

    def __init__(self, device_id: str) -> None:
        self.device_id = device_id
        self._io = _InMemoryIo()
        self._log: list[dict[str, Any]] = []
        self._last_heartbeat = None
        self._commands: list[dict[str, Any]] = []
        self.clock_reliability = "ntp"

    def now(self) -> str:
        return self._io.get("mock_time", "")

    def set_time(self, value: str) -> None:
        self._io.set("mock_time", value)

    def clock_now(self) -> str:
        return self._io.get("mock_time", "")

    def heartbeat(self) -> dict[str, Any]:
        now = self.clock_now()
        self._last_heartbeat = now
        self._log.append(
            {
                "event": "heartbeat",
                "device_id": self.device_id,
                "now": now,
                "clock_reliability": self.clock_reliability,
            }
        )
        return {"device_id": self.device_id, "timestamp": now}

    def send(self, data: bytes, gateway_id: str) -> int:
        self._log.append(
            {
                "event": "lora_send",
                "device_id": self.device_id,
                "gateway_id": gateway_id,
                "payload_length": len(data),
                "timestamp": self.clock_now(),
            }
        )
        return 200

    def schedule_command(
        self, command: str, payload: dict[str, Any], priority_level: str = "P3"
    ) -> dict[str, Any]:
        cmd = {
            "command": command,
            "payload": payload,
            "priority_level": priority_level,
            "scheduled_at": self.clock_now(),
        }
        self._commands.append(cmd)
        self._log.append({"event": "command_scheduled", "command": command})
        return cmd

    def get_pending_commands(self) -> list[dict[str, Any]]:
        PRIORITY_ORDER = {
            "P0": 0,
            "P1": 1,
            "P2": 2,
            "P3": 3,
            "P4": 4,
            "P5": 5,
            "P6": 6,
            "P7": 7,
            "P8": 8,
            "P9": 9,
        }
        ordered = sorted(
            self._commands,
            key=lambda c: PRIORITY_ORDER.get(c.get("priority_level", "P9"), 9),
        )
        return list(ordered)

    def get_log(self, limit: int = 50, tail: bool = True) -> list[dict[str, Any]]:
        entries = self._log if tail else list(reversed(self._log))
        return entries[-limit:]

    def recovery(self) -> dict[str, Any]:
        """Cihaz yeniden başladığında simülasyonel kurtarma akışını başlatır.

        Senaryo H’ın (§9) gerçek ingestion dışarıdan sağlanır; bu metot sadece
        recap ile test eder: clock, heartbeat, kuyruk durumu.
        """
        self._log.append(
            {
                "event": "recovery",
                "device_id": self.device_id,
                "clock_reliability": self.clock_reliability,
                "now": self.clock_now(),
                "pending_commands": len(self._commands),
                "heartbeat_count": len(
                    [r for r in self._log if r.get("event") == "heartbeat"]
                ),
            }
        )
        return {
            "device_id": self.device_id,
            "status": "recovered",
            "clock_reliability": self.clock_reliability,
            "pending_commands": len(self._commands),
        }
