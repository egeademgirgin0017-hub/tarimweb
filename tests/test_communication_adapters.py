# -*- coding: utf-8 -*-
"""TOPRAK — Paket şeması ve fiziksel adaptör testleri (şartname §7, §4.2, §21).

Bu dosya şunları kapsar:
* `app/communication/packet_protocol.py` — ortak JSON mesaj şeması: `build_message`
  ve `validate_message` (§7 — zorunlu alanlar, şema sürümü, öncelik doğrulaması).
* `WiFiAdapter` / `CellularAdapter` / `SatelliteAdapter` — üç fiziksel adaptörün
  sözleşme davranışı (§21): donanım yokken sahte başarı DÖNMEZ, `send` hata
  verirse veriyi kuyruğa almaz (bu muhafaza alanı değil, yalnızca sonuç bildirir).
* `ConnectionManager.get_communication_priority` / `select_best_method` /
  `select_connected_method` — öncelik seçimi (§4.2).

Adaptörler gerçek donanım gerektirmez: `_available` bayrağı ile simüle edilir.
"""

from unittest.mock import MagicMock
from unittest.mock import patch

import pytest

from app.communication.cellular_adapter import CellularAdapter
from app.communication.connection_interface import SendResult
from app.communication.connection_manager import ConnectionManager
from app.communication.lora_gateway_adapter import LoRaGatewayAdapter
from app.communication.packet_protocol import PRIORITY_LEVELS
from app.communication.packet_protocol import SCHEMA_VERSION
from app.communication.packet_protocol import build_message
from app.communication.packet_protocol import validate_message
from app.communication.satellite_adapter import SatelliteAdapter
from app.communication.wifi_adapter import WiFiAdapter
from app.iot.models import CommunicationMethod
from app.iot.models import ConnectionState

# ===== packet_protocol.build_message (§7) =====


def test_build_message_default_fields():
    """Varsayılan mesaj: şema sürümü, P2 öncelik, sequence_number 0 içerir."""
    msg = build_message("dev-1", "measurement", {"temp": 21.5})

    assert msg["schema_version"] == SCHEMA_VERSION
    assert msg["device_id"] == "dev-1"
    assert msg["message_type"] == "measurement"
    assert msg["priority"] == "P2"
    assert msg["sequence_number"] == 0
    assert msg["message_id"] == "msg-00000000"
    assert msg["payload"] == {"temp": 21.5}
    # created_at ISO8601 + "Z" ile bitmeli.
    assert msg["created_at"].endswith("Z")


def test_build_message_sequence_number_and_priority():
    """sequence_number ve priority verildiğinde message_id ve alanlar ona göre kurulur."""
    msg = build_message(
        "dev-1", "alarm", {"code": 1}, priority="P0", sequence_number=42
    )

    assert msg["priority"] == "P0"
    assert msg["sequence_number"] == 42
    assert msg["message_id"] == "msg-00000042"


def test_build_message_includes_gateway_and_metadata_when_given():
    """gateway_id ve metadata verildiğinde mesaja eklenir."""
    msg = build_message(
        "dev-1",
        "measurement",
        {},
        gateway_id="gw-1",
        metadata={"rssi": -70},
    )

    assert msg["gateway_id"] == "gw-1"
    assert msg["metadata"] == {"rssi": -70}


def test_build_message_omits_gateway_and_metadata_when_none():
    """gateway_id/metadata verilmezse alanlar hiç eklenmez."""
    msg = build_message("dev-1", "measurement", {})

    assert "gateway_id" not in msg
    assert "metadata" not in msg


def test_build_message_rejects_unknown_priority():
    """PRIORITY_LEVELS'da olmayan öncelik ValueError üretir."""
    with pytest.raises(ValueError, match="bilinmeyen priorite"):
        build_message("dev-1", "measurement", {}, priority="P9")

    # Kabul edilen tüm öncelikler hatasız kurulur.
    for priority in PRIORITY_LEVELS:
        assert (
            build_message("dev-1", "m", {}, priority=priority)["priority"] == priority
        )


# ===== packet_protocol.validate_message (§13.1) =====


