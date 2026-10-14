"""
ESP32 Haberleşme Sistemi Test Dosyası.
API endpoints, offline buffering, synchronization logic'ini test eder.
"""

from datetime import datetime
from datetime import timedelta
from unittest.mock import MagicMock
from unittest.mock import patch

import pytest
from bson import ObjectId

# Mock Flask app setup
from flask import Flask
from pymongo.errors import DuplicateKeyError
from pymongo.errors import PyMongoError

from app.iot.comms_api import iot_bp
from app.iot.comms_manager import CommunicationManager
from app.iot.comms_manager import SyncManager
from app.iot.models import CommunicationMethod


@pytest.fixture
def app():
    """Test Flask uygulaması."""
    app = Flask(__name__)
    app.config["TESTING"] = True
    app.register_blueprint(iot_bp)
    return app


@pytest.fixture
def client(app):
    """Test client."""
    return app.test_client()


@pytest.fixture
def mock_db():
    """Mock MongoDB."""
    mock = MagicMock()
    mock.sensor_data = MagicMock()
    mock.critical_events = MagicMock()
    mock.devices = MagicMock()
    mock.local_buffer = MagicMock()
    mock.sync_history = MagicMock()
    return mock


# ===== API ENDPOINT TESTLERI =====


class TestMeasurementEndpoint:
    """Normal ölçüm endpoint testleri."""

    @patch("app.core.security.verify_device_token")
    @patch("app.iot.comms_api.db")
    def test_record_measurement_success(self, mock_db, mock_verify, client):
        """Başarılı ölçüm kaydı."""
        mock_verify.return_value = {"device_id": "device_001", "farm_id": "farm_001"}
        mock_db.sensor_data.insert_one.return_value = MagicMock(inserted_id=ObjectId())

        measurement_data = {
            "timestamp": datetime.utcnow().isoformat(),
            "readings": [
                {
                    "sensor_type": "temperature",
                    "value": 25.5,
                    "unit": "°C",
                    "timestamp": datetime.utcnow().isoformat(),
                }
            ],
            "battery_level": 85,
            "firmware_version": "1.0.0",
        }

        response = client.post(
            "/api/iot/measurements",
            json=measurement_data,
            headers={"device-token": "valid-device-token"},
        )

        assert response.status_code == 201
        body = response.get_json()
        assert body["status"] == "success"
        assert mock_db.sensor_data.insert_one.called

        saved = mock_db.sensor_data.insert_one.call_args[0][0]
        assert saved["device_id"] == "device_001"
        assert saved["farm_id"] == "farm_001"
        assert saved["packet_type"] == "measurement"
        print(f"✓ Measurement recorded: {body['id']}")

    @patch("app.core.security.verify_device_token")
    @patch("app.iot.comms_api.db")
    def test_record_measurement_missing_timestamp(self, mock_db, mock_verify, client):
        """Eksik timestamp'i test et."""
        mock_verify.return_value = {"device_id": "device_001", "farm_id": "farm_001"}

        measurement_data = {
            "readings": [{"sensor_type": "temperature", "value": 25.5, "unit": "°C"}]
        }

        response = client.post(
            "/api/iot/measurements",
            json=measurement_data,
            headers={"device-token": "valid-device-token"},
        )

        # Eksik timestamp zarif şekilde reddedilmeli
        assert response.status_code == 400
        assert response.get_json()["status"] == "error"
        assert not mock_db.sensor_data.insert_one.called
        print("✓ Missing timestamp rejected gracefully")


