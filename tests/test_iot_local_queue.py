"""Aşama 3 — Kalıcı kuyruk (MongoDB) birim testleri (şartname §8, §10.3, §11).

Kalıcı kuyruk `db.local_buffer` (MongoDB) üzerindedir; SQLite kullanılmaz.
Bu testler sahte (MagicMock) db ile çalışır — gerçek MongoDB gerektirmez.

Kapsam:
- Durum makinesi geçişleri (PENDING → RETRY_WAIT / DEAD_LETTER, §8.2)
- Üstel backoff + jitter (§11)
- Kimlik/şema hatasının ağ hatasından ayrılması (Senaryo J)
- Başarılı gönderimde ACK + fiziksel silme (§10.3)
- Geriye dönük uyumluluk (eski buffer API'si bozulmaz)
"""

from datetime import datetime
from unittest.mock import MagicMock

from app.iot import comms_manager as cm
from app.iot.comms_manager import RETRY_MAX_ATTEMPTS
from app.iot.comms_manager import RETRY_MAX_SECONDS
from app.iot.comms_manager import CommunicationManager
from app.iot.comms_manager import compute_backoff_seconds
from app.iot.models import Priority
from app.iot.models import QueueState

# ===== Üstel backoff (§11) =====


def test_backoff_increases_with_attempt():
    """Bekleme her denemede artar (üstel)."""
    b0 = compute_backoff_seconds(0, jitter_ratio=0.0)
    b1 = compute_backoff_seconds(1, jitter_ratio=0.0)
    b3 = compute_backoff_seconds(3, jitter_ratio=0.0)
    assert b1 > b0
    assert b3 > b1


def test_backoff_capped_at_max():
    """Çok yüksek denemede bekleme azami sınırı aşmaz."""
    b = compute_backoff_seconds(100, jitter_ratio=0.0)
    assert b <= RETRY_MAX_SECONDS


def test_backoff_jitter_positive():
    """Jitter bekleme süresine eklenir (thundering herd önleme, Senaryo L)."""
    base = compute_backoff_seconds(3, jitter_ratio=0.0)
    with_jitter = compute_backoff_seconds(3, jitter_ratio=0.5)
    assert with_jitter >= base


def test_backoff_always_positive():
    """Bekleme her zaman > 0 (hemen döngüye girme)."""
    for a in range(0, 10):
        assert compute_backoff_seconds(a) > 0


# ===== buffer_offline_data: yeni alanlar (§8.2) =====


def _fresh_mock_db():
    db = MagicMock()
    db.local_buffer.insert_one.return_value = MagicMock(inserted_id="entry-1")
    return db


def test_buffer_sets_pending_state(monkeypatch):
    """Yeni kuyruk kaydı PENDING durumuyla başlar."""
    db = _fresh_mock_db()
    monkeypatch.setattr(cm, "db", db)
    CommunicationManager.buffer_offline_data(
        device_id="d1", farm_id="f1", data_type="measurement", data={"x": 1}
    )
    entry = db.local_buffer.insert_one.call_args[0][0]
    assert entry["state"] == QueueState.PENDING.value


def test_buffer_derives_message_id_from_packet_id(monkeypatch):
    """data içindeki packet_id mesaj kimliği olarak korunur (§9 idempotency)."""
    db = _fresh_mock_db()
    monkeypatch.setattr(cm, "db", db)
    CommunicationManager.buffer_offline_data(
        device_id="d1",
        farm_id="f1",
        data_type="measurement",
        data={"packet_id": "packet-xyz"},
    )
    entry = db.local_buffer.insert_one.call_args[0][0]
    assert entry["message_id"] == "packet-xyz"


def test_buffer_derives_priority_event_p0_measurement_p2(monkeypatch):
    """event→P0, measurement→P2 önceliği türetilir (§5)."""
    db = _fresh_mock_db()
    monkeypatch.setattr(cm, "db", db)
    CommunicationManager.buffer_offline_data(
        device_id="d1", farm_id="f1", data_type="event", data={"e": 1}
    )
    ev = db.local_buffer.insert_one.call_args[0][0]
    assert ev["priority_level"] == Priority.P0_CRITICAL.value

    CommunicationManager.buffer_offline_data(
        device_id="d1", farm_id="f1", data_type="measurement", data={"m": 1}
    )
    meas = db.local_buffer.insert_one.call_args[0][0]
    assert meas["priority_level"] == Priority.P2_MEASUREMENT.value


def test_buffer_backward_compat_priority_int(monkeypatch):
    """Eski `priority: int` imzası hâlâ çalışır (geriye dönük uyumluluk)."""
    db = _fresh_mock_db()
    monkeypatch.setattr(cm, "db", db)
    CommunicationManager.buffer_offline_data(
        device_id="d1",
        farm_id="f1",
        data_type="event",
        data={"e": 1},
        priority=1,
    )
    entry = db.local_buffer.insert_one.call_args[0][0]
    assert entry["priority"] == 1


