"""``app/iot/manager.py`` — canli IoT cihaz yoneticisi testleri.

``app/iot/routes.py`` uc noktalarinin kullandigi ``iot_manager`` sinifi
buradan test edilir (heartbeat, anomali, dogrulama, komut kuyrugu, istatistik).
"""

from datetime import UTC
from datetime import datetime
from datetime import timedelta

from app.database import db
from app.iot.manager import IoTDeviceManager

TIMEOUT = IoTDeviceManager.HEARTBEAT_TIMEOUT  # 300 saniye


def _insert_device(
    device_id, status="online", last_seen=None, battery_level=None, device_type="esp32"
):
    doc = {
        "device_id": device_id,
        "name": device_id,
        "device_type": device_type,
        "status": status,
        "last_seen": last_seen or datetime.now(UTC).replace(tzinfo=None),
    }
    if battery_level is not None:
        doc["battery_level"] = battery_level
    db.devices.insert_one(doc)
    return doc


# ---------------------------------------------------------------------------
# check_heartbeat / detect_anomaly
# ---------------------------------------------------------------------------
class TestCheckHeartbeat:
    def test_recent_naive_heartbeat_is_alive(self, app):
        last_seen = datetime.now(UTC).replace(tzinfo=None) - timedelta(seconds=30)

        result = IoTDeviceManager.check_heartbeat("dev-1", last_seen)

        assert result["is_alive"] is True
        assert result["status"] == "online"
        assert result["device_id"] == "dev-1"
        assert 0 <= result["seconds_since_last_seen"] < TIMEOUT
        assert result["last_seen"] == last_seen.isoformat()

    def test_old_naive_heartbeat_is_offline(self, app):
        last_seen = datetime.now(UTC).replace(tzinfo=None) - timedelta(
            seconds=TIMEOUT + 10
        )

        result = IoTDeviceManager.check_heartbeat("dev-2", last_seen)

        assert result["is_alive"] is False
        assert result["status"] == "offline"
        assert result["seconds_since_last_seen"] > TIMEOUT

    def test_timezone_aware_heartbeat_is_supported(self, app):
        last_seen = datetime.now(UTC) - timedelta(seconds=60)

        result = IoTDeviceManager.check_heartbeat("dev-3", last_seen)

        assert result["is_alive"] is True
        assert result["last_seen"] == last_seen.isoformat()


class TestDetectAnomaly:
    def test_empty_readings_returns_none(self, app):
        assert IoTDeviceManager.detect_anomaly("dev-a", []) is None

    def test_too_few_readings_returns_none(self, app):
        assert IoTDeviceManager.detect_anomaly("dev-a", [{"value": 5}]) is None
        assert (
            IoTDeviceManager.detect_anomaly("dev-a", [{"value": 5}, {"value": 6}])
            is None
        )

    def test_readings_without_value_key_returns_none(self, app):
        readings = [{"v": 1}, {"v": 2}, {"v": 3}]
        assert IoTDeviceManager.detect_anomaly("dev-a", readings) is None

    def test_spike_is_flagged(self, app):
        # Yalnizca z > 3 oldugunda isaretlenir; tek aykiri deger std sapmayi
        # sisirdigi icin orneklem buyutulur.
        readings = [{"value": 10} for _ in range(20)] + [{"value": 1000}]

        result = IoTDeviceManager.detect_anomaly("dev-a", readings)

        assert result["anomaly_detected"] is True
        assert result["latest_value"] == 1000
        assert result["average"] == 57.14
        assert result["std_dev"] == 210.83
        assert result["z_score"] == 4.47
        assert "Anomali tespit edildi" in result["message"]

    def test_stable_readings_are_normal(self, app):
        readings = [{"value": 20}, {"value": 21}, {"value": 20}, {"value": 20}]

        result = IoTDeviceManager.detect_anomaly("dev-b", readings)

        assert result["anomaly_detected"] is False
        assert result["average"] == 20.25
        assert "message" not in result


