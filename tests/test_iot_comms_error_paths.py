# -*- coding: utf-8 -*-
"""TOPRAK — comms_manager hata dalı (branch) kapsam testleri (şartname §8, §10, §11).

`app/iot/comms_manager.py` içindeki her veri erişim metodu, MongoDB/veri
bozukluğunda veriyi kaybetmeden güvenli tarafta döner (veya yeniden yükseltir):

* `buffer_offline_data` → DB hatasında yeniden yükseltir (`raise`, §8 kuyruk)
* `get_pending_buffer_data` / `mark_buffer_synced` / `get_buffer_stats` /
  `cleanup_old_buffer_entries` / `check_duplicate` / `record_sync_attempt` /
  `get_sync_status` → DB hatasında güvenli varsayılana döner (veri silinmez)
* `get_communication_priority` → DB hatasında DEFAULT_PRIORITY'a düşer (§4.2)
* `check_duplicate` bilinmeyen `data_type` → `False` (tekrar sayma)
* `run_sync_batch` → batch `max_records`/`max_bytes` sınırında kırılır (§6)

Hatalar `PyMongoError` ile enjekte edilir; gerçek MongoDB/bağlantı yoktur.
"""

import json
from datetime import datetime
from datetime import timedelta
from unittest.mock import MagicMock

import pytest
from pymongo.errors import PyMongoError

from app.iot import comms_manager as cm
from app.iot.comms_manager import CommunicationManager
from app.iot.comms_manager import SyncManager
from app.iot.models import CommunicationMethod
from app.iot.models import ConnectionState
from app.iot.models import QueueState


def _state(name):
    """String durum adını ConnectionState enum üyesine çevirir."""
    return ConnectionState(name)


# ===== DB hata dalları: CommunicationManager =====


def test_buffer_offline_data_reraises_on_db_error(monkeypatch):
    """Kuyruğa yazma başarısızsa hata yutulmaz — çağırana yeniden yükseltilir (§8)."""
    db = MagicMock()
    db.local_buffer.insert_one.side_effect = PyMongoError("write fail")
    monkeypatch.setattr(cm, "db", db)

    with pytest.raises(PyMongoError):
        CommunicationManager.buffer_offline_data(
            "device_001", "farm_001", "measurement", {"temp": 1}
        )


def test_get_pending_buffer_data_returns_empty_on_db_error(monkeypatch):
    """Bekleyen veri okunamazsa boş liste döner (veri kaybı yok, retry'da tekrar okunur)."""
    db = MagicMock()
    db.local_buffer.find.side_effect = PyMongoError("read fail")
    monkeypatch.setattr(cm, "db", db)

    result = CommunicationManager.get_pending_buffer_data("device_001")

    assert result == []


def test_mark_buffer_synced_returns_false_on_db_error(monkeypatch):
    """Kayıt güncellenemezse False döner (çağıran yeniden planlar)."""
    db = MagicMock()
    db.local_buffer.update_one.side_effect = PyMongoError("update fail")
    monkeypatch.setattr(cm, "db", db)

    ok = CommunicationManager.mark_buffer_synced(
        "buffer_1", "device_001", successfully_synced=True
    )

    assert ok is False


def test_get_buffer_stats_returns_zeroed_on_db_error(monkeypatch):
    """İstatistik okunamazsa sıfırlanmış güvenli özet döner."""
    db = MagicMock()
    db.local_buffer.find.side_effect = PyMongoError("stats fail")
    monkeypatch.setattr(cm, "db", db)

    stats = CommunicationManager.get_buffer_stats("device_001")

    assert stats["total_pending"] == 0
    assert stats["critical_events"] == 0
    assert stats["normal_measurements"] == 0


def test_cleanup_old_buffer_entries_returns_zero_on_db_error(monkeypatch):
    """Eski kayıtlar silinemezse 0 döner (hiçbir şey silinmedi)."""
    db = MagicMock()
    db.local_buffer.delete_many.side_effect = PyMongoError("delete fail")
    monkeypatch.setattr(cm, "db", db)

    deleted = CommunicationManager.cleanup_old_buffer_entries("device_001")

    assert deleted == 0


