"""``app/services/iot_manager.py`` — IoT cihaz yonetim servisi testleri.

Ayrica ``app/api/dashboard.py`` icindeki ``control_device`` akisinin
kullandigi ``send_command`` yolu da buradan test edilir.
"""

from datetime import UTC
from datetime import datetime
from datetime import timedelta

import pytest
from bson import ObjectId

from app.database import db
from app.services.iot_manager import IoTDeviceManager


@pytest.fixture(autouse=True)
def _clean_iot_collections(mongodb):
    """Her test oncesi IoT koleksiyonlarini temizle (testler arasi sizmayi onler)."""
    for name in ("iot_devices", "device_commands", "ota_updates"):
        mongodb[name].delete_many({})


def _insert_device(
    device_id,
    status="online",
    minutes_ago_heartbeat=None,
    device_type="esp32",
    farm_id="farm-1",
):
    doc = {
        "device_id": device_id,
        "name": f"Cihaz {device_id}",
        "type": device_type,
        "farm_id": farm_id,
        "status": status,
    }
    if minutes_ago_heartbeat is not None:
        doc["last_heartbeat"] = (
            datetime.now(UTC) - timedelta(minutes=minutes_ago_heartbeat)
        ).isoformat()
    db.iot_devices.insert_one(doc)
    return doc


# ---------------------------------------------------------------------------
# Kayit / heartbeat
# ---------------------------------------------------------------------------
class TestRegisterDevice:
    def test_new_device_is_inserted(self, app):
        device = IoTDeviceManager.register_device(
            {
                "device_id": "esp-1",
                "name": "Sera Sensörü",
                "type": "esp32",
                "farm_id": "farm-1",
                "field_id": "field-1",
                "firmware_version": "2.1.0",
                "capabilities": ["soil", "temp"],
                "ip_address": "10.0.0.5",
                "metadata": {"board": "S3"},
            }
        )

        assert device["device_id"] == "esp-1"
        assert device["status"] == "online"
        assert device["last_heartbeat"] is None
        assert device["capabilities"] == ["soil", "temp"]
        assert device["registered_at"]
        assert db.iot_devices.count_documents({"device_id": "esp-1"}) == 1

    def test_defaults_are_applied(self, app):
        device = IoTDeviceManager.register_device({"device_id": "esp-2"})

        assert device["name"] == "Unknown Device"
        assert device["type"] == "generic"
        assert device["firmware_version"] == "unknown"
        assert device["hardware_version"] == "unknown"
        assert device["capabilities"] == []
        assert device["metadata"] == {}

    def test_existing_device_is_updated_not_duplicated(self, app):
        first = IoTDeviceManager.register_device(
            {"device_id": "esp-3", "name": "Eski Ad"}
        )
        second = IoTDeviceManager.register_device(
            {"device_id": "esp-3", "name": "Yeni Ad"}
        )

        assert first["_id"] == second["_id"]
        assert db.iot_devices.count_documents({"device_id": "esp-3"}) == 1

        stored = db.iot_devices.find_one({"device_id": "esp-3"})
        assert stored["name"] == "Yeni Ad"


class TestRecordHeartbeat:
    def test_heartbeat_without_payload(self, app):
        IoTDeviceManager.register_device({"device_id": "esp-hb"})
        result = IoTDeviceManager.record_heartbeat("esp-hb")

        assert result["device_id"] == "esp-hb"
        assert result["timestamp"]
        stored = db.iot_devices.find_one({"device_id": "esp-hb"})
        assert stored["status"] == "online"
        assert stored["last_heartbeat"] == result["timestamp"]

    def test_heartbeat_with_full_payload(self, app):
        IoTDeviceManager.register_device({"device_id": "esp-hb2"})
        IoTDeviceManager.record_heartbeat(
            "esp-hb2",
            {
                "ip_address": "192.168.1.7",
                "firmware_version": "3.0.1",
                "rssi": -58,
                "free_heap": 210000,
                "uptime_seconds": 86400,
            },
        )

        stored = db.iot_devices.find_one({"device_id": "esp-hb2"})
        assert stored["last_ip"] == "192.168.1.7"
        assert stored["firmware_version"] == "3.0.1"
        assert stored["last_rssi"] == -58
        assert stored["last_free_heap"] == 210000
        assert stored["last_uptime"] == 86400

    def test_heartbeat_ignores_unknown_keys(self, app):
        IoTDeviceManager.register_device({"device_id": "esp-hb3"})
        IoTDeviceManager.record_heartbeat("esp-hb3", {"bilinmeyen": 1})

        stored = db.iot_devices.find_one({"device_id": "esp-hb3"})
        assert "bilinmeyen" not in stored

    def test_heartbeat_of_unregistered_device_is_silently_dropped(self, app):
        """Kayitli olmayan cihazin heartbeat'i upsert yapmaz (mevcut sozlesme)."""
        result = IoTDeviceManager.record_heartbeat("esp-yok")

        assert result["device_id"] == "esp-yok"
        assert db.iot_devices.find_one({"device_id": "esp-yok"}) is None


