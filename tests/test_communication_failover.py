# -*- coding: utf-8 -*-
"""Aşama 6 — Otomatik bağlantı değiştirme (failover) testleri (şartname §4.1, §4.2).

`ConnectionManager.send_with_failover`, veriyi cihazın yapılandırılmış öncelik
sırasına göre birden çok bağlantı adaptörü üzerinden dener; biri başarısız
olursa sıradakine geçer (otomatik bağlantı değiştirme).

Kapsanan şartname senaryoları:
* Senaryo F — Wi-Fi kesilir, GSM kullanılabilir.
* Senaryo G — GSM başarısız, uydu kullanılabilir.
* Hiçbir bağlantı yoksa veri kuyruğa alınmalıdır (LOCAL_STORAGE + NO_DESTINATION).

Testler sahte (in-memory) adaptörlerle çalışır; gerçek donanım gerektirmez (§21).
"""

from unittest.mock import MagicMock
from unittest.mock import patch

import pytest

from app.communication.connection_interface import ConnectionInterface
from app.communication.connection_interface import SendResult
from app.communication.connection_manager import ConnectionManager
from app.communication.connection_manager import FailoverAttempt
from app.communication.connection_manager import FailoverResult
from app.iot.models import CommunicationMethod
from app.iot.models import ConnectionState


class FakeAdapter(ConnectionInterface):
    """Test için sahte bağlantı adaptörü.

    `available` ve `result` ile gönderim davranışı belirlenir; `send` her
    çağrıldığında `calls` listesine kayıt düşer (kaç kez denendiğini doğrulamak
    için).
    """

    def __init__(self, available=True, result=SendResult.SUCCESS):
        self._available = available
        self._result = result
        self._state = (
            ConnectionState.CONNECTED if available else ConnectionState.DISCONNECTED
        )
        self.calls = 0

    def is_available(self) -> bool:
        return self._available

    def get_connection_state(self) -> ConnectionState:
        return self._state

    def send(self, data: bytes, timeout: float) -> SendResult:
        self.calls += 1
        return self._result

    def request_ack(self, message_id: str, timeout: float) -> bool:
        return False

    def get_capabilities(self):
        return {"method": "fake"}


# Öncelik sırası DB'den gelir; testlerde varsayılan sırayı kullanır
# (WIFI > GSM > LORA > SATELLITE > LOCAL_STORAGE).
@pytest.fixture(autouse=True)
def _default_priority():
    with patch.object(
        ConnectionManager,
        "get_communication_priority",
        return_value=list(ConnectionManager.DEFAULT_PRIORITY),
    ):
        yield


def test_sends_via_first_available_method():
    """Tüm bağlantılar sağlıklıysa en yüksek öncelikli (Wi-Fi) kullanılır."""
    wifi = FakeAdapter(available=True)
    gsm = FakeAdapter(available=True)
    adapters = {
        CommunicationMethod.WIFI: wifi,
        CommunicationMethod.GSM: gsm,
    }

    result = ConnectionManager.send_with_failover("dev-1", adapters, b"data")

    assert isinstance(result, FailoverResult)
    assert result.succeeded is True
    assert result.method == CommunicationMethod.WIFI
    assert result.result == SendResult.SUCCESS
    # Wi-Fi başarılı olduğu için GSM'ye hiç geçilmedi.
    assert wifi.calls == 1
    assert gsm.calls == 0
    assert result.attempts == (
        FailoverAttempt(CommunicationMethod.WIFI, SendResult.SUCCESS),
    )


def test_senaryo_f_wifi_fails_falls_back_to_gsm():
    """Senaryo F — Wi-Fi kesilir (send başarısız), GSM devreye girer."""
    wifi = FakeAdapter(available=True, result=SendResult.TEMPORARY_FAILURE)
    gsm = FakeAdapter(available=True, result=SendResult.SUCCESS)
    adapters = {
        CommunicationMethod.WIFI: wifi,
        CommunicationMethod.GSM: gsm,
    }

    result = ConnectionManager.send_with_failover("dev-1", adapters, b"data")

    assert result.succeeded is True
    assert result.method == CommunicationMethod.GSM
    assert wifi.calls == 1
    assert gsm.calls == 1
    # Geçiş kaydı: önce Wi-Fi denendi (başarısız), sonra GSM.
    assert [a.method for a in result.attempts] == [
        CommunicationMethod.WIFI,
        CommunicationMethod.GSM,
    ]
    assert result.attempts[0].result == SendResult.TEMPORARY_FAILURE
    assert result.attempts[1].result == SendResult.SUCCESS