def test_get_communication_priority_falls_back_on_db_error(monkeypatch):
    """Öncelik okunamazsa varsayılan öncelik sırasına düşer (§4.2)."""
    db = MagicMock()
    db.communication_config.find_one.side_effect = PyMongoError("config fail")
    monkeypatch.setattr(cm, "db", db)

    priority = CommunicationManager.get_communication_priority("device_001")

    assert priority == list(CommunicationManager.DEFAULT_PRIORITY)
    assert CommunicationMethod.WIFI in priority


# ===== DB hata dalları: SyncManager =====


def test_check_duplicate_returns_false_on_db_error(monkeypatch):
    """Mükerrer kontrolü okunamazsa False döner (güvenli taraf: tekrar sayma)."""
    db = MagicMock()
    db.sensor_data.find_one.side_effect = PyMongoError("check fail")
    monkeypatch.setattr(cm, "db", db)

    assert SyncManager.check_duplicate("device_001", "pkt_1", "measurement") is False


def test_check_duplicate_unknown_data_type_returns_false():
    """Bilinmeyen data_type için mükerrer kontrolü yapılmaz — False döner."""
    assert SyncManager.check_duplicate("device_001", "pkt_1", "unknown_kind") is False


def test_record_sync_attempt_returns_false_on_db_error(monkeypatch):
    """Sync geçmişi yazılamazsa False döner (akışı engellemez)."""
    db = MagicMock()
    db.sync_history.insert_one.side_effect = PyMongoError("history fail")
    monkeypatch.setattr(cm, "db", db)

    ok = SyncManager.record_sync_attempt(
        "device_001", "farm_1", "sync_1", 3, 0, "success"
    )

    assert ok is False


def test_get_sync_status_returns_safe_defaults_on_db_error(monkeypatch):
    """Sync durumu okunamazsa güvenli varsayılan döner (last_sync=None, pending=0)."""
    db = MagicMock()
    db.sync_history.find_one.side_effect = PyMongoError("status fail")
    monkeypatch.setattr(cm, "db", db)

    status = SyncManager.get_sync_status("device_001")

    assert status["last_sync"] is None
    assert status["pending_data_count"] == 0


# ===== select_connected_method: öncelik + yedek seçim (§4.2) =====


def test_select_connected_method_prefers_priority_order(monkeypatch):
    """Tercih sırasında olan ve bağlı olan yöntem seçilir."""
    db = MagicMock()
    db.communication_config.find_one.return_value = None  # DEFAULT_PRIORITY
    monkeypatch.setattr(cm, "db", db)

    from app.iot.models import ConnectionState

    states = {
        CommunicationMethod.WIFI: ConnectionState.CONNECTED,
        CommunicationMethod.GSM: ConnectionState.CONNECTED,
    }

    # DEFAULT_PRIORITY'da WIFI GSM'den önce gelir.
    selected = CommunicationManager.select_connected_method("device_001", states)
    assert selected == CommunicationMethod.WIFI


def test_select_connected_method_falls_back_to_unlisted(monkeypatch):
    """Tercih listesinde olmayan ama bağlı bir yöntem varsa son çare olarak kullanılır."""
    db = MagicMock()
    # Tercih listesi yalnızca WIFI içersin; WIFI kapalı, GSM açık olsun.
    db.communication_config.find_one.return_value = {
        "device_id": "device_001",
        "priority_order": [CommunicationMethod.WIFI],
    }
    monkeypatch.setattr(cm, "db", db)

    from app.iot.models import ConnectionState

    states = {
        CommunicationMethod.WIFI: ConnectionState.DISCONNECTED,
        CommunicationMethod.GSM: ConnectionState.DEGRADED,
    }

    selected = CommunicationManager.select_connected_method("device_001", states)
    assert selected == CommunicationMethod.GSM