class TestCriticalEventEndpoint:
    """Kritik event endpoint testleri."""

    @patch("app.services.websocket.socketio")
    @patch("app.core.security.verify_device_token")
    @patch("app.iot.comms_api.db")
    def test_record_critical_event_success(
        self, mock_db, mock_verify, mock_socketio, client
    ):
        """Başarılı kritik event kaydı."""
        mock_verify.return_value = {"device_id": "device_001", "farm_id": "farm_001"}
        mock_db.critical_events.insert_one.return_value = MagicMock(
            inserted_id=ObjectId()
        )

        event_data = {
            "event_type": "high_temperature",
            "severity": "critical",
            "timestamp": datetime.utcnow().isoformat(),
            "sensor_type": "temperature",
            "value": 45.0,
            "threshold": 40.0,
            "message": "Kritik sıcaklık: 45°C",
        }

        response = client.post(
            "/api/iot/events/critical",
            json=event_data,
            headers={"device-token": "valid-device-token"},
        )

        assert response.status_code == 201
        body = response.get_json()
        assert body["status"] == "success"
        assert mock_db.critical_events.insert_one.called
        assert mock_socketio.emit.called
        print(f"✓ Critical event recorded and emitted: {body['id']}")

    @patch("app.services.websocket.socketio")
    @patch("app.core.security.verify_device_token")
    @patch("app.iot.comms_api.db")
    def test_record_critical_event_with_location(
        self, mock_db, mock_verify, mock_socketio, client
    ):
        """Konum bilgisiyle kritik event."""
        mock_verify.return_value = {"device_id": "device_001", "farm_id": "farm_001"}
        mock_db.critical_events.insert_one.return_value = MagicMock(
            inserted_id=ObjectId()
        )

        event_data = {
            "event_type": "sensor_disconnected",
            "severity": "critical",
            "timestamp": datetime.utcnow().isoformat(),
            "message": "Sensör bağlantısı koptu",
            "location": {"lat": 39.9, "lon": 32.8},
        }

        response = client.post(
            "/api/iot/events/critical",
            json=event_data,
            headers={"device-token": "valid-device-token"},
        )

        assert response.status_code == 201
        saved = mock_db.critical_events.insert_one.call_args[0][0]
        assert saved["location"] == {"lat": 39.9, "lon": 32.8}
        print("✓ Critical event with location recorded")