def test_senaryo_g_wifi_and_gsm_fail_fall_back_to_satellite():
    """Senaryo G — Wi-Fi ve GSM başarısız; uydu devreye girer."""
    wifi = FakeAdapter(available=True, result=SendResult.NO_DESTINATION)
    gsm = FakeAdapter(available=True, result=SendResult.PERMANENT_FAILURE)
    satellite = FakeAdapter(available=True, result=SendResult.SUCCESS)
    adapters = {
        CommunicationMethod.WIFI: wifi,
        CommunicationMethod.GSM: gsm,
        CommunicationMethod.SATELLITE: satellite,
    }

    result = ConnectionManager.send_with_failover("dev-1", adapters, b"data")

    assert result.succeeded is True
    assert result.method == CommunicationMethod.SATELLITE
    assert [a.method for a in result.attempts] == [
        CommunicationMethod.WIFI,
        CommunicationMethod.GSM,
        CommunicationMethod.SATELLITE,
    ]


def test_unavailable_adapter_is_skipped_not_called():
    """Kapalı (is_available False) adaptör hiç denenmez; sıradakine geçilir."""
    wifi = FakeAdapter(available=False)
    gsm = FakeAdapter(available=True, result=SendResult.SUCCESS)
    adapters = {
        CommunicationMethod.WIFI: wifi,
        CommunicationMethod.GSM: gsm,
    }

    result = ConnectionManager.send_with_failover("dev-1", adapters, b"data")

    assert result.method == CommunicationMethod.GSM
    # Wi-Fi kapalı olduğu için send() hiç çağrılmadı.
    assert wifi.calls == 0
    assert gsm.calls == 1
    # Atlanan yöntem denemeler listesinde yer almaz.
    assert [a.method for a in result.attempts] == [CommunicationMethod.GSM]


def test_no_connection_buffers_locally():
    """Hiçbir bağlantı gönderemezse LOCAL_STORAGE + NO_DESTINATION döner (kuyruğa alınmalı)."""
    wifi = FakeAdapter(available=True, result=SendResult.TEMPORARY_FAILURE)
    gsm = FakeAdapter(available=True, result=SendResult.TEMPORARY_FAILURE)
    adapters = {
        CommunicationMethod.WIFI: wifi,
        CommunicationMethod.GSM: gsm,
    }

    result = ConnectionManager.send_with_failover("dev-1", adapters, b"data")

    assert result.succeeded is False
    assert result.method == CommunicationMethod.LOCAL_STORAGE
    assert result.result == SendResult.NO_DESTINATION
    # Her iki yöntem de denendi.
    assert len(result.attempts) == 2


def test_no_adapters_at_all_buffers_locally():
    """Hiç adaptör verilmezse de güvenli biçimde kuyruk sonucu döner."""
    result = ConnectionManager.send_with_failover("dev-1", {}, b"data")

    assert result.succeeded is False
    assert result.method == CommunicationMethod.LOCAL_STORAGE
    assert result.result == SendResult.NO_DESTINATION
    assert result.attempts == ()


def test_local_storage_adapter_in_priority_is_ignored():
    """LOCAL_STORAGE fiziksel aktarım değildir; adaptör verilse de denenmez."""
    local = FakeAdapter(available=True)
    gsm = FakeAdapter(available=True, result=SendResult.SUCCESS)
    adapters = {
        CommunicationMethod.LOCAL_STORAGE: local,
        CommunicationMethod.GSM: gsm,
    }

    result = ConnectionManager.send_with_failover("dev-1", adapters, b"data")

    assert result.method == CommunicationMethod.GSM
    assert local.calls == 0


def test_successful_adapter_response_is_carried():
    """Başarılı adaptörün taşıdığı sunucu yanıtı FailoverResult.response'a geçer."""
    wifi = FakeAdapter(available=True, result=SendResult.SUCCESS)
    wifi.get_last_response = lambda: {
        "results": [{"message_id": "m1", "status": "accepted"}]
    }
    adapters = {CommunicationMethod.WIFI: wifi}

    result = ConnectionManager.send_with_failover("dev-1", adapters, b"data")

    assert result.succeeded is True
    assert result.response == {"results": [{"message_id": "m1", "status": "accepted"}]}


# ===== run_sync_batch köprüsü: make_failover_transport (Aşama 6 → 2-5) =====


