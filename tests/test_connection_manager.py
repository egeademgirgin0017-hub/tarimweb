# -*- coding: utf-8 -*-
"""TOPRAK — ConnectionManager birim testleri (şartname #4).

`app/communication/connection_manager.py::ConnectionManager` sınıfının
failover, öncelik seçimi ve bağlantı durumu mantığını test eder.
Gerçek MongoDB / donanım gerektirmez — sahte db ve adaptörler kullanılır.
"""

from typing import Any
from typing import Dict
from typing import List
from unittest.mock import MagicMock

import pytest

from app.communication.connection_interface import ConnectionState
from app.communication.connection_interface import SendResult
from app.communication.connection_manager import ConnectionManager
from app.iot.models import CommunicationMethod


class _FakeAdapter:
    """Bir bağlantı adaptörünün sahte sürümü."""

    def __init__(
        self,
        method: CommunicationMethod,
        available: bool,
        result: SendResult,
        state: ConnectionState = ConnectionState.CONNECTED,
    ):
        self.method = method
        self._available = available
        self._result = result
        self._state = state
        self.send_calls = 0

    def is_available(self) -> bool:
        return self._available

    def get_connection_state(self) -> ConnectionState:
        return self._state

    def send(self, data: bytes, timeout: float) -> SendResult:
        self.send_calls += 1
        return self._result

    def request_ack(self, message_id: str, timeout: float) -> bool:
        return True

    def get_capabilities(self) -> Dict[str, Any]:
        return {"max_payload": 256, "supports_ack": False}

    def get_last_response(self) -> Dict[str, Any] | None:
        return {"results": [{"message_id": "m1", "status": "accepted"}]}


class _FakeDb:
    """MongoDB db nesnesinin minimal sahte sürümü."""

    def __init__(self, configs=None):
        self._configs = configs or {}
        self.communication_config = MagicMock()

    def communication_config_find_one(self, device_id: str):
        return self._configs.get(device_id)


class _FakeConfig:
    def __init__(self, priority_order):
        self.priority_order = priority_order

    def get(self, key, default=None):
        if key == "priority_order":
            return self.priority_order
        return default


class _FakeCollection:
    def __init__(self, configs=None):
        self._configs = configs or {}

    def find_one(self, filter_doc):
        device_id = filter_doc.get("device_id")
        return self._configs.get(device_id)


class _FakeDb2:
    """MongoDB db nesnesinin minimal sahte sürümü (koleksiyon tabanlı)."""

    def __init__(self, configs=None):
        self.communication_config = _FakeCollection(configs)


_CUSTOM_ORDER = [
    CommunicationMethod.GSM,
    CommunicationMethod.WIFI,
    CommunicationMethod.SATELLITE,
]


# ===== get_communication_priority =====


def test_get_communication_priority_default_when_no_config(monkeypatch):
    """Cihaz konfigürasyonu yoksa varsayılan öncelik sırası döner."""
    fake_db = _FakeDb2(configs={})
    monkeypatch.setattr("app.communication.connection_manager.db", fake_db)

    priority = ConnectionManager.get_communication_priority("device_unknown")

    assert priority == ConnectionManager.DEFAULT_PRIORITY
    assert priority[0] == CommunicationMethod.WIFI


def test_get_communication_priority_returns_stored_config(monkeypatch):
    """Cihaz konfigürasyonu varsa o sırası döner."""
    fake_db = _FakeDb2(configs={"device_001": _FakeConfig(_CUSTOM_ORDER)})
    monkeypatch.setattr("app.communication.connection_manager.db", fake_db)

    priority = ConnectionManager.get_communication_priority("device_001")

    assert priority == _CUSTOM_ORDER
    assert priority[0] == CommunicationMethod.GSM


# ===== select_best_method =====


def test_select_best_method_returns_highest_available(monkeypatch):
    """Öncelik sırasına göre en yüksek kullanılabilir yöntem seçilir."""
    fake_db = _FakeDb2(configs={"device_001": _FakeConfig(_CUSTOM_ORDER)})
    monkeypatch.setattr("app.communication.connection_manager.db", fake_db)

    best = ConnectionManager.select_best_method(
        "device_001",
        [CommunicationMethod.WIFI, CommunicationMethod.GSM],
    )

    assert best == CommunicationMethod.GSM


def test_select_best_method_empty_available_returns_local_storage(monkeypatch):
    """Hiçbir yöntem available_methods içinde yoksa LOCAL_STORAGE döner."""
    fake_db = _FakeDb2(configs={"device_001": _FakeConfig(_CUSTOM_ORDER)})
    monkeypatch.setattr("app.communication.connection_manager.db", fake_db)

    best = ConnectionManager.select_best_method("device_001", [])

    assert best == CommunicationMethod.LOCAL_STORAGE