def test_select_connected_method_skips_local_storage(monkeypatch):
    """Tercih listesinde LOCAL_STORAGE atlanır (son çare olarak aşağıda değerlendirilir)."""
    db = MagicMock()
    db.communication_config.find_one.return_value = {
        "device_id": "device_001",
        "priority_order": [
            CommunicationMethod.LOCAL_STORAGE,
            CommunicationMethod.WIFI,
        ],
    }
    monkeypatch.setattr(cm, "db", db)

    from app.iot.models import ConnectionState

    states = {CommunicationMethod.WIFI: ConnectionState.CONNECTED}

    selected = CommunicationManager.select_connected_method("device_001", states)
    assert selected == CommunicationMethod.WIFI


def test_select_connected_method_returns_local_storage_when_all_down(monkeypatch):
    """Hiçbir yöntem bağlı değilse LOCAL_STORAGE döner (veri kuyruğa alınmalı)."""
    db = MagicMock()
    db.communication_config.find_one.return_value = None
    monkeypatch.setattr(cm, "db", db)

    from app.iot.models import ConnectionState

    states = {
        CommunicationMethod.WIFI: ConnectionState.DISCONNECTED,
        CommunicationMethod.GSM: ConnectionState.MODEM_ERROR,
    }

    selected = CommunicationManager.select_connected_method("device_001", states)
    assert selected == CommunicationMethod.LOCAL_STORAGE


def test_select_connected_method_fallback_skips_local_storage(monkeypatch):
    """Tercih listesinde olmayan yöntemler aranırken de LOCAL_STORAGE atlanır.

    `method_states` içinde LOCAL_STORAGE kullanılabilir görünse bile gerçek bir
    aktarım yolu (GSM) tercih edilir; LOCAL_STORAGE yalnızca hiçbir yol
    kalmadığında son çaredir (§8).
    """
    db = MagicMock()
    # Tercih listesi WIFI içeriyor ama WIFI'nin durumu verilmemiş (eşleşme yok).
    db.communication_config.find_one.return_value = {
        "device_id": "device_001",
        "priority_order": [CommunicationMethod.WIFI],
    }
    monkeypatch.setattr(cm, "db", db)

    from app.iot.models import ConnectionState

    # LOCAL_STORAGE sözlükte önce geliyor ve "kullanılabilir" görünüyor.
    states = {
        CommunicationMethod.LOCAL_STORAGE: ConnectionState.CONNECTED,
        CommunicationMethod.GSM: ConnectionState.CONNECTED,
    }

    selected = CommunicationManager.select_connected_method("device_001", states)
    # LOCAL_STORAGE atlandı, gerçek aktarım yolu seçildi.
    assert selected == CommunicationMethod.GSM


def test_is_usable_state_matrix():
    """is_usable_state: yalnızca CONNECTED ve DEGRADED veri taşır (§4.2)."""
    from app.iot.models import ConnectionState

    assert CommunicationManager.is_usable_state(ConnectionState.CONNECTED) is True
    assert CommunicationManager.is_usable_state(ConnectionState.DEGRADED) is True
    assert CommunicationManager.is_usable_state(ConnectionState.DISCONNECTED) is False
    assert CommunicationManager.is_usable_state(ConnectionState.CONNECTING) is False
    assert CommunicationManager.is_usable_state(ConnectionState.MODEM_ERROR) is False


# ===== cleanup_old_buffer_entries: başarı dalı =====


def test_cleanup_old_buffer_entries_returns_deleted_count(monkeypatch):
    """Eski kayıtlar silinebilirse silinen sayı döner."""
    db = MagicMock()
    db.local_buffer.delete_many.return_value = MagicMock(deleted_count=4)
    monkeypatch.setattr(cm, "db", db)

    deleted = CommunicationManager.cleanup_old_buffer_entries(
        "device_001", retention_days=3
    )

    assert deleted == 4
    # Filtre cihaz ve kesim tarihini kullanır.
    args = db.local_buffer.delete_many.call_args[0][0]
    assert args["device_id"] == "device_001"
    assert "$lt" in args["created_at"]


# ===== run_sync_batch: max_records sınırında kırılma (§6) =====


