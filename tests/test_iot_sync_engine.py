"""Aşama 5 — SyncEngine: kuyruk senkronizasyonu (şartname §10.2, Senaryo A/D/E/F).

`SyncManager.run_sync_batch` kuyruktan öncelikli mesajları alıp BAĞIMSIZ bir
`transport` callback ile gönderir; sunucunun mesaj bazlı yanıtını işler.

Bu testlerde `db` sahte (MagicMock) ve `transport` basit bir lambda'dır —
gerçek ağ/hardware GEREKTİRMEZ (şartname Kural 13/15).
"""

from unittest.mock import MagicMock

from app.iot import comms_manager as cm
from app.iot.comms_manager import CommunicationManager
from app.iot.comms_manager import SyncManager
from app.iot.models import QueueState


def _buffer_entry(entry_id, message_id, priority="P2"):
    """Kuyruk kaydı (get_pending_buffer_data dönüşü gibi)."""
    return {
        "_id": entry_id,
        "device_id": "device_001",
        "data_type": "measurement",
        "data": {"message_id": message_id, "readings": []},
        "message_id": message_id,
        "priority_level": priority,
        "state": QueueState.PENDING.value,
        "attempted_sync_count": 0,
    }


def _patch_db(monkeypatch, pending):
    """db'yi sahtele; get_pending_buffer_data bu listeyi dönsün."""
    db = MagicMock()
    monkeypatch.setattr(cm, "db", db)

    def _get_pending(device_id, limit=100):
        return pending[:limit]

    monkeypatch.setattr(
        CommunicationManager, "get_pending_buffer_data", staticmethod(_get_pending)
    )
    return db


# ===== Senaryo A: normal bağlantı, tam başarı =====


def test_sync_all_accepted(monkeypatch):
    pending = [_buffer_entry("e1", "m1"), _buffer_entry("e2", "m2")]
    db = _patch_db(monkeypatch, pending)

    def transport(batch):
        assert len(batch["messages"]) == 2
        return {
            "results": [
                {"message_id": "m1", "status": "accepted"},
                {"message_id": "m2", "status": "accepted"},
            ]
        }

    summary = SyncManager.run_sync_batch("device_001", "farm_001", transport)
    assert summary["sent"] == 2
    assert summary["acknowledged"] == 2
    assert summary["status"] == "success"


# ===== Senaryo D: sunucu kaydeder ama bazıları mükerrer =====


def test_sync_duplicates_counted(monkeypatch):
    pending = [_buffer_entry("e1", "m1"), _buffer_entry("e2", "m2")]
    _patch_db(monkeypatch, pending)

    def transport(batch):
        return {
            "results": [
                {"message_id": "m1", "status": "accepted"},
                {"message_id": "m2", "status": "duplicate"},
            ]
        }

    summary = SyncManager.run_sync_batch("device_001", "farm_001", transport)
    assert summary["acknowledged"] == 1
    assert summary["duplicates"] == 1
    assert summary["status"] == "success"


# ===== Senaryo E: kısmi başarı =====


def test_sync_partial_success(monkeypatch):
    pending = [
        _buffer_entry("e1", "m1"),
        _buffer_entry("e2", "m2"),
        _buffer_entry("e3", "m3"),
    ]
    _patch_db(monkeypatch, pending)

    def transport(batch):
        return {
            "results": [
                {"message_id": "m1", "status": "accepted"},
                {
                    "message_id": "m2",
                    "status": "rejected",
                    "error_code": "INVALID_SCHEMA",
                },
                {"message_id": "m3", "status": "accepted"},
            ]
        }

    summary = SyncManager.run_sync_batch("device_001", "farm_001", transport)
    assert summary["acknowledged"] == 2
    assert summary["rejected"] == 1
    assert summary["status"] == "partial"


# ===== Senaryo B/F: transport (bağlantı) hatası — tüm batch yeniden planlanır =====


def test_sync_transport_error_requeues_all(monkeypatch):
    pending = [_buffer_entry("e1", "m1"), _buffer_entry("e2", "m2")]
    _patch_db(monkeypatch, pending)

    def transport(batch):
        raise ConnectionError("no route to host")

    summary = SyncManager.run_sync_batch("device_001", "farm_001", transport)
    assert summary["requeued"] == 2
    assert summary["acknowledged"] == 0
    assert summary["status"] == "failed"


# ===== §10.2: yanıtta results[] yoksa hiçbir mesaj kabul sayılmaz =====


def test_sync_missing_results_requeues_all(monkeypatch):
    pending = [_buffer_entry("e1", "m1")]
    _patch_db(monkeypatch, pending)

    def transport(batch):
        return {"status": "ok"}  # results[] yok — güvenilir değil

    summary = SyncManager.run_sync_batch("device_001", "farm_001", transport)
    assert summary["requeued"] == 1
    assert summary["acknowledged"] == 0
    assert summary["status"] == "failed"


def test_sync_non_dict_response_requeues_all(monkeypatch):
    pending = [_buffer_entry("e1", "m1")]
    _patch_db(monkeypatch, pending)

    def transport(batch):
        return "corrupt"  # dict bile değil

    summary = SyncManager.run_sync_batch("device_001", "farm_001", transport)
    assert summary["requeued"] == 1
    assert summary["status"] == "failed"


# ===== Boş kuyruk =====


def test_sync_empty_queue(monkeypatch):
    _patch_db(monkeypatch, [])

    def transport(batch):
        raise AssertionError("transport boş kuyrukta çağrılmamalı")

    summary = SyncManager.run_sync_batch("device_001", "farm_001", transport)
    assert summary["status"] == "empty"
    assert summary["sent"] == 0


# ===== IN_FLIGHT işaretleme (§8.2) =====


def test_sync_marks_in_flight_before_send(monkeypatch):
    pending = [_buffer_entry("e1", "m1")]
    db = _patch_db(monkeypatch, pending)

    def transport(batch):
        # Gönderim öncesi IN_FLIGHT işaretlenmiş olmalı (çökme kurtarma ipucu).
        assert db.local_buffer.update_one.called
        first_set = db.local_buffer.update_one.call_args_list[0][0][1]["$set"]
        assert first_set["state"] == QueueState.IN_FLIGHT.value
        return {"results": [{"message_id": "m1", "status": "accepted"}]}

    SyncManager.run_sync_batch("device_001", "farm_001", transport)


# ===== Beklenmeyen message_id → rejected (sunucu o mesajı görmedi) =====


def test_sync_unknown_message_rejected(monkeypatch):
    pending = [_buffer_entry("e1", "m1")]
    _patch_db(monkeypatch, pending)

    def transport(batch):
        # Sunucu m1'i yanıtlamamış (kaybolmuş) → güvenli tarafta kal.
        return {"results": []}

    summary = SyncManager.run_sync_batch("device_001", "farm_001", transport)
    assert summary["rejected"] == 1
    assert summary["acknowledged"] == 0