# ===== mark_buffer_synced: durum geçişleri (§8.2, §11) =====


def _db_with_entry(attempts=0):
    """find_one mevcut bir kayıt dönsün; update/delete izlensin."""
    db = MagicMock()
    db.local_buffer.find_one.return_value = {
        "_id": "entry-1",
        "attempted_sync_count": attempts,
        "device_id": "d1",
    }
    return db


def test_mark_synced_success_acknowledges_then_deletes(monkeypatch):
    """Başarılı gönderim: önce ACKNOWLEDGED, sonra fiziksel silme (§10.3)."""
    db = _db_with_entry()
    monkeypatch.setattr(cm, "db", db)
    ok = CommunicationManager.mark_buffer_synced(
        "entry-1", "d1", successfully_synced=True
    )
    assert ok is True
    # İlk update ACKNOWLEDGED işaretledi mi?
    first_update = db.local_buffer.update_one.call_args_list[0][0][1]["$set"]
    assert first_update["state"] == QueueState.ACKNOWLEDGED.value
    assert "acknowledged_at" in first_update
    # Sonra fiziksel silindi.
    db.local_buffer.delete_one.assert_called_once()


def test_mark_synced_fail_sets_retry_wait_with_backoff(monkeypatch):
    """Geçici hata: state=RETRY_WAIT, next_retry_at gelecekte (§11)."""
    db = _db_with_entry(attempts=0)
    monkeypatch.setattr(cm, "db", db)
    CommunicationManager.mark_buffer_synced(
        "entry-1",
        "d1",
        successfully_synced=False,
        error="timeout",
        error_kind="network",
    )
    update = db.local_buffer.update_one.call_args[0][1]["$set"]
    assert update["state"] == QueueState.RETRY_WAIT.value
    assert update["next_retry_at"] is not None
    assert update["next_retry_at"] > datetime.utcnow()
    assert update["last_error"] == "timeout"
    # Silinmedi.
    db.local_buffer.delete_one.assert_not_called()


def test_mark_synced_auth_error_goes_dead_letter(monkeypatch):
    """Kimlik doğrulama hatası ağ kesintisinden ayrılır: erken DEAD_LETTER
    (Senaryo J — anlamsız tekrar yapılmaz)."""
    db = _db_with_entry(attempts=0)
    monkeypatch.setattr(cm, "db", db)
    CommunicationManager.mark_buffer_synced(
        "entry-1",
        "d1",
        successfully_synced=False,
        error="401 unauthorized",
        error_kind="auth",
    )
    update = db.local_buffer.update_one.call_args[0][1]["$set"]
    assert update["state"] == QueueState.DEAD_LETTER.value
    # Terminal: next_retry_at temizlenir.
    assert update["next_retry_at"] is None


def test_mark_synced_schema_error_goes_dead_letter(monkeypatch):
    """Kalıcı şema hatası da erken DEAD_LETTER (§11 — sonsuz tekrar yok)."""
    db = _db_with_entry(attempts=0)
    monkeypatch.setattr(cm, "db", db)
    CommunicationManager.mark_buffer_synced(
        "entry-1",
        "d1",
        successfully_synced=False,
        error="bad schema",
        error_kind="schema",
    )
    update = db.local_buffer.update_one.call_args[0][1]["$set"]
    assert update["state"] == QueueState.DEAD_LETTER.value


def test_mark_synced_max_attempts_goes_dead_letter(monkeypatch):
    """Azami deneme aşılınca DEAD_LETTER (§11)."""
    db = _db_with_entry(attempts=RETRY_MAX_ATTEMPTS - 1)
    monkeypatch.setattr(cm, "db", db)
    CommunicationManager.mark_buffer_synced(
        "entry-1",
        "d1",
        successfully_synced=False,
        error="still failing",
        error_kind="network",
    )
    update = db.local_buffer.update_one.call_args[0][1]["$set"]
    assert update["state"] == QueueState.DEAD_LETTER.value


def test_mark_synced_increments_attempt_count(monkeypatch):
    """Her başarısızlıkta attempted_sync_count artar."""
    db = _db_with_entry(attempts=2)
    monkeypatch.setattr(cm, "db", db)
    CommunicationManager.mark_buffer_synced(
        "entry-1", "d1", successfully_synced=False, error="x", error_kind="network"
    )
    inc = db.local_buffer.update_one.call_args[0][1]["$inc"]
    assert inc["attempted_sync_count"] == 1


def test_mark_synced_dead_letter_not_deleted(monkeypatch):
    """DEAD_LETTER kayıt sessizce silinmez (operatör incelemesi için kalır)."""
    db = _db_with_entry(attempts=RETRY_MAX_ATTEMPTS)
    monkeypatch.setattr(cm, "db", db)
    CommunicationManager.mark_buffer_synced(
        "entry-1", "d1", successfully_synced=False, error="x", error_kind="network"
    )
    db.local_buffer.delete_one.assert_not_called()