# ---------------------------------------------------------------------------
# Durum sorgulama
# ---------------------------------------------------------------------------
class TestGetDeviceStatus:
    def test_unknown_device_returns_none(self, app):
        assert IoTDeviceManager.get_device_status("yok") is None

    def test_recent_heartbeat_keeps_device_online(self, app):
        _insert_device("esp-fresh", minutes_ago_heartbeat=1)

        device = IoTDeviceManager.get_device_status("esp-fresh")

        assert device["status"] == "online"
        assert db.iot_devices.find_one({"device_id": "esp-fresh"})["status"] == "online"

    def test_stale_heartbeat_marks_device_offline(self, app):
        _insert_device("esp-stale", minutes_ago_heartbeat=30)

        device = IoTDeviceManager.get_device_status("esp-stale")

        assert device["status"] == "offline"
        assert (
            db.iot_devices.find_one({"device_id": "esp-stale"})["status"] == "offline"
        )

    def test_device_without_heartbeat_is_returned_unchanged(self, app):
        _insert_device("esp-nohb")

        device = IoTDeviceManager.get_device_status("esp-nohb")

        assert device["status"] == "online"


class TestListFarmDevices:
    def test_returns_only_farm_devices(self, app):
        _insert_device("esp-a", farm_id="farm-A")
        _insert_device("esp-b", farm_id="farm-B")

        devices = IoTDeviceManager.list_farm_devices("farm-A")

        assert [d["device_id"] for d in devices] == ["esp-a"]

    def test_stale_devices_are_reported_offline(self, app):
        _insert_device("esp-old", farm_id="farm-C", minutes_ago_heartbeat=60)
        _insert_device("esp-new", farm_id="farm-C", minutes_ago_heartbeat=1)

        devices = {
            d["device_id"]: d["status"]
            for d in IoTDeviceManager.list_farm_devices("farm-C")
        }

        assert devices["esp-old"] == "offline"
        assert devices["esp-new"] == "online"

    def test_empty_farm_returns_empty_list(self, app):
        assert IoTDeviceManager.list_farm_devices("bos-farm") == []


# ---------------------------------------------------------------------------
# Komut kuyrugu
# ---------------------------------------------------------------------------
class TestSendCommand:
    def test_command_is_queued(self, app):
        cmd = IoTDeviceManager.send_command("esp-cmd", "irrigation_on", {"minutes": 10})

        assert cmd["device_id"] == "esp-cmd"
        assert cmd["command"] == "irrigation_on"
        assert cmd["payload"] == {"minutes": 10}
        assert cmd["status"] == "pending"
        assert cmd["executed_at"] is None
        assert cmd["_id"]
        assert db.device_commands.count_documents({"device_id": "esp-cmd"}) == 1

    def test_payload_defaults_to_empty_dict(self, app):
        cmd = IoTDeviceManager.send_command("esp-cmd2", "reboot")

        assert cmd["payload"] == {}


class TestGetPendingCommands:
    def test_returns_and_marks_fetched(self, app):
        IoTDeviceManager.send_command("esp-p", "on")
        IoTDeviceManager.send_command("esp-p", "off")

        commands = IoTDeviceManager.get_pending_commands("esp-p")

        assert [c["command"] for c in commands] == ["on", "off"]
        # Donen liste, guncellemeden onceki anlik goruntulerdir (status: pending);
        # kalici durum DB'de "fetched" olur.
        assert all(c["status"] == "pending" for c in commands)
        assert (
            db.device_commands.count_documents(
                {"device_id": "esp-p", "status": "fetched"}
            )
            == 2
        )
        fetched = db.device_commands.find_one(
            {"device_id": "esp-p", "status": "fetched"}
        )
        assert fetched["fetched_at"]

        # Ikinci cagri artik bos donmeli
        assert IoTDeviceManager.get_pending_commands("esp-p") == []

    def test_only_pending_of_that_device(self, app):
        IoTDeviceManager.send_command("esp-p1", "on")
        IoTDeviceManager.send_command("esp-p2", "off")

        commands = IoTDeviceManager.get_pending_commands("esp-p1")

        assert len(commands) == 1
        assert commands[0]["device_id"] == "esp-p1"


class TestAcknowledgeCommand:
    def test_acknowledge_with_result(self, app):
        cmd = IoTDeviceManager.send_command("esp-ack", "on")

        IoTDeviceManager.acknowledge_command(str(cmd["_id"]), result={"ok": True})

        stored = db.device_commands.find_one({"_id": cmd["_id"]})
        assert stored["status"] == "acknowledged"
        assert stored["result"] == {"ok": True}
        assert stored["executed_at"]

    def test_acknowledge_without_result(self, app):
        cmd = IoTDeviceManager.send_command("esp-ack2", "off")

        IoTDeviceManager.acknowledge_command(str(cmd["_id"]))

        stored = db.device_commands.find_one({"_id": cmd["_id"]})
        assert stored["status"] == "acknowledged"
        assert "result" not in stored


