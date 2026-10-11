"""Aşama 2 — Ortak mesaj modeli birim testleri (şartname §7, §5).

Şartname §22 Aşama 2 gereksinimleri:
- Mesaj şeması (schema_version)
- Benzersiz kimlik mekanizması (message_id — idempotent)
- Öncelik seviyeleri (P0-P3, rank ile sıralama)
- Saat güvenilirliği (ClockReliability)
- Geriye dönük uyumluluk (eski packet_id/event_id istemcileri kırılmaz)

Bu testler donanım gerektirmez; saf model sözleşmesini doğrular.
"""

from datetime import datetime

import pytest

from app.iot.models import SCHEMA_VERSION
from app.iot.models import ClockReliability
from app.iot.models import CriticalEvent
from app.iot.models import EventSeverity
from app.iot.models import MessageBase
from app.iot.models import NormalMeasurementPacket
from app.iot.models import Priority
from app.iot.models import SensorReading
from app.iot.models import has_absolute_time_trust
from app.iot.models import new_message_id
from app.iot.models import resolve_measurement_time

NOW = datetime(2026, 10, 10, 12, 0, 0)


def _measurement(**overrides):
    """Geçerli bir ölçüm paketi üret (test kısayolu)."""
    base = {
        "device_id": "sensor-001",
        "farm_id": "farm-001",
        "timestamp": NOW,
        "firmware_version": "1.0.0",
        "readings": [
            SensorReading(
                sensor_type="soil_moisture", value=42.5, unit="%", timestamp=NOW
            )
        ],
    }
    base.update(overrides)
    return NormalMeasurementPacket(**base)


def _event(**overrides):
    base = {
        "device_id": "sensor-001",
        "farm_id": "farm-001",
        "event_type": "low_soil_moisture",
        "severity": EventSeverity.CRITICAL,
        "timestamp": NOW,
        "message": "Toprak nemi kritik esigin altinda",
    }
    base.update(overrides)
    return CriticalEvent(**base)


# ===== Şema sürümü (§7) =====


def test_schema_version_default_and_injected():
    """Yeni paketler mevcut şema sürümünü taşır; istemci başka sürüm üretebilir."""
    assert _measurement().schema_version == SCHEMA_VERSION
    assert _measurement(schema_version=1).schema_version == 1


def test_schema_version_is_positive_int():
    assert isinstance(SCHEMA_VERSION, int)
    assert SCHEMA_VERSION >= 1


# ===== Benzersiz kimlik (§7, §9) =====


def test_new_message_id_unique():
    """new_message_id her çağrıda farklı bir kimlik üretir."""
    ids = {new_message_id() for _ in range(1000)}
    assert len(ids) == 1000


def test_message_id_default_injected():
    """Paket otomatik olarak message_id alır."""
    pkt = _measurement()
    assert pkt.message_id
    assert pkt.message_id != ""


def test_message_id_survives_roundtrip():
    """model -> JSON -> model dönüşümünde message_id korunur (yeniden gönderimde
    aynı kimlik taşınmalı, yoksa sunucu mükerrer kaydı tanıyamaz — §9)."""
    pkt = _measurement()
    restored = NormalMeasurementPacket.model_validate_json(pkt.model_dump_json())
    assert restored.message_id == pkt.message_id


def test_two_packets_have_distinct_message_ids():
    """İki ayrı ölçüm paketi çakışmayan kimlik alır."""
    assert _measurement().message_id != _measurement().message_id


# ===== Öncelik seviyeleri (§5) =====


def test_priority_rank_ordering():
    """rank küçük = daha acil; P0 en önce, P3 en son."""
    assert Priority.P0_CRITICAL.rank < Priority.P1_OPERATIONAL.rank
    assert Priority.P1_OPERATIONAL.rank < Priority.P2_MEASUREMENT.rank
    assert Priority.P2_MEASUREMENT.rank < Priority.P3_DIAGNOSTIC.rank


def test_default_priorities():
    """Ölçüm varsayılan P2, kritik olay varsayılan P0."""
    assert _measurement().priority == Priority.P2_MEASUREMENT
    assert _event().priority == Priority.P0_CRITICAL


def test_priority_can_be_overridden():
    """Öncelik yapılandırılabilir; P1/P3 verilebilir."""
    assert _measurement(priority=Priority.P1_OPERATIONAL).priority == (
        Priority.P1_OPERATIONAL
    )
    assert _event(priority=Priority.P1_OPERATIONAL).priority == (
        Priority.P1_OPERATIONAL
    )


def test_priority_roundtrip_serializes_as_string():
    """Priority JSON'da 'P0'/'P1'... string olarak gider (istemciyle sözleşme)."""
    dumped = _event().model_dump()
    assert dumped["priority"] == "P0"


# ===== Saat güvenilirliği (§7, Senaryo K) =====


def test_clock_reliability_default_unknown():
    """Varsayılan UNKNOWN: cihaz saati doğrulanmadan kesin addedilmez."""
    assert _measurement().clock_reliability == ClockReliability.UNKNOWN


def test_clock_reliability_can_be_set():
    m = _measurement(clock_reliability=ClockReliability.NTP_SYNCED)
    assert m.clock_reliability == ClockReliability.NTP_SYNCED