# ---------------------------------------------------------------------------
# validate_sensor_data / calculate_battery_life / get_device_summary
# ---------------------------------------------------------------------------
class TestValidateSensorData:
    def test_valid_payload(self, app):
        data = {
            "device_id": "dev-v",
            "temperature": 25,
            "humidity": 60,
            "soil_moisture": 40,
            "battery": 90,
        }
        assert IoTDeviceManager.validate_sensor_data(data) == {
            "valid": True,
            "errors": [],
        }

    def test_missing_device_id(self, app):
        result = IoTDeviceManager.validate_sensor_data({})
        assert result["valid"] is False
        assert "device_id gerekli" in result["errors"]

    def test_temperature_bounds(self, app):
        assert (
            IoTDeviceManager.validate_sensor_data(
                {"device_id": "d", "temperature": -51}
            )["valid"]
            is False
        )
        assert (
            IoTDeviceManager.validate_sensor_data(
                {"device_id": "d", "temperature": 81}
            )["valid"]
            is False
        )
        assert (
            IoTDeviceManager.validate_sensor_data(
                {"device_id": "d", "temperature": -50}
            )["valid"]
            is True
        )
        assert (
            IoTDeviceManager.validate_sensor_data(
                {"device_id": "d", "temperature": 80}
            )["valid"]
            is True
        )

    def test_humidity_and_soil_bounds(self, app):
        assert (
            IoTDeviceManager.validate_sensor_data({"device_id": "d", "humidity": 101})[
                "valid"
            ]
            is False
        )
        assert (
            IoTDeviceManager.validate_sensor_data({"device_id": "d", "humidity": -1})[
                "valid"
            ]
            is False
        )
        assert (
            IoTDeviceManager.validate_sensor_data(
                {"device_id": "d", "soil_moisture": 101}
            )["valid"]
            is False
        )
        assert (
            IoTDeviceManager.validate_sensor_data(
                {"device_id": "d", "soil_moisture": -1}
            )["valid"]
            is False
        )

    def test_battery_bounds(self, app):
        assert (
            IoTDeviceManager.validate_sensor_data({"device_id": "d", "battery": 101})[
                "valid"
            ]
            is False
        )
        assert (
            IoTDeviceManager.validate_sensor_data({"device_id": "d", "battery": -1})[
                "valid"
            ]
            is False
        )

    def test_none_values_are_not_validated(self, app):
        result = IoTDeviceManager.validate_sensor_data(
            {"device_id": "d", "temperature": None, "humidity": None}
        )
        assert result["valid"] is True


class TestCalculateBatteryLife:
    def test_full_battery(self, app):
        result = IoTDeviceManager.calculate_battery_life(100, 80)
        assert result["battery_percent"] == 100
        assert result["estimated_hours"] == 37.5
        assert result["estimated_days"] == 1.6
        assert result["status"] == "iyi"

    def test_low_battery_status(self, app):
        assert IoTDeviceManager.calculate_battery_life(20, 80)["status"] == "dusuk"
        assert IoTDeviceManager.calculate_battery_life(5, 80)["status"] == "kritik"

    def test_invalid_current_returns_error(self, app):
        assert IoTDeviceManager.calculate_battery_life(50, 0) == {
            "error": "Gecersiz akim degeri"
        }
        assert IoTDeviceManager.calculate_battery_life(50, -5) == {
            "error": "Gecersiz akim degeri"
        }


class TestGetDeviceSummary:
    def test_empty_list_has_zero_health(self, app):
        result = IoTDeviceManager.get_device_summary([])
        assert result == {
            "total_devices": 0,
            "online": 0,
            "offline": 0,
            "low_battery": 0,
            "health_percentage": 0,
        }

    def test_mixed_devices(self, app):
        devices = [
            {"is_online": True, "battery": 90},
            {"is_online": True, "battery": 15},
            {"is_online": False, "battery": 80},
        ]

        result = IoTDeviceManager.get_device_summary(devices)

        assert result["total_devices"] == 3
        assert result["online"] == 2
        assert result["offline"] == 1
        assert result["low_battery"] == 1
        assert result["health_percentage"] == 66.7


