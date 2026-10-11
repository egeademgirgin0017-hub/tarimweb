# -*- coding: utf-8 -*-
"""Aşama 8 (ESP32-S3) — simülasyon + mock testleri.

Fiziksel ESP32-S3 board olmadan firmware testINI bu çatıdan soyutlar:
- clock reliability (§7), heartbeat (§5/§8), komut kuyruğu (§11),
- kurtarma akışı (Senaryo H, §9) ve LoRa send (§3.2).

Gerçek board simülasyon testiyle CI'da çalıştırılır; bugünün simülasyonu
dışlanmaz (§23.15).
"""

from __future__ import annotations

from app.iot.models import ClockReliability
from tests.iot.simulator import FakeDevice


class TestFakeESP32:
    """Mock ESP32 cihazı — firmware 보도했다sınızrancasına test edin."""

    def test_clock_reliability_enum(self):
        dev = FakeDevice("ESP-mock-001")
        dev.clock_reliability = ClockReliability.NTP_SYNCED.value
        assert dev.clock_reliability == "ntp"

    def test_clock_reliability_unknown(self):
        dev = FakeDevice("ESP-mock-001")
        dev.clock_reliability = ClockReliability.UNKNOWN.value
        assert dev.clock_reliability == "unknown"

    def test_heartbeat_updates_its_count(self):
        dev = FakeDevice("ESP-mock-001")
        dev.set_time("2026-11-11T10:00:00")
        dev.heartbeat()
        dev.heartbeat()
        log = dev.get_log()
        hb_count = len([r for r in log if r.get("event") == "heartbeat"])
        assert hb_count == 2

    def test_set_time_uses_mock_clock(self):
        dev = FakeDevice("ESP-mock-001")
        dev.set_time("2026-11-11T10:00:00")
        assert dev.now() == "2026-11-11T10:00:00"
        assert dev.clock_now() == "2026-11-11T10:00:00"

    def test_schedule_command_priority_order(self):
        dev = FakeDevice("ESP-mock-001")
        dev.schedule_command("low", {}, priority_level="P3")
        dev.schedule_command("high", {}, priority_level="P0")
        pending = dev.get_pending_commands()
        assert pending[0]["command"] == "high"
        assert pending[1]["command"] == "low"

    def test_recovery_disconnected_status(self):
        dev = FakeDevice("ESP-mock-001")
        dev.heartbeat()
        dev.set_time("2026-11-11T10:05:00")
        dev.schedule_command("reboot", {})
        rec = dev.recovery()
        assert rec["status"] == "recovered"
        assert rec["pending_commands"] == 1
        assert rec["clock_reliability"] == "ntp"

    def test_send_logs_gateway_id(self):
        dev = FakeDevice("ESP-mock-001")
        out = dev.send(b"mock lora send", "gateway-mock-001")
        assert out == 200
        logs = dev.get_log()
        assert logs[-1]["gateway_id"] == "gateway-mock-001"


class TestESP32Forecast:
    """Simüle edilen firmware denyası (§8). Gerçek build/test ortamına göre
    aşağıdaki senaryolar tamamlanır."""

    def test_no_real_build_required_in_ci(self):
        # Gerçek ESP32-S3 derlemesi bu test dosyasıyla CI'da engellenemez —
        # çünkü bu test modülü sadece sunucu tarafı yapay zekayı çalıştırır.
        from tests.iot.simulator import FakeDevice  # noqa: F401

        dev = FakeDevice("ESP-mock-001")
        dev.set_time("2026-11-11T10:00:00")
        dev.heartbeat()
        assert dev.get_log() and dev.get_log()[0]["event"] == "heartbeat"

    def test_metrics_are_derived_from_simulator(self):
        dev = FakeDevice("ESP-mock-001")
        dev.heartbeat()
        pending = dev.get_pending_commands()
        log = dev.get_log()
        assert len(pending) == 0
        assert len(log) >= 1