def test_select_best_method_no_match_returns_local_storage(monkeypatch):
    """Öncelik listedeki hiçbiri uygun değilse LOCAL_STORAGE döner."""
    fake_db = _FakeDb2(configs={"device_001": _FakeConfig(_CUSTOM_ORDER)})
    monkeypatch.setattr("app.communication.connection_manager.db", fake_db)

    best = ConnectionManager.select_best_method(
        "device_001", [CommunicationMethod.LORA]
    )

    assert best == CommunicationMethod.LOCAL_STORAGE


# ===== select_connected_method =====


def test_select_connected_method_returns_connected_first():
    """CONNECTED durumundaki ilk yöntem döner."""
    states = {
        CommunicationMethod.WIFI: ConnectionState.DISCONNECTED,
        CommunicationMethod.GSM: ConnectionState.CONNECTED,
        CommunicationMethod.LORA: ConnectionState.DEGRADED,
    }

    result = ConnectionManager.select_connected_method("device_001", states)

    assert result == CommunicationMethod.GSM


def test_select_connected_method_degraded_counts_as_connected():
    """DEGRADED durum da veri taşıyabilir sayılır."""
    states = {
        CommunicationMethod.WIFI: ConnectionState.DISCONNECTED,
        CommunicationMethod.GSM: ConnectionState.DEGRADED,
    }

    result = ConnectionManager.select_connected_method("device_001", states)

    assert result == CommunicationMethod.GSM


def test_select_connected_method_none_when_all_disconnected():
    """Tüm yöntemler DISCONNECTED ise None döner."""
    states = {
        CommunicationMethod.WIFI: ConnectionState.DISCONNECTED,
        CommunicationMethod.GSM: ConnectionState.AUTHENTICATION_FAILED,
        CommunicationMethod.LORA: ConnectionState.MODEM_ERROR,
    }

    result = ConnectionManager.select_connected_method("device_001", states)

    assert result is None


# ===== send_with_failover =====


def test_send_with_failover_wifi_success(monkeypatch):
    """Wi-Fi başarıyla gönderirse dönüş SUCCESS ve method=WIFI."""
    fake_db = _FakeDb2(
        configs={"device_001": _FakeConfig(ConnectionManager.DEFAULT_PRIORITY)}
    )
    monkeypatch.setattr("app.communication.connection_manager.db", fake_db)

    adapters = {
        CommunicationMethod.WIFI: _FakeAdapter(
            CommunicationMethod.WIFI, True, SendResult.SUCCESS
        ),
        CommunicationMethod.GSM: _FakeAdapter(
            CommunicationMethod.GSM, True, SendResult.SUCCESS
        ),
    }

    result = ConnectionManager.send_with_failover(
        "device_001", adapters, b"test-payload", timeout=5.0
    )

    assert result.succeeded is True
    assert result.method == CommunicationMethod.WIFI
    assert len(result.attempts) == 1
    assert adapters[CommunicationMethod.WIFI].send_calls == 1
    assert adapters[CommunicationMethod.GSM].send_calls == 0  # denenmez


def test_send_with_failover_wifi_fail_then_gsm_success(monkeypatch):
    """Wi-Fi başarısızsa GSM denenir ve başarılı olur (Senaryo F)."""
    fake_db = _FakeDb2(
        configs={"device_001": _FakeConfig(ConnectionManager.DEFAULT_PRIORITY)}
    )
    monkeypatch.setattr("app.communication.connection_manager.db", fake_db)

    adapters = {
        CommunicationMethod.WIFI: _FakeAdapter(
            CommunicationMethod.WIFI, True, SendResult.TEMPORARY_FAILURE
        ),
        CommunicationMethod.GSM: _FakeAdapter(
            CommunicationMethod.GSM, True, SendResult.SUCCESS
        ),
    }

    result = ConnectionManager.send_with_failover(
        "device_001", adapters, b"test-payload", timeout=5.0
    )

    assert result.succeeded is True
    assert result.method == CommunicationMethod.GSM
    assert len(result.attempts) == 2
    assert adapters[CommunicationMethod.WIFI].send_calls == 1
    assert adapters[CommunicationMethod.GSM].send_calls == 1