# ---------------------------------------------------------------------------
# heartbeat (DB yazma)
# ---------------------------------------------------------------------------
class TestHeartbeat:
    def test_existing_device_is_updated(self, app):
        _insert_device("dev-hb", status="offline")

        result = IoTDeviceManager.heartbeat(
            "dev-hb",
            device_type="esp32",
            battery_level=77,
            firmware_version="2.4.0",
            signal_strength=-60,
            ip_address="10.1.1.9",
        )

        assert result["device_id"] == "dev-hb"
        assert result["status"] == "ok"
        assert result["timestamp"]

        stored = db.devices.find_one({"device_id": "dev-hb"})
        assert stored["status"] == "online"
        assert stored["battery_level"] == 77
        assert stored["firmware_version"] == "2.4.0"
        assert stored["signal_strength"] == -60
        assert stored["ip_address"] == "10.1.1.9"
        assert stored["last_seen"]
        assert db.heartbeats.count_documents({"device_id": "dev-hb"}) == 1

    def test_unknown_device_is_created(self, app):
        result = IoTDeviceManager.heartbeat("dev-yeni", battery_level=55)

        assert result["status"] == "ok"
        stored = db.devices.find_one({"device_id": "dev-yeni"})
        assert stored is not None
        assert stored["name"] == "dev-yeni"
        assert stored["status"] == "online"
        assert stored["firmware_version"] == "1.0.0"
        assert stored["created_at"]
        assert db.heartbeats.count_documents({"device_id": "dev-yeni"}) == 1


# ---------------------------------------------------------------------------
# Komut kuyrugu / cihaz sorgulari
# ---------------------------------------------------------------------------
class TestSendAndFetchCommands:
    def test_send_command_unknown_device_returns_false(self, app):
        assert IoTDeviceManager.send_command("dev-yok", "on") is False

    def test_send_command_queues_payload(self, app):
        _insert_device("dev-cmd")

        assert (
            IoTDeviceManager.send_command("dev-cmd", "irrigate", {"minutes": 12})
            is True
        )

        doc = db.device_commands.find_one({"device_id": "dev-cmd"})
        assert doc["command"] == "irrigate"
        assert doc["payload"] == {"minutes": 12}
        assert doc["status"] == "pending"
        assert doc["created_at"]

    def test_get_pending_commands_marks_sent(self, app):
        _insert_device("dev-p")
        IoTDeviceManager.send_command("dev-p", "on")
        IoTDeviceManager.send_command("dev-p", "off")

        commands = IoTDeviceManager.get_pending_commands("dev-p")

        assert [c["command"] for c in commands] == ["on", "off"]
        assert all(c["command_id"] for c in commands)
        assert all(c["payload"] == {} for c in commands)
        assert (
            db.device_commands.count_documents({"device_id": "dev-p", "status": "sent"})
            == 2
        )


class TestDeviceQueries:
    def test_get_all_devices_sorts_by_last_seen_desc(self, app):
        now = datetime.now(UTC).replace(tzinfo=None)
        _insert_device("dev-eski", last_seen=now - timedelta(hours=5))
        _insert_device("dev-yeni", last_seen=now)

        devices = IoTDeviceManager.get_all_devices()

        assert [d["device_id"] for d in devices] == ["dev-yeni", "dev-eski"]
        assert all(isinstance(d["_id"], str) for d in devices)

    def test_get_device_found_and_missing(self, app):
        _insert_device("dev-q")

        found = IoTDeviceManager.get_device("dev-q")
        assert found is not None
        assert isinstance(found["_id"], str)

        assert IoTDeviceManager.get_device("dev-yok") is None


class TestStats:
    def test_get_stats_with_devices(self, app):
        _insert_device("dev-s1", status="online", battery_level=10)
        _insert_device("dev-s2", status="offline", battery_level=50)
        _insert_device("dev-s3", status="online", battery_level=90)

        stats = IoTDeviceManager.get_stats()

        assert stats["total"] == 3
        assert stats["online"] == 2
        assert stats["offline"] == 1
        assert stats["low_battery"] == 1
        assert stats["health_percentage"] == 66.7

    def test_get_stats_empty(self, app):
        assert IoTDeviceManager.get_stats() == {
            "total": 0,
            "online": 0,
            "offline": 0,
            "low_battery": 0,
            "health_percentage": 0,
        }

    def test_check_stale_devices_marks_offline(self, app):
        now = datetime.now(UTC).replace(tzinfo=None)
        _insert_device("dev-stale", status="online", last_seen=now - timedelta(hours=2))
        _insert_device("dev-fresh", status="online", last_seen=now)

        stale = IoTDeviceManager.check_stale_devices()

        assert [d["device_id"] for d in stale] == ["dev-stale"]
        assert all(isinstance(d["_id"], str) for d in stale)
        assert db.devices.find_one({"device_id": "dev-stale"})["status"] == "offline"
        assert db.devices.find_one({"device_id": "dev-fresh"})["status"] == "online"