def test_validate_message_accepts_well_formed():
    """build_message çıktısı validate_message'dan geçer (hata üretmez)."""
    msg = build_message("dev-1", "measurement", {"temp": 1}, sequence_number=7)
    # Geçerli mesajda validate hata fırlatmaz ve None döner.
    assert validate_message(msg) is None


def test_validate_message_rejects_missing_fields():
    """Zorunlu alanlardan biri eksikse ValueError üretir."""
    msg = build_message("dev-1", "measurement", {})
    del msg["device_id"]

    with pytest.raises(ValueError, match="eksik alanlar"):
        validate_message(msg)


def test_validate_message_rejects_wrong_schema_version():
    """Bilinmeyen schema_version reddedilir."""
    msg = build_message("dev-1", "measurement", {})
    msg["schema_version"] = SCHEMA_VERSION + 1

    with pytest.raises(ValueError, match="desteklendiği en yeni sürüme"):
        validate_message(msg)


def test_validate_message_rejects_invalid_priority():
    """Geçersiz priority reddedilir."""
    msg = build_message("dev-1", "measurement", {})
    msg["priority"] = "P9"

    with pytest.raises(ValueError, match="geçersiz öncelik"):
        validate_message(msg)


def test_build_then_validate_roundtrip():
    """build_message çıktısı validate'e uygun; tüm alanlar yerinde."""
    msg = build_message("dev-1", "alarm", {"code": 9}, priority="P1", sequence_number=5)
    validate_message(msg)

    assert msg["message_id"] == "msg-00000005"


# ===== Fiziksel adaptörler (§21) =====
#
# Ortak sözleşme: donanım yoksa `is_available()` False'dır ve `send`
# SAHTE BAŞARI dönmez — `NO_DESTINATION` döner. Kullanılabilirken `send`
# SUCCESS döner ama veriyi kuyruğa ALMAZ (muhafaza alanı kuyruk değil).


def test_wifi_adapter_unavailable_returns_no_destination():
    """Wi-Fi adaptörü donanım yokken send NO_DESTINATION döner (sahte başarı yok)."""
    wifi = WiFiAdapter(ssid="agri-net", password="secret")

    assert wifi.is_available() is False
    assert wifi.get_connection_state() == ConnectionState.DISCONNECTED
    assert wifi.send(b"data", timeout=5.0) == SendResult.NO_DESTINATION


def test_wifi_adapter_available_sends_success():
    """Erişilebilir işaretlendiğinde send SUCCESS döner."""
    wifi = WiFiAdapter()
    wifi._available = True  # donanım takılı (gerçekte DHCP/IP araması sonrası)

    assert wifi.is_available() is True
    assert wifi.send(b"data", timeout=5.0) == SendResult.SUCCESS


def test_wifi_adapter_capabilities_and_ack():
    """Wi-Fi TLS kullanır, mesaj-bazlı ACK desteklemez (request_ack False)."""
    wifi = WiFiAdapter()

    caps = wifi.get_capabilities()
    assert caps["method"] == "wifi"
    assert caps["uses_tls"] is True
    assert caps["supports_ack"] is False
    assert caps["max_payload"] == 1400
    assert wifi.request_ack("m1", timeout=5.0) is False


def test_cellular_adapter_unavailable_returns_no_destination():
    """GSM adaptörü modem yokken send NO_DESTINATION döner."""
    gsm = CellularAdapter(apn="internet")

    assert gsm.is_available() is False
    assert gsm.get_connection_state() == ConnectionState.DISCONNECTED
    assert gsm.send(b"data", timeout=5.0) == SendResult.NO_DESTINATION


def test_cellular_adapter_available_sends_success():
    """Modem erişilebilir işaretlendiğinde send SUCCESS döner."""
    gsm = CellularAdapter(apn="internet")
    gsm._available = True

    assert gsm.is_available() is True
    assert gsm.send(b"data", timeout=5.0) == SendResult.SUCCESS


def test_cellular_adapter_capabilities():
    """GSM TLS kullanır, ACK desteklemez; yöntem 'cellular'."""
    gsm = CellularAdapter()

    caps = gsm.get_capabilities()
    assert caps["method"] == "cellular"
    assert caps["uses_tls"] is True
    assert caps["supports_ack"] is False
    assert gsm.request_ack("m1", timeout=5.0) is False