def test_run_sync_batch_breaks_at_max_records(monkeypatch):
    """Kuyrukta max_records'tan fazla kayıt varsa batch o kadarıyla sınırlanır."""
    db = MagicMock()
    monkeypatch.setattr(cm, "db", db)
    monkeypatch.setattr(
        CommunicationManager,
        "get_pending_buffer_data",
        staticmethod(
            lambda device_id, limit=100: [
                {
                    "_id": f"e{i}",
                    "device_id": device_id,
                    "data": {"message_id": f"m{i}", "readings": []},
                    "message_id": f"m{i}",
                    "state": "pending",
                }
                for i in range(10)
            ]
        ),
    )

    sent_sizes = []

    def transport(batch):
        sent_sizes.append(len(batch["messages"]))
        return {
            "results": [{"message_id": f"m{i}", "status": "accepted"} for i in range(2)]
        }

    summary = SyncManager.run_sync_batch(
        "device_001", "farm_1", transport, max_records=2
    )

    assert summary["sent"] == 2
    assert sent_sizes == [2]


# ===== make_failover_transport: bağlantıdan bağımsız köprü (§4.1) =====


def _wire_priority(monkeypatch, order):
    """Bağlantı önceliğini sabitle (get_communication_priority override)."""
    monkeypatch.setattr(
        CommunicationManager,
        "get_communication_priority",
        staticmethod(lambda device_id: order),
    )
    db = MagicMock()
    db.communication_config.find_one.return_value = None
    monkeypatch.setattr(cm, "db", db)


def test_make_failover_transport_carries_server_response(monkeypatch):
    """Başarılı failover'da sunucu yanıtı (results[]) olduğu gibi taşınır."""
    from app.communication.connection_interface import SendResult
    from app.iot.models import ConnectionState

    class _OkAdapter:
        def is_available(self):
            return True

        def get_connection_state(self):
            return ConnectionState.CONNECTED

        def send(self, data, timeout):
            return SendResult.SUCCESS

        def get_last_response(self):
            return {"results": [{"message_id": "m1", "status": "accepted"}]}

    _wire_priority(monkeypatch, [CommunicationMethod.WIFI])
    transport = SyncManager.make_failover_transport(
        {CommunicationMethod.WIFI: _OkAdapter()}
    )

    response = transport(
        {
            "device_id": "device_001",
            "farm_id": "f",
            "sync_id": "s",
            "messages": [{"message_id": "m1"}],
        }
    )

    assert response == {"results": [{"message_id": "m1", "status": "accepted"}]}


def test_make_failover_transport_raises_when_no_connection(monkeypatch):
    """Hiçbir bağlantı gönderemezse OSError yükseltilir (run_sync_batch yeniden kuyruklar)."""
    from app.communication.connection_interface import SendResult
    from app.iot.models import ConnectionState

    class _FailAdapter:
        def is_available(self):
            return False

        def get_connection_state(self):
            return ConnectionState.DISCONNECTED

        def send(self, data, timeout):
            return SendResult.NO_DESTINATION

        def get_last_response(self):
            return None

    _wire_priority(monkeypatch, [CommunicationMethod.WIFI])
    transport = SyncManager.make_failover_transport(
        {CommunicationMethod.WIFI: _FailAdapter()}
    )

    with pytest.raises(OSError):
        transport({"device_id": "device_001", "messages": [{"message_id": "m1"}]})


def test_make_failover_transport_returns_empty_without_response(monkeypatch):
    """Gönderim başarılı ama adaptör yanıt taşımıyorsa boş sözlük döner (§10.2).

    Boş sözlük `run_sync_batch`'te "results" alamayınca güvenli tarafta kalıp
    tüm mesajları yeniden kuyruğa almasını sağlar.
    """
    from app.communication.connection_interface import SendResult
    from app.iot.models import ConnectionState

    class _NoResponseAdapter:
        def is_available(self):
            return True

        def get_connection_state(self):
            return ConnectionState.CONNECTED

        def send(self, data, timeout):
            return SendResult.SUCCESS

        def get_last_response(self):
            return None

    _wire_priority(monkeypatch, [CommunicationMethod.WIFI])
    transport = SyncManager.make_failover_transport(
        {CommunicationMethod.WIFI: _NoResponseAdapter()}
    )

    assert transport({"device_id": "device_001", "messages": []}) == {}