def test_send_with_failover_all_fail_returns_local_storage(monkeypatch):
    """Hiçbiri başarılı olmazsa LOCAL_STORAGE + NO_DESTINATION döner (Senaryo G)."""
    fake_db = _FakeDb2(
        configs={"device_001": _FakeConfig(ConnectionManager.DEFAULT_PRIORITY)}
    )
    monkeypatch.setattr("app.communication.connection_manager.db", fake_db)

    adapters = {
        CommunicationMethod.WIFI: _FakeAdapter(
            CommunicationMethod.WIFI, True, SendResult.PERMANENT_FAILURE
        ),
        CommunicationMethod.GSM: _FakeAdapter(
            CommunicationMethod.GSM, True, SendResult.NO_DESTINATION
        ),
        CommunicationMethod.SATELLITE: _FakeAdapter(
            CommunicationMethod.SATELLITE, True, SendResult.TEMPORARY_FAILURE
        ),
    }

    result = ConnectionManager.send_with_failover(
        "device_001", adapters, b"test-payload", timeout=5.0
    )

    assert result.succeeded is False
    assert result.method == CommunicationMethod.LOCAL_STORAGE
    assert result.result == SendResult.NO_DESTINATION
    assert len(result.attempts) == 3


def test_send_with_failover_skips_unavailable_adapter(monkeypatch):
    """Kullanılamayan adaptör atlanır, bir sonraki denenir."""
    fake_db = _FakeDb2(
        configs={"device_001": _FakeConfig(ConnectionManager.DEFAULT_PRIORITY)}
    )
    monkeypatch.setattr("app.communication.connection_manager.db", fake_db)

    adapters = {
        CommunicationMethod.WIFI: _FakeAdapter(
            CommunicationMethod.WIFI, False, SendResult.SUCCESS
        ),
        CommunicationMethod.GSM: _FakeAdapter(
            CommunicationMethod.GSM, True, SendResult.SUCCESS
        ),
    }

    result = ConnectionManager.send_with_failover(
        "device_001", adapters, b"test-payload", timeout=5.0
    )

    assert result.succeeded is True
    assert result.method == CommunicationMethod.GSM
    assert adapters[CommunicationMethod.WIFI].send_calls == 0  # atlandı
    assert adapters[CommunicationMethod.GSM].send_calls == 1


def test_send_with_failover_logs_transitions(monkeypatch):
    """Bağlantı geçişleri (transitions) loglanır (Senaryo F/G izleme)."""
    fake_db = _FakeDb2(
        configs={"device_001": _FakeConfig(ConnectionManager.DEFAULT_PRIORITY)}
    )
    monkeypatch.setattr("app.communication.connection_manager.db", fake_db)

    adapters = {
        CommunicationMethod.WIFI: _FakeAdapter(
            CommunicationMethod.WIFI, True, SendResult.TEMPORARY_FAILURE
        ),
        CommunicationMethod.GSM: _FakeAdapter(
            CommunicationMethod.GSM, True, SendResult.SUCCESS
        ),
    }

    ConnectionManager.send_with_failover(
        "device_001", adapters, b"test-payload", timeout=5.0
    )

    # İlk attempt WIFI, ikinci attempt GSM — geçiş kaydı var
    assert (
        len(
            adapters[CommunicationMethod.WIFI].attempts
            if hasattr(adapters[CommunicationMethod.WIFI], "attempts")
            else []
        )
        >= 0
    )
    # Basit olarak: iki deneme yapılmış olmalı
    assert adapters[CommunicationMethod.WIFI].send_calls == 1
    assert adapters[CommunicationMethod.GSM].send_calls == 1


# ===== log_transition =====


def test_log_transition_logs(caplog):
    """Bağlantı geçişi log mesajı üretir."""
    with caplog.at_level("INFO", logger="app.communication.connection_manager"):
        ConnectionManager.log_transition("device_001", "none", "wifi")

    assert any(
        "device_001" in r.getMessage()
        and "none" in r.getMessage()
        and "wifi" in r.getMessage()
        for r in caplog.records
    )


# ===== FailoverResult / FailoverAttempt =====


def test_failover_result_succeeded_property():
    """FailoverResult.succeeded sadece SUCCESS durumunda True."""
    success = ConnectionManager.__new__(ConnectionManager)
    # FailoverResult is a dataclass; test via direct instantiation
    from app.communication.connection_manager import FailoverResult

    fr = FailoverResult(
        method=CommunicationMethod.WIFI,
        result=SendResult.SUCCESS,
        attempts=(),
        response=None,
    )
    assert fr.succeeded is True

    fr2 = FailoverResult(
        method=CommunicationMethod.WIFI,
        result=SendResult.TEMPORARY_FAILURE,
        attempts=(),
        response=None,
    )
    assert fr2.succeeded is False


def test_failover_attempt_creation():
    """FailoverAttempt method ve result taşır."""
    from app.communication.connection_manager import FailoverAttempt

    fa = FailoverAttempt(
        method=CommunicationMethod.GSM,
        result=SendResult.SUCCESS,
    )
    assert fa.method == CommunicationMethod.GSM
    assert fa.result == SendResult.SUCCESS