def test_satellite_adapter_unavailable_returns_no_destination():
    """Uydu adaptörü anten/sinyal yokken send NO_DESTINATION döner."""
    sat = SatelliteAdapter(satellite_name="ASTRA")

    assert sat.is_available() is False
    assert sat.get_connection_state() == ConnectionState.DISCONNECTED
    assert sat.send(b"data", timeout=5.0) == SendResult.NO_DESTINATION


def test_satellite_adapter_available_sends_success():
    """Uydu erişilebilir işaretlendiğinde send SUCCESS döner."""
    sat = SatelliteAdapter()
    sat._available = True

    assert sat.is_available() is True
    assert sat.send(b"data", timeout=5.0) == SendResult.SUCCESS


def test_satellite_adapter_capabilities():
    """Uydu kısa mesaj kapasitesi (128), TLS kullanmaz, ACK desteklemez."""
    sat = SatelliteAdapter()

    caps = sat.get_capabilities()
    assert caps["method"] == "satellite"
    assert caps["uses_tls"] is False
    assert caps["supports_ack"] is False
    assert caps["max_payload"] == SatelliteAdapter.MAX_SHORT_MESSAGE == 128
    assert sat.request_ack("m1", timeout=5.0) is False


# ===== ConnectionManager: öncelik seçimi (§4.2) =====


def test_get_communication_priority_reads_stored_order():
    """Cihazın kayıtlı öncelik sırası veritabanından okunur."""
    db = MagicMock()
    db.communication_config.find_one.return_value = {
        "device_id": "dev-1",
        "priority_order": ["gsm", "wifi"],
    }

    with patch("app.communication.connection_manager.db", db):
        priority = ConnectionManager.get_communication_priority("dev-1")

    assert priority == ["gsm", "wifi"]
    db.communication_config.find_one.assert_called_once_with({"device_id": "dev-1"})


def test_get_communication_priority_falls_back_to_default_when_no_config():
    """Kayıt yoksa varsayılan öncelik sırası döner."""
    db = MagicMock()
    db.communication_config.find_one.return_value = None

    with patch("app.communication.connection_manager.db", db):
        priority = ConnectionManager.get_communication_priority("dev-1")

    assert priority == list(ConnectionManager.DEFAULT_PRIORITY)


def test_get_communication_priority_falls_back_when_order_empty():
    """Kayıt var ama priority_order boşsa varsayılan sıraya düşer."""
    db = MagicMock()
    db.communication_config.find_one.return_value = {
        "device_id": "dev-1",
        "priority_order": [],
    }

    with patch("app.communication.connection_manager.db", db):
        priority = ConnectionManager.get_communication_priority("dev-1")

    assert priority == list(ConnectionManager.DEFAULT_PRIORITY)


def test_get_communication_priority_handles_db_error():
    """DB hatası (PyMongoError) sessizce yutulur; varsayılan sıraya düşer."""
    from pymongo.errors import PyMongoError

    db = MagicMock()
    db.communication_config.find_one.side_effect = PyMongoError("boom")

    with patch("app.communication.connection_manager.db", db):
        priority = ConnectionManager.get_communication_priority("dev-1")

    assert priority == list(ConnectionManager.DEFAULT_PRIORITY)


def test_select_best_method_prefers_highest_priority_available():
    """Kullanılabilir yöntemler arasından önceliğe göre en yükseği seçilir."""
    with patch.object(
        ConnectionManager,
        "get_communication_priority",
        return_value=list(ConnectionManager.DEFAULT_PRIORITY),
    ):
        selected = ConnectionManager.select_best_method(
            "dev-1",
            [CommunicationMethod.GSM, CommunicationMethod.WIFI],
        )

    # WIFI, GSM'den yüksek öncelikli.
    assert selected == CommunicationMethod.WIFI