class TestSyncEndpoint:
    """Toplu senkronizasyon endpoint testleri."""

    @patch("app.core.security.verify_device_token")
    @patch("app.iot.comms_api.db")
    def test_sync_batch_data_success(self, mock_db, mock_verify, client):
        """Başarılı toplu senkronizasyon."""
        mock_verify.return_value = {"device_id": "device_001", "farm_id": "farm_001"}
        mock_db.sensor_data.insert_one.return_value = MagicMock(inserted_id=ObjectId())
        mock_db.critical_events.insert_one.return_value = MagicMock(
            inserted_id=ObjectId()
        )

        sync_data = {
            "measurements": [
                {
                    "packet_id": "pkt_001",
                    "timestamp": datetime.utcnow().isoformat(),
                    "readings": [
                        {
                            "sensor_type": "temperature",
                            "value": 25.0,
                            "unit": "°C",
                            "timestamp": datetime.utcnow().isoformat(),
                        }
                    ],
                }
            ],
            "events": [
                {
                    "event_id": "evt_001",
                    "event_type": "high_temperature",
                    "severity": "warning",
                    "timestamp": datetime.utcnow().isoformat(),
                    "message": "Sıcaklık yükseltildi",
                }
            ],
        }

        response = client.post(
            "/api/iot/sync",
            json=sync_data,
            headers={"device-token": "valid-device-token"},
        )

        assert response.status_code == 200
        body = response.get_json()
        assert body["status"] == "success"
        assert body["processed_measurements"] == 1
        assert body["processed_events"] == 1
        assert body["failed_ids"] == []
        assert mock_db.sync_history.insert_one.called
        print(f"✓ Sync batch processed: {body['sync_id']}")

    @patch("app.core.security.verify_device_token")
    @patch("app.iot.comms_api.db")
    def test_sync_with_failed_entries(self, mock_db, mock_verify, client):
        """Başarısız girdilerle senkronizasyon."""
        mock_verify.return_value = {"device_id": "device_001", "farm_id": "farm_001"}
        mock_db.sensor_data.insert_one.side_effect = [
            MagicMock(inserted_id=ObjectId()),
            PyMongoError("Insert failed"),
        ]

        sync_data = {
            "measurements": [
                {
                    "packet_id": "pkt_001",
                    "timestamp": datetime.utcnow().isoformat(),
                    "readings": [],
                },
                {
                    "packet_id": "pkt_002",
                    "timestamp": datetime.utcnow().isoformat(),
                    "readings": [],
                },
            ],
            "events": [],
        }

        response = client.post(
            "/api/iot/sync",
            json=sync_data,
            headers={"device-token": "valid-device-token"},
        )

        assert response.status_code == 200
        body = response.get_json()
        assert body["processed_measurements"] == 1
        assert body["failed_ids"] == ["pkt_002"]
        assert mock_db.sync_history.insert_one.called
        print("✓ Partial sync handled: failed_ids=%s" % body["failed_ids"])

    @patch("app.core.security.verify_device_token")
    @patch("app.iot.comms_api.db")
    def test_sync_duplicate_measurement_counted(self, mock_db, mock_verify, client):
        """Mükerrer ölçüm (message_id zaten kayıtlı) 'duplicate' sayılır (§9, Senaryo D).

        Yeniden gönderim yeni ölçüm üRETMEZ ama istemci için kabul sayılır:
        `processed_measurements` artar, `results` alanında "duplicate" döner.
        """
        mock_verify.return_value = {"device_id": "device_001", "farm_id": "farm_001"}
        mock_db.sensor_data.insert_one.side_effect = DuplicateKeyError("dup key")

        sync_data = {
            "measurements": [
                {
                    "packet_id": "pkt_001",
                    "timestamp": datetime.utcnow().isoformat(),
                    "readings": [],
                }
            ],
            "events": [],
        }

        response = client.post(
            "/api/iot/sync",
            json=sync_data,
            headers={"device-token": "valid-device-token"},
        )

        assert response.status_code == 200
        body = response.get_json()
        # Mükerrer kabul sayılır: failed_ids boş, processed_measurements 1.
        assert body["processed_measurements"] == 1
        assert body["failed_ids"] == []
        # Kimlik packet_id'den çıkarılır (§7 geri uyumluluk).
        assert body["results"] == [{"message_id": "pkt_001", "status": "duplicate"}]

    @patch("app.core.security.verify_device_token")
    @patch("app.iot.comms_api.db")
    def test_sync_duplicate_event_counted(self, mock_db, mock_verify, client):
        """Mükerrer olay da 'duplicate' sayılır; istemci için kabuldür."""
        mock_verify.return_value = {"device_id": "device_001", "farm_id": "farm_001"}
        mock_db.critical_events.insert_one.side_effect = DuplicateKeyError("dup key")

        sync_data = {
            "measurements": [],
            "events": [
                {
                    "event_id": "evt_001",
                    "event_type": "high_temperature",
                    "severity": "warning",
                    "timestamp": datetime.utcnow().isoformat(),
                }
            ],
        }

        response = client.post(
            "/api/iot/sync",
            json=sync_data,
            headers={"device-token": "valid-device-token"},
        )

        assert response.status_code == 200
        body = response.get_json()
        assert body["processed_events"] == 1
        assert body["failed_ids"] == []
        # Kimlik event_id'den çıkarılır (§7 geri uyumluluk).
        assert body["results"] == [{"message_id": "evt_001", "status": "duplicate"}]

    @patch("app.core.security.verify_device_token")
    @patch("app.iot.comms_api.db")
    def test_sync_event_rejected_on_schema_error(self, mock_db, mock_verify, client):
        """Şema hatası veren olay rejected sayılır ve failed_ids'e eklenir."""
        mock_verify.return_value = {"device_id": "device_001", "farm_id": "farm_001"}
        mock_db.critical_events.insert_one.side_effect = PyMongoError("bad event")

        sync_data = {
            "measurements": [],
            "events": [
                {
                    "event_id": "evt_001",
                    "event_type": "high_temperature",
                    "severity": "warning",
                    "timestamp": datetime.utcnow().isoformat(),
                }
            ],
        }

        response = client.post(
            "/api/iot/sync",
            json=sync_data,
            headers={"device-token": "valid-device-token"},
        )

        assert response.status_code == 200
        body = response.get_json()
        assert body["processed_events"] == 0
        assert body["failed_ids"] == ["evt_001"]
        # Kısmi başarı: reddedilen mesaj rejected sayılır, gerekçe error_code ile
        # bildirilir (§13.1 — `_result` alan adı `error_code`).
        assert body["results"][0]["status"] == "rejected"
        assert body["results"][0]["error_code"] == "INVALID_SCHEMA"

    @patch("app.core.security.verify_device_token")
    @patch("app.iot.comms_api.db")
    def test_sync_history_write_failure_returns_400(self, mock_db, mock_verify, client):
        """sync_history yazımı PyMongoError verirse dış except 400 döner."""
        mock_verify.return_value = {"device_id": "device_001", "farm_id": "farm_001"}
        mock_db.sensor_data.insert_one.return_value = MagicMock(inserted_id=ObjectId())
        mock_db.sync_history.insert_one.side_effect = PyMongoError("history down")

        sync_data = {
            "measurements": [
                {
                    "packet_id": "pkt_001",
                    "timestamp": datetime.utcnow().isoformat(),
                    "readings": [],
                }
            ],
            "events": [],
        }

        response = client.post(
            "/api/iot/sync",
            json=sync_data,
            headers={"device-token": "valid-device-token"},
        )

        assert response.status_code == 400
        assert response.get_json()["status"] == "error"


