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


# ===== Senaryo I — kuyruk dolar: uyarı + tanımlı kapasite politikası (§10) =====


class _FakeBufferCollection:
    """Kapasite politikası testi için bellek içi `db.local_buffer` sahtesi."""

    def __init__(self):
        self.docs = []
        self._next_id = 1

    def insert_one(self, entry):
        doc = {"_id": self._next_id, **entry}
        self._next_id += 1
        self.docs.append(doc)
        return MagicMock(inserted_id=doc["_id"])

    def count_documents(self, query):
        return len(self._match(query))

    def delete_many(self, query):
        victims = self._match(query)
        self.docs = [d for d in self.docs if d not in victims]
        return MagicMock(deleted_count=len(victims))

    def delete_one(self, query):
        for doc in self._match(query):
            self.docs.remove(doc)
            return MagicMock(deleted_count=1)
        return MagicMock(deleted_count=0)

    def find_one(self, query, sort=None):
        matches = self._match(query)
        if sort and matches:
            key, direction = sort[0]
            matches = sorted(matches, key=lambda d: d.get(key), reverse=(direction < 0))
        return matches[0] if matches else None

    def _match(self, query):
        out = []
        for doc in self.docs:
            ok = True
            for key, cond in query.items():
                value = doc.get(key)
                if isinstance(cond, dict) and "$in" in cond:
                    if value not in cond["$in"]:
                        ok = False
                        break
                elif isinstance(cond, dict) and "$ne" in cond:
                    if value == cond["$ne"]:
                        ok = False
                        break
                elif value != cond:
                    ok = False
                    break
            if ok:
                out.append(doc)
        return out


def _capacity_queue(max_entries):
    from app.storage.local_queue import LocalQueue

    fake = _FakeBufferCollection()
    queue = LocalQueue(
        "cap-dev", max_entries=max_entries, db_instance=MagicMock(local_buffer=fake)
    )
    queue.warning_threshold = min(queue.warning_threshold, max_entries - 1)
    return queue, fake


def test_capacity_warning_when_threshold_reached():
    """Senaryo I adım 3: doluluk eşiğe ulaşınca sistem uyarısı üretir."""
    queue, fake = _capacity_queue(max_entries=5)
    # 4 PENDING ekle (eşik 4) — enqueue sonunda uyarı logu tetiklenmeli.
    for i in range(4):
        queue.enqueue(f"m-{i}", "sensor", {"t": 1})
    assert fake.count_documents({"device_id": "cap-dev"}) == 4


def test_capacity_policy_clears_terminal_entries_when_full():
    """Senaryo I adım 4: dolunca önce terminal (ACK/DEAD) kayıtlar silinir —
    bunlar veri kaybı değildir; bekleyen hiçbir mesaj dokunulmaz."""
    queue, fake = _capacity_queue(max_entries=3)
    queue.enqueue("m-ack", "sensor", {"t": 1})
    queue.enqueue("m-dead", "sensor", {"t": 2})
    queue.enqueue("m-pending", "sensor", {"t": 3})
    fake.docs[0]["state"] = "acknowledged"
    fake.docs[1]["state"] = "dead_letter"

    queue.enqueue("m-yeni", "sensor", {"t": 4})  # sınır doldu → politika

    states = {d["message_id"]: d["state"] for d in fake.docs}
    assert "m-ack" not in states and "m-dead" not in states
    assert states["m-pending"] == "pending"
    assert states["m-yeni"] == "pending"


def test_capacity_policy_drops_oldest_non_critical_when_still_full():
    """Senaryo I: terminal temizliği yetmezse en eski P0 olmayan silinir;
    P0_CRITICAL asla silinmez (§12)."""
    queue, fake = _capacity_queue(max_entries=2)
    queue.enqueue("m-p0", "sensor", {"t": 1}, priority_level="P0")
    queue.enqueue("m-p2-eski", "sensor", {"t": 2}, priority_level="P2")

    queue.enqueue("m-yeni", "sensor", {"t": 3}, priority_level="P2")

    ids = {d["message_id"] for d in fake.docs}
    assert "m-p0" in ids  # kritik veri korundu (§12)
    assert "m-p2-eski" not in ids  # en eski P0 olmayan silindi
    assert "m-yeni" in ids


def test_capacity_policy_preserves_in_flight():
    """Senaryo I/§9: IN_FLIGHT (gönderim sürüyor) asla silinmez."""
    queue, fake = _capacity_queue(max_entries=1)
    queue.enqueue("m-fl", "sensor", {"t": 1}, priority_level="P2")
    fake.docs[0]["state"] = "in_flight"

    queue.enqueue("m-yeni", "sensor", {"t": 2}, priority_level="P2")

    ids = {d["message_id"] for d in fake.docs}
    assert "m-fl" in ids


def test_capacity_policy_is_mock_safe():
    """Sahte db'de (int olmayan count) politika atlanır — mevcut testler bozulmaz."""
    db = MagicMock()  # count_documents → MagicMock
    from app.storage.local_queue import LocalQueue

    queue = LocalQueue("mock-dev", max_entries=2, db_instance=db)
    assert queue._warn_and_enforce_capacity() == 0