def test_select_best_method_falls_back_to_local_storage():
    """Hiçbir uygun yöntem yoksa (uygun liste boş) LOCAL_STORAGE'ye düşer.

    Döngü hiçbir yöntemi eşleştiremediğinde uyarı loglanıp
    LOCAL_STORAGE döner (veri kuyruğa alınmalı — §8).
    """
    with patch.object(
        ConnectionManager,
        "get_communication_priority",
        return_value=list(ConnectionManager.DEFAULT_PRIORITY),
    ):
        selected = ConnectionManager.select_best_method(
            "dev-1",
            [],  # hiçbir yöntem kullanılabilir
        )

    assert selected == CommunicationMethod.LOCAL_STORAGE


def test_select_best_method_falls_back_when_no_method_in_priority():
    """Uygun yöntemler öncelik listesinde yoksa da LOCAL_STORAGE'ye düşer."""
    with patch.object(
        ConnectionManager,
        "get_communication_priority",
        return_value=[CommunicationMethod.WIFI],  # öncelikte sadece WIFI
    ):
        # Yalnızca GSM kullanılabilir ama öncelikte yok.
        selected = ConnectionManager.select_best_method(
            "dev-1",
            [CommunicationMethod.GSM],
        )

    assert selected == CommunicationMethod.LOCAL_STORAGE


def test_select_connected_method_picks_connected_or_degraded():
    """Veri taşıyabilecek (CONNECTED/DEGRADED) ilk yöntem seçilir."""
    states = {
        CommunicationMethod.WIFI: ConnectionState.DISCONNECTED,
        CommunicationMethod.GSM: ConnectionState.DEGRADED,
        CommunicationMethod.SATELLITE: ConnectionState.CONNECTED,
    }

    selected = ConnectionManager.select_connected_method("dev-1", states)

    # GSM DEGRADED (sırada önce geldiği için) seçilir.
    assert selected == CommunicationMethod.GSM


def test_select_connected_method_returns_none_when_all_down():
    """Hiçbir yöntem bağlı değilse None döner (veri kuyruğa alınmalı)."""
    states = {
        CommunicationMethod.WIFI: ConnectionState.DISCONNECTED,
        CommunicationMethod.GSM: ConnectionState.MODEM_ERROR,
    }

    assert ConnectionManager.select_connected_method("dev-1", states) is None


# ===== LoRaGatewayAdapter (§3.2, §21) =====


def test_lora_adapter_unavailable_returns_no_destination():
    """Gateway yokken send NO_DESTINATION döner (sahte başarı yok)."""
    lora = LoRaGatewayAdapter()

    assert lora.is_available() is False
    assert lora.get_connection_state() == ConnectionState.DISCONNECTED
    assert lora.send(b"data", timeout=5.0) == SendResult.NO_DESTINATION


def test_lora_adapter_available_sends_success():
    """Gateway erişilebilir işaretlendiğinde send SUCCESS döner."""
    lora = LoRaGatewayAdapter(gateway_id="gw-9", frequency_mhz=868.0)
    lora._available = True

    assert lora.is_available() is True
    assert lora.send(b"data", timeout=5.0) == SendResult.SUCCESS


def test_lora_adapter_truncates_oversized_payload():
    """MAX_PAYLOAD'u aşan veri kırpılır (hata değil, truncation) — SUCCESS döner."""
    lora = LoRaGatewayAdapter()
    lora._available = True

    oversized = b"x" * (LoRaGatewayAdapter.MAX_PAYLOAD + 100)
    assert lora.send(oversized, timeout=5.0) == SendResult.SUCCESS


def test_lora_adapter_capabilities():
    """LoRa: TLS yok, ACK yok, kısa mesaj kapasitesi (242)."""
    lora = LoRaGatewayAdapter()

    caps = lora.get_capabilities()
    assert caps["method"] == "lora"
    assert caps["uses_tls"] is False
    assert caps["supports_ack"] is False
    assert caps["max_payload"] == LoRaGatewayAdapter.MAX_PAYLOAD == 242
    assert lora.request_ack("m1", timeout=5.0) is False


def test_get_last_response_defaults_to_none():
    """Taban sınıf `get_last_response`, yanıt saklanmamışsa None döner (contract)."""
    lora = LoRaGatewayAdapter()

    assert lora.get_last_response() is None