# ===== mark_buffer_synced: DEAD_LETTER'e geçiş (§11, Senaryo J) =====


def test_mark_buffer_synced_schema_error_goes_dead_letter(monkeypatch):
    """Şema/kimlik hatası azami deneme beklemeden DEAD_LETTER'e alınır (Senaryo J)."""
    db = MagicMock()
    db.local_buffer.find_one.return_value = {"_id": "e1", "attempted_sync_count": 0}
    monkeypatch.setattr(cm, "db", db)

    result = CommunicationManager.mark_buffer_synced(
        "e1",
        "device_001",
        successfully_synced=False,
        error="invalid payload",
        error_kind="schema",
    )

    assert result is True
    update = db.local_buffer.update_one.call_args[0][1]
    # Terminal hata: state DEAD_LETTER, next_retry_at None (bir daha denenmez).
    assert update["$set"]["state"] == QueueState.DEAD_LETTER.value
    assert update["$set"]["next_retry_at"] is None
    assert update["$set"]["last_error"] == "invalid payload"


def test_mark_buffer_synced_max_attempts_goes_dead_letter(monkeypatch):
    """Azami deneme aşıldığında (network) da DEAD_LETTER'e alınır."""
    db = MagicMock()
    # Azami denemeye 1 kalmış: bir sonraki deneme eşiği aşar.
    db.local_buffer.find_one.return_value = {
        "_id": "e1",
        "attempted_sync_count": cm.RETRY_MAX_ATTEMPTS,
    }
    monkeypatch.setattr(cm, "db", db)

    result = CommunicationManager.mark_buffer_synced(
        "e1",
        "device_001",
        successfully_synced=False,
        error="timeout",
    )

    assert result is True
    update = db.local_buffer.update_one.call_args[0][1]
    assert update["$set"]["state"] == QueueState.DEAD_LETTER.value
    assert update["$set"]["next_retry_at"] is None


def test_mark_buffer_synced_transient_error_goes_retry_wait(monkeypatch):
    """Geçici ağ hatası RETRY_WAIT'e alınır, next_retry_at ileri tarihli olur."""
    db = MagicMock()
    db.local_buffer.find_one.return_value = {"_id": "e1", "attempted_sync_count": 0}
    monkeypatch.setattr(cm, "db", db)

    result = CommunicationManager.mark_buffer_synced(
        "e1",
        "device_001",
        successfully_synced=False,
        error="socket reset",
        error_kind="network",
    )

    assert result is True
    update = db.local_buffer.update_one.call_args[0][1]
    assert update["$set"]["state"] == QueueState.RETRY_WAIT.value
    # Geçici hata: geri deneme zamanı planlanır.
    assert update["$set"]["next_retry_at"] is not None


# ===== run_sync_batch: max_bytes sınırında kırılma (§6) =====


def test_run_sync_batch_breaks_at_max_bytes(monkeypatch):
    """Büyük kayıtlar max_bytes sınırını aşarsa batch erkenden kırılır."""
    db = MagicMock()
    monkeypatch.setattr(cm, "db", db)

    big_readings = [{"v": 1} for _ in range(200)]
    entries = [
        {
            "_id": f"e{i}",
            "device_id": "device_001",
            "data": {"message_id": f"m{i}", "readings": big_readings},
            "message_id": f"m{i}",
            "state": "pending",
        }
        for i in range(5)
    ]
    monkeypatch.setattr(
        CommunicationManager,
        "get_pending_buffer_data",
        staticmethod(lambda device_id, limit=100: entries),
    )

    sent_sizes = []

    def transport(batch):
        sent_sizes.append(len(batch["messages"]))
        return {
            "results": [
                {"message_id": f"m{i}", "status": "accepted"}
                for i in range(len(batch["messages"]))
            ]
        }

    summary = SyncManager.run_sync_batch(
        "device_001", "farm_1", transport, max_records=10, max_bytes=1200
    )

    # 5 kayıttan fazlası sınırı aştığı için yalnızca birkaçı paketlendi.
    assert 1 <= summary["sent"] < 5
    assert sent_sizes == [summary["sent"]]