# ===== OFFLINE BUFFER TESTLERI =====


class TestOfflineBuffer:
    """Offline tampolu test'leri."""

    @patch("app.iot.comms_manager.db")
    def test_buffer_offline_data_normal(self, mock_db):
        """Normal ölçümü tamponla."""
        mock_db.local_buffer.insert_one.return_value.inserted_id = ObjectId()

        data = {
            "packet_id": "pkt_001",
            "readings": [{"sensor_type": "temperature", "value": 25.0}],
        }

        buffer_id = CommunicationManager.buffer_offline_data(
            device_id="device_001",
            farm_id="farm_001",
            data_type="measurement",
            data=data,
            priority=0,
        )

        assert mock_db.local_buffer.insert_one.called
        print(f"✓ Normal measurement buffered: {buffer_id}")

    @patch("app.iot.comms_manager.db")
    def test_buffer_offline_data_critical(self, mock_db):
        """Kritik event'i tamponla (yüksek öncelik)."""
        mock_db.local_buffer.insert_one.return_value.inserted_id = ObjectId()

        data = {
            "event_id": "evt_001",
            "event_type": "high_temperature",
            "message": "Acil!",
        }

        buffer_id = CommunicationManager.buffer_offline_data(
            device_id="device_001",
            farm_id="farm_001",
            data_type="event",
            data=data,
            priority=1,  # Kritik
        )

        assert mock_db.local_buffer.insert_one.called
        print(f"✓ Critical event buffered with high priority: {buffer_id}")

    @patch("app.iot.comms_manager.db")
    def test_get_pending_buffer_data(self, mock_db):
        """Bekleyen tamponda tutulan verileri getir."""
        mock_db.local_buffer.find.return_value.sort.return_value.limit.return_value = [
            {
                "_id": ObjectId(),
                "device_id": "device_001",
                "data_type": "event",
                "priority": 1,
                "created_at": datetime.utcnow(),
            },
            {
                "_id": ObjectId(),
                "device_id": "device_001",
                "data_type": "measurement",
                "priority": 0,
                "created_at": datetime.utcnow(),
            },
        ]

        pending = CommunicationManager.get_pending_buffer_data("device_001")
        assert len(pending) == 2
        assert pending[0]["priority"] == 1  # Kritik önce
        print(f"✓ Retrieved {len(pending)} pending items (critical first)")

    @patch("app.iot.comms_manager.db")
    def test_buffer_stats(self, mock_db):
        """Tamponu istatistikleri getir."""
        mock_db.local_buffer.find.return_value = [
            {
                "priority": 1,
                "created_at": datetime.utcnow() - timedelta(hours=2),
            },
            {
                "priority": 1,
                "created_at": datetime.utcnow() - timedelta(hours=1),
            },
            {
                "priority": 0,
                "created_at": datetime.utcnow() - timedelta(hours=0.5),
            },
        ]

        stats = CommunicationManager.get_buffer_stats("device_001")
        assert stats["total_pending"] == 3
        assert stats["critical_events"] == 2
        assert stats["normal_measurements"] == 1
        print(f"✓ Buffer stats: {stats}")


# ===== HABERLEŞME YÖNTEMİ SEÇİMİ =====


