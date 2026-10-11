# -*- coding: utf-8 -*-
"""Şartname §16 — IoT haberleşme dosya yapısı sözleşmesi.

`yapılması_gereken_lot_sistemi` bölüm 16, haberleşme/senkronizasyon altyapısı
için mantıksal modül dağılımını tanımlar. Bu test, o modüllerin **mevcut
depoda karşılığı olduğundan** ve paketlerin ihraçlarının **bozulmadığından**
emin olur; böylece dosya düzeni yeniden düzenlenirken (refactor) yapısal bir
regresyon sessizce sızamaz (§16 "her dosyanın gerçek bir sorumluluğu olmalı").

Not: Şartname §16 ayrıca `storage/queue_repository.py` listeler; bu sorumluluk
bilinçli olarak `app/storage/local_queue.py` içinde tutulur (aynı işi yapan
modülü çoğaltmamak — §16'nın kendi kuralı). Bu test yalnızca ayrı bir dosya
gerektirmeyen, gerçekten ayrıştırılmış sorumlulukları kilitler.
"""

from pathlib import Path

import app.communication as communication
import app.sync.acknowledgement as acknowledgement
from app.communication.connection_interface import ConnectionInterface
from app.communication.connection_interface import SendResult

PROJECT_ROOT = Path(__file__).resolve().parent.parent
APP = PROJECT_ROOT / "app"


def _module_exists(relpath: str) -> bool:
    return (APP / relpath).is_file()


# ===== §16 haberleşme katmanı =====


def test_communication_layer_modules_exist():
    expected = [
        "communication/connection_manager.py",
        "communication/connection_interface.py",
        "communication/wifi_adapter.py",
        "communication/cellular_adapter.py",
        "communication/satellite_adapter.py",
        "communication/lora_gateway_adapter.py",
        "communication/packet_protocol.py",
    ]
    missing = [m for m in expected if not _module_exists(m)]
    assert missing == [], f"§16 haberleşme modülleri eksik: {missing}"


# ===== §16 senkronizasyon + depolama + servis + api katmanları =====


def test_sync_storage_service_api_modules_exist():
    expected = [
        "storage/local_queue.py",
        "sync/sync_engine.py",
        "sync/retry_policy.py",
        "sync/batch_builder.py",
        "sync/acknowledgement.py",
        "services/sensor_service.py",
        "services/alert_service.py",
        "services/device_service.py",
        "api/sensor_routes.py",
        "api/alert_routes.py",
        "api/device_routes.py",
        "monitoring/connection_monitor.py",
        "monitoring/queue_monitor.py",
        "config/communication_config.py",
    ]
    missing = [m for m in expected if not _module_exists(m)]
    assert missing == [], f"§16 modülleri eksik: {missing}"


# ===== app.communication paket ihraçları (sözleşme) =====


def test_communication_package_exports_contract():
    """Paket düzeyinde beklenen ihraçlar duruyor mu (dışa açık sözleşme)."""
    for name in (
        "ConnectionInterface",
        "SendResult",
        "ConnectionManager",
        "FailoverResult",
        "WiFiAdapter",
        "CellularAdapter",
        "SatelliteAdapter",
        "LoRaGatewayAdapter",
        "build_message",
        "validate_message",
    ):
        assert hasattr(communication, name), f"app.communication.{name} yok"


# ===== ConnectionInterface sözleşmesi =====


def test_connection_interface_has_required_contract():
    """Aşama 6 bağlantı sözleşmesi beklenen metotları taşır."""
    for method in (
        "is_available",
        "get_connection_state",
        "send",
        "request_ack",
        "get_capabilities",
        "get_last_response",
    ):
        assert hasattr(ConnectionInterface, method), f"ConnectionInterface.{method} yok"


def test_send_result_values():
    """SendResult kanonik değerleri (§4.1/§21)."""
    assert SendResult.SUCCESS.value == "success"
    assert SendResult.TEMPORARY_FAILURE.value == "temporary_failure"
    assert SendResult.PERMANENT_FAILURE.value == "permanent_failure"
    assert SendResult.NO_DESTINATION.value == "no_destination"


# ===== acknowledgement saf API'si (§13.1/§10.2) =====


def test_acknowledgement_public_api_exists():
    for name in (
        "ACCEPTED",
        "DUPLICATE",
        "REJECTED",
        "parse_results",
        "resolve_status",
        "normalize_status",
        "is_accepted",
        "is_duplicate",
    ):
        assert hasattr(acknowledgement, name), f"acknowledgement.{name} yok"


# ===== sync_engine acknowledgement modülünü kullanıyor (DRY sözleşmesi) =====


def test_sync_engine_reuses_acknowledgement_module():
    """SyncEngine, kabul yanıtını ortak acknowledgement modülünden çeker (DRY)."""
    src = (APP / "sync" / "sync_engine.py").read_text(encoding="utf-8")
    assert "from app.sync.acknowledgement import" in src