def test_run_sync_batch_breaks_at_max_records(monkeypatch):
    """max_records sınırına gelindiğinde batch erkenden kırılır (byte sınırı aşılmasa bile)."""
    db = MagicMock()
    monkeypatch.setattr(cm, "db", db)

    entries = [
        {
            "_id": f"e{i}",
            "device_id": "device_001",
            "data": {"message_id": f"m{i}"},
            "message_id": f"m{i}",
            "state": "pending",
        }
        for i in range(10)
    ]
    monkeypatch.setattr(
        CommunicationManager,
        "get_pending_buffer_data",
        staticmethod(lambda device_id, limit=100: entries),
    )

    sent_sizes = []

    def transport(batch):
        sent_sizes.append(len(batch["messages"]))
        return {
            "results": [
                {"message_id": f"m{i}", "status": "accepted"}
                for i in range(len(batch["messages"]))
            ]
        }

    summary = SyncManager.run_sync_batch(
        "device_001", "farm_1", transport, max_records=3, max_bytes=1_000_000
    )

    # Byte sınırı bol olmasına rağmen yalnızca max_records kadar paketlenir.
    assert summary["sent"] == 3
    assert sent_sizes == [3]


# ===== select_connected_method: durum bilgisine göre yöntem seçimi (§4.2) =====


def test_select_connected_method_prefers_priority_order():
    """Öncelik sırasındaki ilk veri-taşıyabilir (CONNECTED/DEGRADED) yöntem seçilir."""
    states = {
        CommunicationMethod.WIFI: _state("disconnected"),
        CommunicationMethod.GSM: _state("degraded"),
    }

    selected = CommunicationManager.select_connected_method("device_001", states)

    # Wi-Fi kapalı olduğundan GSM (DEGRADED — veri taşır) seçilir.
    assert selected == CommunicationMethod.GSM


def test_select_connected_method_falls_back_to_local_storage():
    """Hiçbir yöntem veri taşıyamıyorsa LOCAL_STORAGE döner (kuyrukta beklet)."""
    states = {
        CommunicationMethod.WIFI: _state("disconnected"),
        CommunicationMethod.GSM: _state("modem_error"),
    }

    selected = CommunicationManager.select_connected_method("device_001", states)

    assert selected == CommunicationMethod.LOCAL_STORAGE


def test_is_usable_state():
    """CONNECTED ve DEGRADED veri taşır; diğer tüm durumlar taşımaz (§4.2)."""
    assert CommunicationManager.is_usable_state(_state("connected")) is True
    assert CommunicationManager.is_usable_state(_state("degraded")) is True

    for unusable in (
        "connecting",
        "disconnected",
        "authentication_failed",
        "modem_error",
        "rate_limited",
        "unknown",
    ):
        assert CommunicationManager.is_usable_state(_state(unusable)) is False


# ===== cleanup_old_buffer_entries: başarı dalı (§retention) =====


def test_cleanup_old_buffer_entries_deletes_old_records(monkeypatch):
    """Saklama süresi geçen kayıtlar silinir; silinen sayı döner."""
    db = MagicMock()
    db.local_buffer.delete_many.return_value = MagicMock(deleted_count=4)
    monkeypatch.setattr(cm, "db", db)

    removed = CommunicationManager.cleanup_old_buffer_entries(
        "device_001", retention_days=7
    )

    assert removed == 4
    # Silme filtresi device_id + cutoff tarih içerir.
    filter_doc = db.local_buffer.delete_many.call_args[0][0]
    assert filter_doc["device_id"] == "device_001"
    assert "created_at" in filter_doc
    assert "$lt" in filter_doc["created_at"]


def test_cleanup_old_buffer_entries_db_error_returns_zero(monkeypatch):
    """DB hatasında hata yutulur, 0 döner (çökmez)."""
    db = MagicMock()
    db.local_buffer.delete_many.side_effect = PyMongoError("boom")
    monkeypatch.setattr(cm, "db", db)

    removed = CommunicationManager.cleanup_old_buffer_entries("device_001")

    assert removed == 0