class TestCommunicationMethodSelection:
    """Haberleşme yöntemi seçim logic'i testleri."""

    @patch("app.iot.comms_manager.db")
    def test_select_wifi_preferred(self, mock_db):
        """WiFi mevcut ise seç."""
        mock_db.communication_config.find_one.return_value = {
            "priority_order": [
                CommunicationMethod.WIFI,
                CommunicationMethod.GSM,
                CommunicationMethod.LORA,
            ]
        }

        available = [CommunicationMethod.WIFI, CommunicationMethod.GSM]
        selected = CommunicationManager.select_best_method("device_001", available)

        assert selected == CommunicationMethod.WIFI
        print(f"✓ Selected WiFi (preferred method)")

    @patch("app.iot.comms_manager.db")
    def test_select_gsm_fallback(self, mock_db):
        """WiFi yoksa GSM'e düş."""
        mock_db.communication_config.find_one.return_value = {
            "priority_order": [
                CommunicationMethod.WIFI,
                CommunicationMethod.GSM,
                CommunicationMethod.LORA,
            ]
        }

        available = [CommunicationMethod.GSM, CommunicationMethod.LORA]
        selected = CommunicationManager.select_best_method("device_001", available)

        assert selected == CommunicationMethod.GSM
        print(f"✓ Fallback to GSM (WiFi unavailable)")

    @patch("app.iot.comms_manager.db")
    def test_select_local_storage_last_resort(self, mock_db):
        """Hiçbir dış bağlantı yoksa yerel depolama."""
        mock_db.communication_config.find_one.return_value = {
            "priority_order": [
                CommunicationMethod.WIFI,
                CommunicationMethod.GSM,
            ]
        }

        available = []  # Hiçbir bağlantı yok
        selected = CommunicationManager.select_best_method("device_001", available)

        assert selected == CommunicationMethod.LOCAL_STORAGE
        print(f"✓ Last resort: Local storage (no connectivity)")


# ===== SYNC LOGIC TESTLERI =====


class TestSyncLogic:
    """Senkronizasyon logic'i testleri."""

    @patch("app.iot.comms_manager.db")
    def test_check_duplicate_measurement(self, mock_db):
        """Duplicate ölçüm tespiti."""
        mock_db.sensor_data.find_one.return_value = {
            "device_id": "device_001",
            "packet_id": "pkt_001",
        }

        is_duplicate = SyncManager.check_duplicate(
            "device_001", "pkt_001", "measurement"
        )
        assert is_duplicate is True
        print(f"✓ Duplicate measurement detected")

    @patch("app.iot.comms_manager.db")
    def test_check_duplicate_event(self, mock_db):
        """Duplicate event tespiti."""
        mock_db.critical_events.find_one.return_value = None

        is_duplicate = SyncManager.check_duplicate("device_001", "evt_001", "event")
        assert is_duplicate is False
        print(f"✓ New event (no duplicate)")

    @patch("app.iot.comms_manager.db")
    def test_record_sync_attempt(self, mock_db):
        """Senkronizasyon denemesini kayıt et."""
        mock_db.sync_history.insert_one.return_value.inserted_id = ObjectId()

        success = SyncManager.record_sync_attempt(
            device_id="device_001",
            farm_id="farm_001",
            sync_id="sync_001",
            measurements_count=10,
            events_count=2,
            status="success",
        )

        assert success is True
        assert mock_db.sync_history.insert_one.called
        print(f"✓ Sync attempt recorded (10 measurements, 2 events)")

    @patch("app.iot.comms_manager.db")
    def test_get_sync_status(self, mock_db):
        """Senkronizasyon durumunu getir."""
        mock_db.sync_history.find_one.return_value = {
            "sync_id": "sync_001",
            "status": "success",
            "timestamp": datetime.utcnow(),
        }
        mock_db.local_buffer.count_documents.return_value = 0

        status = SyncManager.get_sync_status("device_001")
        assert status["device_id"] == "device_001"
        assert status["pending_data_count"] == 0
        print(
            f"✓ Sync status: {status['needs_sync']=}, pending={status['pending_data_count']}"
        )


if __name__ == "__main__":
    # Testleri çalıştır
    pytest.main([__file__, "-v", "--tb=short"])