def test_clock_reliability_uptime_is_distinct_from_absolute():
    """UPTIME mutlak zaman değildir; NTP_SYNCED'den ayrı bir değerdir."""
    assert ClockReliability.UPTIME != ClockReliability.NTP_SYNCED


def test_clock_reliability_uptime_is_distinct_from_absolute():
    """UPTIME mutlak zaman değildir; NTP_SYNCED'den ayrı bir değerdir."""
    assert ClockReliability.UPTIME != ClockReliability.NTP_SYNCED


# ===== Zaman çözümleme (Senaryo K — yanlış saat) =====


def _ts(h=12):
    return datetime(2026, 1, 1, h, 0, 0)


def test_absolute_time_trust_ntp_and_rtc():
    """NTP_SYNCED ve RTC mutlak zaman olarak güvenilirdir."""
    assert has_absolute_time_trust(ClockReliability.NTP_SYNCED)
    assert has_absolute_time_trust(ClockReliability.RTC)


def test_absolute_time_trust_rejects_uptime_and_unknown():
    """UPTIME/UNKNOWN mutlak zaman değildir (§7)."""
    assert not has_absolute_time_trust(ClockReliability.UPTIME)
    assert not has_absolute_time_trust(ClockReliability.UNKNOWN)
    assert not has_absolute_time_trust(None)
    assert not has_absolute_time_trust("garbage")


def test_resolve_time_trusted_device_clock_is_primary():
    """Güvenilir cihaz saati birincil zaman olur."""
    eff, trusted, reported = resolve_measurement_time(
        _ts(9), ClockReliability.NTP_SYNCED, _ts(10)
    )
    assert eff == _ts(9)
    assert trusted is True
    assert reported is None


def test_resolve_time_untrusted_clock_uses_server_time():
    """Bilinmeyen saatte sunucu zamanı birincil, cihaz değeri ikincildir."""
    eff, trusted, reported = resolve_measurement_time(
        _ts(9), ClockReliability.UNKNOWN, _ts(10)
    )
    assert eff == _ts(10)  # sunucu alım zamanı
    assert trusted is False
    assert reported == _ts(9)  # cihaz değeri kaybolmaz


def test_resolve_time_uptime_does_not_trust_device_time():
    """UPTIME cihaz zamanı kesin kabul edilmez."""
    _, trusted, _ = resolve_measurement_time(_ts(9), ClockReliability.UPTIME, _ts(10))
    assert trusted is False


def test_resolve_time_missing_reported_uses_server_time():
    """Cihaz zamanı hiç verilmemişse sunucu zamanı kullanılır."""
    eff, trusted, reported = resolve_measurement_time(
        None, ClockReliability.NTP_SYNCED, _ts(10)
    )
    assert eff == _ts(10)
    assert trusted is False
    assert reported is None


# ===== sequence_number & gateway_id (§7) =====


def test_sequence_number_optional():
    """sequence_number opsiyoneldir; verilmezse None."""
    assert _measurement().sequence_number is None
    assert _measurement(sequence_number=10001).sequence_number == 10001


def test_gateway_id_optional_none_for_direct():
    """Doğrudan bağlantıda gateway_id yoktur (LoRa/gateway üzerinden gelmedikçe)."""
    assert _measurement().gateway_id is None


def test_gateway_id_set_when_via_gateway():
    assert _measurement(gateway_id="gateway-001").gateway_id == "gateway-001"


# ===== Geriye dönük uyumluluk (§2: API'leri bozma) =====


def test_backward_compat_packet_id_still_present():
    """Eski istemcilerin paket kimliği packet_id hâlâ mevcut ve korunuyor."""
    pkt = _measurement()
    assert pkt.packet_id
    assert pkt.packet_type == "measurement"


def test_backward_compat_event_id_still_present():
    ev = _event()
    assert ev.event_id


def test_legacy_packet_without_new_fields_validates():
    """Yeni alanlar olmadan (eski istemci JSON'u) paket hâlâ geçerli.

    Eski istemci yalnızca device_id/farm_id/timestamp/readings/firmware_version
    gönderir; message_id/schema_version/priority otomatik eklenir.
    """
    legacy_json = {
        "device_id": "sensor-legacy",
        "farm_id": "farm-001",
        "timestamp": "2026-10-10T12:00:00",
        "firmware_version": "0.9.0",
        "readings": [
            {
                "sensor_type": "temperature",
                "value": 26.4,
                "unit": "C",
                "timestamp": "2026-10-10T12:00:00",
            }
        ],
    }
    pkt = NormalMeasurementPacket.model_validate(legacy_json)
    assert pkt.device_id == "sensor-legacy"
    assert pkt.message_id  # yeni alan otomatik eklendi
    assert pkt.schema_version == SCHEMA_VERSION
    assert pkt.priority == Priority.P2_MEASUREMENT


def test_message_base_standalone_valid():
    """MessageBase tek başına da geçerli bir zarf (sözleşme testi)."""
    env = MessageBase()
    assert env.message_id
    assert env.schema_version == SCHEMA_VERSION
    assert env.priority == Priority.P2_MEASUREMENT


def test_invalid_priority_rejected():
    """Bilinmeyen öncelik reddedilir (şema doğrulama)."""
    with pytest.raises(Exception):
        _measurement(priority="P9")