class _ResponseAdapter(FakeAdapter):
    """Gönderimde sunucu yanıtı (`results[]`) taşıyan sahte adaptör."""

    def __init__(self, available=True, result=SendResult.SUCCESS, response=None):
        super().__init__(available=available, result=result)
        self._response = response

    def send(self, data: bytes, timeout: float) -> SendResult:
        self.calls += 1
        return self._result

    def get_last_response(self):
        return self._response


def _pending_entry(entry_id="e1", message_id="m1"):
    return {
        "_id": entry_id,
        "device_id": "dev-1",
        "data_type": "measurement",
        "data": {"message_id": message_id, "readings": []},
        "message_id": message_id,
        "state": "pending",
    }


def _wire_sync_batch(monkeypatch, pending):
    """run_sync_batch'i sahte db + sahte kuyruk ile hazırlar.

    Hem `app.iot.comms_manager.db` (kuyruk okuma/yazma) hem de
    `app.communication.connection_manager.db` (bağlantı önceliği) aynı sahte
    db'ye bağlanır. Metodu override ETMEYİZ; `communication_config.find_one`
    boş döndüğü için `get_communication_priority` deterministik biçimde
    DEFAULT_PRIORITY döner. Böylece global bir metod override'ı olmaz ve
    başka testlere (test_bulk_modules) sızmaz.
    """
    import app.communication.connection_manager as comm_mod
    from app.iot import comms_manager as cm
    from app.iot.comms_manager import CommunicationManager

    db = MagicMock()
    # Bağlantı önceliği: yapılandırma yok -> DEFAULT_PRIORITY (deterministik).
    db.communication_config.find_one.return_value = None
    monkeypatch.setattr(cm, "db", db)
    monkeypatch.setattr(comm_mod, "db", db)
    monkeypatch.setattr(
        CommunicationManager,
        "get_pending_buffer_data",
        staticmethod(lambda device_id, limit=100: pending[:limit]),
    )
    return db


def test_failover_transport_bridges_sync_batch_senario_f(monkeypatch):
    """Senaryo F uçtan uca: Wi-Fi düşer, GSM gönderir; run_sync_batch kabul eder."""
    from app.iot.comms_manager import SyncManager

    _wire_sync_batch(monkeypatch, [_pending_entry()])

    wifi = FakeAdapter(available=True, result=SendResult.TEMPORARY_FAILURE)
    gsm = _ResponseAdapter(
        available=True,
        result=SendResult.SUCCESS,
        response={"results": [{"message_id": "m1", "status": "accepted"}]},
    )
    adapters = {
        CommunicationMethod.WIFI: wifi,
        CommunicationMethod.GSM: gsm,
    }
    transport = SyncManager.make_failover_transport(adapters, timeout=1.0)

    summary = SyncManager.run_sync_batch("dev-1", "farm-1", transport)

    assert summary["sent"] == 1
    assert summary["acknowledged"] == 1
    assert summary["status"] == "success"
    assert wifi.calls == 1
    assert gsm.calls == 1


def test_failover_transport_requeues_when_no_connection(monkeypatch):
    """Hiçbir bağlantı yoksa köprü OSError atar; run_sync_batch tümünü requeue eder."""
    from app.iot.comms_manager import SyncManager

    _wire_sync_batch(monkeypatch, [_pending_entry()])

    adapters = {
        CommunicationMethod.WIFI: FakeAdapter(available=False),
        CommunicationMethod.GSM: FakeAdapter(available=False),
    }
    transport = SyncManager.make_failover_transport(adapters, timeout=1.0)

    summary = SyncManager.run_sync_batch("dev-1", "farm-1", transport)

    assert summary["acknowledged"] == 0
    assert summary["requeued"] == 1
    assert summary["status"] == "failed"


def test_failover_transport_requeues_when_response_missing(monkeypatch):
    """Gönderim başarılı ama sunucu yanıtı yoksa güvenli tarafta requeue (§10.2)."""
    from app.iot.comms_manager import SyncManager

    _wire_sync_batch(monkeypatch, [_pending_entry()])

    adapters = {CommunicationMethod.WIFI: FakeAdapter(available=True)}
    transport = SyncManager.make_failover_transport(adapters, timeout=1.0)

    summary = SyncManager.run_sync_batch("dev-1", "farm-1", transport)

    assert summary["acknowledged"] == 0
    assert summary["requeued"] == 1
    assert summary["status"] == "failed"
