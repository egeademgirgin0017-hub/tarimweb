# -*- coding: utf-8 -*-
"""TOPRAK — CommunicationManager birim testleri (şartname #4).

`app/iot/comms_manager.py::CommunicationManager` sınıfının
haberleşme önceliği ve yöntem seçimi mantığını test eder.
Gerçek MongoDB gerektirmez — sahte db instance'ı enjekte edilir.
"""

from typing import Dict
from unittest.mock import MagicMock

import pytest

from app.communication.connection_interface import SendResult
from app.iot.comms_manager import RETRY_MAX_SECONDS  # noqa: E402
from app.iot.comms_manager import CommunicationManager  # noqa: E402
from app.iot.comms_manager import compute_backoff_seconds  # noqa: E402
from app.iot.models import CommunicationMethod


class _FakeConfig:
    """communication_config.find_one dönüş değeri."""

    def __init__(self, priority_order):
        self.priority_order = priority_order

    def get(self, key, default=None):
        if key == "priority_order":
            return self.priority_order
        return default


class _FakeCollection:
    """MongoDB koleksiyonunun find_one sahte sürümü."""

    def __init__(self, configs=None):
        self._configs = configs or {}

    def find_one(self, filter_doc):
        device_id = filter_doc.get("device_id")
        return self._configs.get(device_id)


class _FakeDb:
    """MongoDB db nesnesinin minimal sahte sürümü."""

    def __init__(self, configs=None):
        self.communication_config = _FakeCollection(configs)


class _FakeAdapter:
    """Bir bağlantı adaptörünün sahte sürümü."""

    def __init__(
        self, method: CommunicationMethod, available: bool, result: SendResult
    ):
        self.method = method
        self._available = available
        self._result = result
        self.last_response = None

    def is_available(self):
        return self._available

    def send(self, data: bytes, timeout: float) -> SendResult:
        return self._result

    def get_last_response(self):
        return self.last_response


# ===== get_communication_priority =====


def test_get_communication_priority_returns_default_when_no_config(monkeypatch):
    """Cihaz konfigürasyonu yoksa varsayılan öncelik sırası döner."""
    fake_db = _FakeDb(configs={})
    monkeypatch.setattr("app.iot.comms_manager.db", fake_db)

    priority = CommunicationManager.get_communication_priority("device_unknown")

    assert priority == CommunicationManager.DEFAULT_PRIORITY
    assert priority[0] == CommunicationMethod.WIFI


def test_get_communication_priority_returns_stored_config(monkeypatch):
    """Cihaz konfigürasyonu varsa o sırası döner."""
    custom_order = [
        CommunicationMethod.GSM,
        CommunicationMethod.WIFI,
        CommunicationMethod.SATELLITE,
    ]
    fake_db = _FakeDb(configs={"device_001": _FakeConfig(custom_order)})
    monkeypatch.setattr("app.iot.comms_manager.db", fake_db)

    priority = CommunicationManager.get_communication_priority("device_001")

    assert priority == custom_order
    assert priority[0] == CommunicationMethod.GSM


# ===== select_best_method =====


_CUSTOM_ORDER = [
    CommunicationMethod.GSM,
    CommunicationMethod.WIFI,
    CommunicationMethod.SATELLITE,
]


def test_select_best_method_returns_highest_available(monkeypatch):
    """Kullanılabilir yöntemlerden en yüksek öncelikli seçilir."""
    fake_db = _FakeDb(configs={"device_001": _FakeConfig(_CUSTOM_ORDER)})
    monkeypatch.setattr("app.iot.comms_manager.db", fake_db)

    adapters: Dict[CommunicationMethod, _FakeAdapter] = {
        CommunicationMethod.WIFI: _FakeAdapter(
            CommunicationMethod.WIFI, False, SendResult.NO_DESTINATION
        ),
        CommunicationMethod.GSM: _FakeAdapter(
            CommunicationMethod.GSM, True, SendResult.SUCCESS
        ),
    }

    best = CommunicationManager.select_best_method("device_001", list(adapters.keys()))

    assert best == CommunicationMethod.GSM


def test_select_best_method_empty_available_returns_local_storage(monkeypatch):
    """Hiçbir yöntem available_methods içinde yoksa LOCAL_STORAGE döner (fallback)."""
    fake_db = _FakeDb(configs={"device_001": _FakeConfig(_CUSTOM_ORDER)})
    monkeypatch.setattr("app.iot.comms_manager.db", fake_db)

    best = CommunicationManager.select_best_method("device_001", [])

    assert best == CommunicationMethod.LOCAL_STORAGE


def test_select_best_method_no_match_returns_local_storage(monkeypatch):
    """Öncelik listedeki hiçbiri available_methods içinde yoksa LOCAL_STORAGE döner."""
    fake_db = _FakeDb(configs={"device_001": _FakeConfig(_CUSTOM_ORDER)})
    monkeypatch.setattr("app.iot.comms_manager.db", fake_db)

    adapters: Dict[CommunicationMethod, _FakeAdapter] = {
        CommunicationMethod.LORA: _FakeAdapter(
            CommunicationMethod.LORA, True, SendResult.SUCCESS
        ),
    }

    best = CommunicationManager.select_best_method("device_001", list(adapters.keys()))

    assert best == CommunicationMethod.LOCAL_STORAGE


# ===== compute_backoff_seconds =====


def test_compute_backoff_exponential():
    """Backoff üstel olarak artar ve jitter içerir."""
    b0 = compute_backoff_seconds(0)
    b1 = compute_backoff_seconds(1)
    b2 = compute_backoff_seconds(2)

    assert b0 > 0
    assert b1 > b0  # jitter olsa da ortalama 2 kat
    assert b2 > b1


def test_compute_backoff_capped_at_max():
    """Backoff RETRY_MAX_SECONDS ile sınırlanır."""
    b_high = compute_backoff_seconds(100)
    assert b_high <= RETRY_MAX_SECONDS + RETRY_MAX_SECONDS * 0.2