# ---------------------------------------------------------------------------
# Saglik / istatistik
# ---------------------------------------------------------------------------
class TestCheckOfflineDevices:
    def test_marks_stale_devices_offline(self, app):
        _insert_device("esp-o1", minutes_ago_heartbeat=20)
        _insert_device("esp-o2", minutes_ago_heartbeat=1)

        result = IoTDeviceManager.check_offline_devices()

        assert result["marked_offline"] == 1
        assert db.iot_devices.find_one({"device_id": "esp-o1"})["status"] == "offline"
        assert db.iot_devices.find_one({"device_id": "esp-o2"})["status"] == "online"

    def test_no_stale_devices(self, app):
        _insert_device("esp-ok", minutes_ago_heartbeat=1)

        assert IoTDeviceManager.check_offline_devices() == {"marked_offline": 0}


class TestGetDeviceStats:
    def test_counts_by_type_and_status(self, app):
        _insert_device("esp-s1", device_type="esp32")
        _insert_device("esp-s2", device_type="esp32", status="offline")
        _insert_device("esp-s3", device_type="valve", status="offline")
        IoTDeviceManager.send_command("esp-s1", "on")

        stats = IoTDeviceManager.get_device_stats("farm-1")

        assert stats["farm_id"] == "farm-1"
        assert stats["total_devices"] == 3
        assert stats["online"] == 1
        assert stats["offline"] == 2
        assert stats["by_type"] == {"esp32": 2, "valve": 1}
        assert stats["pending_commands"] == 1

    def test_empty_farm(self, app):
        stats = IoTDeviceManager.get_device_stats("bos")

        assert stats["total_devices"] == 0
        assert stats["online"] == 0
        assert stats["offline"] == 0
        assert stats["by_type"] == {}


# ---------------------------------------------------------------------------
# OTA
# ---------------------------------------------------------------------------
class TestOtaUpdate:
    def test_unknown_device_returns_error(self, app):
        assert IoTDeviceManager.initiate_ota_update("yok", "http://fw/bin") == {
            "error": "Device not found"
        }

    def test_initiate_creates_ota_record_and_command(self, app):
        _insert_device("esp-ota")

        result = IoTDeviceManager.initiate_ota_update(
            "esp-ota", "https://fw.example/v3.bin"
        )

        assert result["status"] == "initiated"
        assert result["ota_id"]

        ota = db.ota_updates.find_one({"_id": ObjectId(result["ota_id"])})
        assert ota["device_id"] == "esp-ota"
        assert ota["firmware_url"] == "https://fw.example/v3.bin"
        assert ota["status"] == "pending"
        assert ota["completed_at"] is None

        cmd = db.device_commands.find_one({"device_id": "esp-ota"})
        assert cmd["command"] == "ota_update"
        assert cmd["payload"]["url"] == "https://fw.example/v3.bin"
        assert cmd["payload"]["ota_id"] == result["ota_id"]

    def test_complete_marks_success(self, app):
        _insert_device("esp-ota2")
        result = IoTDeviceManager.initiate_ota_update(
            "esp-ota2", "https://fw.example/v3.bin"
        )

        IoTDeviceManager.complete_ota_update(result["ota_id"], success=True)

        ota = db.ota_updates.find_one({"_id": ObjectId(result["ota_id"])})
        assert ota["status"] == "completed"
        assert ota["completed_at"]

    def test_complete_marks_failure(self, app):
        _insert_device("esp-ota3")
        result = IoTDeviceManager.initiate_ota_update(
            "esp-ota3", "https://fw.example/v3.bin"
        )

        IoTDeviceManager.complete_ota_update(result["ota_id"], success=False)

        ota = db.ota_updates.find_one({"_id": ObjectId(result["ota_id"])})
        assert ota["status"] == "failed"


# ---------------------------------------------------------------------------
# Uptime
# ---------------------------------------------------------------------------
class TestGetDeviceUptime:
    def test_no_heartbeats_returns_zero(self, app):
        result = IoTDeviceManager.get_device_uptime("esp-up-none")

        assert result == {
            "device_id": "esp-up-none",
            "uptime_percent": 0,
            "period_hours": 24,
        }

    def test_recent_heartbeat_returns_high_uptime(self, app):
        _insert_device("esp-up", minutes_ago_heartbeat=2)

        result = IoTDeviceManager.get_device_uptime("esp-up")

        assert result["uptime_percent"] == 99.5
        assert result["period_hours"] == 24
        assert result["last_heartbeat"]

    def test_custom_period_is_reported(self, app):
        result = IoTDeviceManager.get_device_uptime("esp-up2", hours=72)

        assert result["period_hours"] == 72
        assert result["uptime_percent"] == 0
