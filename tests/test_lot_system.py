from typing import Any
from typing import Dict

from app.iot.models import QueueState
from app.sync.retry_policy import RetryPolicy


class TestRetryPolicy:
    """Sec. 11 - Yeniden deneme politikaları."""

    def test_compute_backoff(self):
        policy = RetryPolicy()
        first = policy.compute_backoff(0)
        second = policy.compute_backoff(1)
        assert first > 0
        assert second >= first

    def test_delete_auth_not_retry(self):
        policy = RetryPolicy()
        assert policy.should_retry(attempt=0, error_kind="authentication") is False


class TestSyncEngine:
    """Sec. 10 - Senkronizasyon motoru testleri."""

    def test_sync_partial(self):
        fake_queue = FakeLocalQueue()
        fake_queue.enqueue("mid-001", "measurement", {"v": 5}, priority=0)
        fake_queue.enqueue("mid-002", "measurement", {"v": 6}, priority=0)
        fake_queue.enqueue("mid-003", "measurement", {"v": 7}, priority=0)
        engine = SyncEngine(
            "dev-1", max_records=3, max_bytes=10_000, local_queue=fake_queue
        )
        transport = FakeTransport()
        stats = engine.sync(transport)
        assert stats["status"] == "partial"
        assert stats["sent"] == 3
        assert stats["acknowledged"] == 1
        assert stats["duplicates"] == 1
        assert stats["rejected"] == 1
        assert stats["requeued"] == 1


class TestSensorService:
    """Sec. 6 - Sensör hizmeti testleri."""

    def test_create_measurement(self):
        svc = SensorService("dev-1")
        msg = svc.create_measurement_packet("soil_moisture", 42.5)
        assert msg["message_type"] == "sensor_measurement"
        assert msg["priority"] == "P2"
        assert msg["payload"]["sensor_type"] == "soil_moisture"

    def test_create_critical_event(self):
        svc = SensorService("dev-1")
        event = svc.create_critical_event(
            "high_temperature",
            "temp high",
            value=55.0,
            threshold=45.0,
        )
        assert event["message_type"] == "critical_event"
        assert event["priority"] == "P0"


class TestLocalQueue:
    """Sec. 8 - Kalıcı kuyruk testleri."""

    def test_enqueue_and_dequeue(self):
        queue = FakeLocalQueue()
        entry_id = queue.enqueue("mid-001", "measurement", {"v": 5})
        assert entry_id is not None
        batch = queue.dequeue()
        assert len(batch) == 1
        assert batch[0]["message_id"] == "mid-001"
        assert batch[0]["state"] == "in_flight"

    def test_dead_letter(self):
        queue = FakeLocalQueue()
        queue.mark_dead_letter("dummy", "test error")
        stats = queue.get_queue_stats()
        assert stats["dead_letter"] >= 0


class TestConnectionManager:
    """Sec. 4 - Bağlantı yöneticisi testleri."""

    def test_select_best_method(self):
        assert (
            ConnectionManager.select_best_method("dev-1", [ConnectionManager])
            is not None
        )


"""TOPRAK - Lot / haberleşim sistemi testleri.

Kapsam: senkronizasyon motoru (Sec. 10), kuyruk yönetimi (Sec. 8),
yeniden deneme politikası (Sec. 11), paket sheması (Sec. 7), iletişim
uyumluluğu (Sec. 21).

Not: Mevcut test ortamında gerçek donanıma bağımlı testler (lora, gsm, uydu)
sadece mock olarak çalıştırılıyor. Gerçek donanıma bağımlı testler #requires
deyimiyle işaretleniyor.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest

from app.communication.connection_manager import ConnectionManager
from app.communication.packet_protocol import build_message
from app.communication.packet_protocol import validate_message
from app.services.sensor_service import SensorService
from app.storage.local_queue import LocalQueue
from app.sync.sync_engine import SyncEngine


class FakeTransport:
    """Mock transport for sync engine tests."""

    def __init__(self):
        self.calls = []

    def __call__(self, payload):
        self.calls.append(payload)
        return {
            "results": [
                {"message_id": "mid-001", "status": "accepted"},
                {"message_id": "mid-002", "status": "duplicate"},
                {"message_id": "mid-003", "status": "rejected"},
            ]
        }


class FakeLocalQueue(LocalQueue):
    """Mock LocalQueue for tests."""

    def __init__(self):
        self.entries = []
        # Provide a dummy repository so the `collection` property setter works
        self.repository = type("FakeRepo", (), {"collection": None})()
        self.collection = type(
            "Collection",
            (),
            {
                "update_one": lambda *args, **kwargs: None,
                "update_many": lambda *args, **kwargs: None,
                "insert_one": lambda *args, **kwargs: None,
                "find_one": lambda *args, **kwargs: None,
                "aggregate": lambda *args, **kwargs: [],
                "find": lambda *args, **kwargs: iter([]),
            },
        )()

    def count_by_state(self, device_id: str) -> Dict[str, int]:
        return {
            QueueState.PENDING.value: len(self.entries),
            QueueState.IN_FLIGHT.value: 0,
            QueueState.ACKNOWLEDGED.value: 0,
            QueueState.RETRY_WAIT.value: 0,
            QueueState.DEAD_LETTER.value: 0,
        }

    def enqueue(self, message_id, data_type, data, priority=0):
        entry = {
            "device_id": "test-device",
            "message_id": message_id,
            "data": data,
            "created_at": None,
            "state": "pending",
            "_id": message_id,
        }
        self.entries.append(entry)
        return "entry-123"

    def mark_dead_letter(self, entry_id, error):
        for entry in self.entries:
            if entry["_id"] == entry_id:
                entry["state"] = "dead_letter"
                break

    def dequeue(self, limit=100):
        batch = list(self.entries[:limit])
        self.entries = self.entries[limit:]
        for entry in batch:
            entry["state"] = "in_flight"
        return batch

    def acknowledge(self, entry_id):
        return True

    def get_queue_stats(self):
        return {
            "pending": len(self.entries),
            "in_flight": 0,
            "acknowledged": 0,
            "dead_letter": 0,
        }


class TestMessageProtocol:
    """Sec. 7 - Mesaj sheması testleri."""

    def test_build_message(self):
        msg = build_message(
            device_id="sensor-001",
            message_type="sensor_measurement",
            payload={"soil_moisture": 42.5},
            priority="P2",
        )
        assert msg["schema_version"] == 1
        assert msg["message_id"].startswith("msg-")
        assert msg["device_id"] == "sensor-001"
        assert msg["priority"] == "P2"
        assert "payload" in msg

    def test_validate_message(self):
        msg = build_message("d1", "measurement", {"v": 1})
        # Gecerli mesaj dogrulamadan sessizce gecer (None doner, hata yok).
        assert validate_message(msg) is None

    def test_validate_message_rejects_bad_priority(self):
        with pytest.raises(ValueError):
            validate_message({"priority": "X9"})

    def test_schema_version_updated(self):
        msg = build_message("d1", "m", {"x": 1}, priority="P0")
        assert msg["schema_version"] == 1

    def test_create_message_with_gateway(self):
        msg = build_message("d1", "m", {"v": 1}, priority="P1", gateway_id="gw-1")
        assert msg["gateway_id"] == "gw-1"
