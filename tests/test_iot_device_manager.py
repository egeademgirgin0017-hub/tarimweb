"""`app/iot/device_manager.py::DeviceManager` gerçek MongoDB davranış testleri.

Dürüstlük notu: `DeviceManager` üretimde hiçbir route/servisten çağrılmıyor
(üretimde `IoTDeviceManager` kullanılıyor) ve önceki kapsamı yalnızca
**mock** ile sınırlıydı — bu yüzden `upsert`, `expires_at`, ObjectId ve
aggregation gibi **gerçek** davranışlar hiç doğrulanmamıştı.

Burada `app.database.db` (gerçek test DB'si) üzerinden her metodun ve
her dalının **gerçek** sonucu doğrulanır; `mongodb` fixture'ı aynı DB'yi
gördüğü için hazırlık + doğrulama tek kaynakta olur.
"""

from datetime import UTC
from datetime import datetime
from datetime import timedelta

import pytest
from bson import ObjectId

from app.iot.device_manager import DeviceManager


class TestRegisterDevice:
    """register_device — upsert (yeni kayıt + mevcut güncelleme) davranışı."""

    def test_first_registration_inserts_with_timestamps(self, mongodb, app):
        device = DeviceManager.register_device(
            "user-1", "dev-new", "esp32", firmware_version="2.1.0"
        )

        assert device["device_id"] == "dev-new"
        assert device["user_id"] == "user-1"
        assert device["device_type"] == "esp32"
        assert device["firmware_version"] == "2.1.0"
        assert device["status"] == "online"
        # $setOnInsert yalnız ilk kayıtta yazılır.
        assert "created_at" in device
        assert "registered_at" in device

        stored = mongodb.devices.find_one({"device_id": "dev-new"})
        assert stored is not None

    def test_capabilities_default_to_empty_list(self, mongodb, app):
        # `capabilities=None` → `capabilities or []` dalı boş liste verir.
        device = DeviceManager.register_device("user-1", "dev-cap-none", "esp32")
        assert device["capabilities"] == []

    def test_capabilities_are_stored_when_given(self, mongodb, app):
        caps = ["temp", "humidity"]
        device = DeviceManager.register_device(
            "user-1", "dev-cap-list", "esp32", capabilities=caps
        )
        assert device["capabilities"] == caps

    def test_re_registration_updates_and_preserves_created_at(self, mongodb, app):
        DeviceManager.register_device("user-1", "dev-re", "esp32")
        original = mongodb.devices.find_one({"device_id": "dev-re"})
        original_created = original["created_at"]

        updated = DeviceManager.register_device(
            "user-2", "dev-re", "esp32s3", firmware_version="9.9.9"
        )

        assert updated["user_id"] == "user-2"
        assert updated["device_type"] == "esp32s3"
        # $setOnInsert ikinci kayıtta created_at'a dokunmaz.
        assert updated["created_at"] == original_created
        assert updated["firmware_version"] == "9.9.9"

        # Tek kayıt kalır (upsert, insert değil).
        assert mongodb.devices.count_documents({"device_id": "dev-re"}) == 1


class TestQueries:
    """get_user_devices / get_device / update_status."""

    def test_get_user_devices_returns_only_that_user_sorted(self, mongodb, app):
        DeviceManager.register_device("owner-a", "a1", "esp32")
        DeviceManager.register_device("owner-a", "a2", "esp32")
        DeviceManager.register_device("owner-b", "b1", "esp32")

        devices = DeviceManager.get_user_devices("owner-a")

        assert len(devices) == 2
        assert {d["device_id"] for d in devices} == {"a1", "a2"}

    def test_get_user_devices_empty_for_unknown_user(self, mongodb, app):
        assert DeviceManager.get_user_devices("yok") == []

    def test_get_device_found(self, mongodb, app):
        DeviceManager.register_device("u", "g1", "esp32")
        device = DeviceManager.get_device("g1")
        assert device is not None
        assert device["device_id"] == "g1"

    def test_get_device_unknown_returns_none(self, mongodb, app):
        assert DeviceManager.get_device("kayitli-degil") is None

    def test_update_status_without_metadata(self, mongodb, app):
        DeviceManager.register_device("u", "s1", "esp32")
        updated = DeviceManager.update_status("s1", "offline")
        assert updated["status"] == "offline"
        # metadata verilmediğinde `metadata` alanı yazılmaz.
        assert "metadata" not in updated

    def test_update_status_with_metadata(self, mongodb, app):
        DeviceManager.register_device("u", "s2", "esp32")
        updated = DeviceManager.update_status("s2", "error", {"reason": "low battery"})
        assert updated["status"] == "error"
        assert updated["metadata"] == {"reason": "low battery"}

    def test_update_status_unknown_device_returns_none(self, mongodb, app):
        # find_one_and_update eşleşme yoksa None döner.
        assert DeviceManager.update_status("yok", "offline") is None


class TestCommands:
    """send_command / get_pending_commands / acknowledge_command."""

    def test_send_command_queues_with_defaults(self, mongodb, app):
        cmd = DeviceManager.send_command("c1", "reboot")

        assert cmd["device_id"] == "c1"
        assert cmd["command"] == "reboot"
        assert cmd["payload"] == {}  # payload or {}
        assert cmd["status"] == "pending"
        assert isinstance(cmd["_id"], ObjectId)
        # expires_at created_at + 24 saat.
        assert cmd["expires_at"] - cmd["created_at"] == timedelta(hours=24)

        stored = mongodb.device_commands.find_one({"_id": cmd["_id"]})
        assert stored is not None
        assert stored["command"] == "reboot"

    def test_send_command_with_payload(self, mongodb, app):
        cmd = DeviceManager.send_command("c2", "irrigate", {"minutes": 15})
        assert cmd["payload"] == {"minutes": 15}

    def test_get_pending_commands_marks_delivered(self, mongodb, app):
        DeviceManager.send_command("c3", "on")
        DeviceManager.send_command("c3", "off")

        commands = DeviceManager.get_pending_commands("c3")

        assert len(commands) == 2
        # created_at artan sırada (eski önce).
        assert commands[0]["created_at"] <= commands[1]["created_at"]

        # Teslim alındı: artık "pending" değil "delivered".
        delivered = mongodb.device_commands.count_documents(
            {"device_id": "c3", "status": "delivered"}
        )
        assert delivered == 2
        # İkinci çağrı boş döner (pending kalmadı).
        assert DeviceManager.get_pending_commands("c3") == []

    def test_get_pending_commands_skips_expired(self, mongodb, app):
        # Süresi geçmiş bir komut: expires_at geçmişe ayarlanır → sorguya girmez.
        now = datetime.now(UTC).replace(tzinfo=None)
        mongodb.device_commands.insert_one(
            {
                "device_id": "c4",
                "command": "old",
                "status": "pending",
                "created_at": now - timedelta(hours=48),
                "expires_at": now - timedelta(hours=24),
            }
        )
        # Taze bir komut da ekle.
        DeviceManager.send_command("c4", "fresh")

        commands = DeviceManager.get_pending_commands("c4")

        # Yalnız taze komut gelir; süresi geçen atlanır.
        assert [c["command"] for c in commands] == ["fresh"]

    def test_get_pending_commands_empty_when_none(self, mongodb, app):
        # Hiç komut yoksa `if commands:` dalı False → update_many çağrılmaz.
        assert DeviceManager.get_pending_commands("c5") == []

    def test_acknowledge_command_marks_completed(self, mongodb, app):
        cmd = DeviceManager.send_command("c6", "calibrate")
        cmd_id = str(cmd["_id"])

        acked = DeviceManager.acknowledge_command(cmd_id, {"ok": True})

        assert acked is not None
        assert acked["status"] == "completed"
        assert acked["result"] == {"ok": True}

        stored = mongodb.device_commands.find_one({"_id": cmd["_id"]})
        assert stored["status"] == "completed"

    def test_acknowledge_command_default_result(self, mongodb, app):
        cmd = DeviceManager.send_command("c7", "ping")
        acked = DeviceManager.acknowledge_command(str(cmd["_id"]))
        assert acked["result"] == {}  # result or {}

    def test_acknowledge_command_invalid_id_raises(self, mongodb, app):
        # Geçersiz ObjectId → ObjectId(...) InvalidId fırlatır (dal: hatalı girdi).
        with pytest.raises(Exception):
            DeviceManager.acknowledge_command("gecersiz-id")


class TestOfflineAndStats:
    """get_offline_devices / get_device_stats (gerçek aggregation)."""

    def test_offline_devices_uses_threshold(self, mongodb, app):
        now = datetime.now(UTC).replace(tzinfo=None)
        # Eski görülmüş ama hâlâ "online" işaretli → eşiği aşar.
        mongodb.devices.insert_one(
            {
                "device_id": "stale",
                "status": "online",
                "last_seen": now - timedelta(hours=5),
            }
        )
        # Taze görülmüş → eşik altında, listeye girmez.
        mongodb.devices.insert_one(
            {
                "device_id": "fresh",
                "status": "online",
                "last_seen": now - timedelta(minutes=5),
            }
        )
        # Eski ama zaten "offline" → sorgu status=online istediği için girmez.
        mongodb.devices.insert_one(
            {
                "device_id": "already-off",
                "status": "offline",
                "last_seen": now - timedelta(hours=5),
            }
        )

        offline = DeviceManager.get_offline_devices(threshold_minutes=60)

        assert [d["device_id"] for d in offline] == ["stale"]

    def test_offline_devices_custom_threshold(self, mongodb, app):
        now = datetime.now(UTC).replace(tzinfo=None)
        mongodb.devices.insert_one(
            {
                "device_id": "stale2",
                "status": "online",
                "last_seen": now - timedelta(minutes=20),
            }
        )
        # 15 dakikalık eşik: 20 dk eski → listeye girer.
        offline = DeviceManager.get_offline_devices(threshold_minutes=15)
        assert [d["device_id"] for d in offline] == ["stale2"]
        # 60 dakikalık eşik: 20 dk eski → girmez.
        assert DeviceManager.get_offline_devices(threshold_minutes=60) == []

    def test_device_stats_aggregates_by_status(self, mongodb, app):
        DeviceManager.register_device("owner-x", "x1", "esp32")
        DeviceManager.register_device("owner-x", "x2", "esp32")
        DeviceManager.update_status("x2", "offline")
        DeviceManager.register_device("owner-x", "x3", "esp32")
        DeviceManager.update_status("x3", "error")
        # Başka kullanıcı → toplama karışmamalı.
        DeviceManager.register_device("owner-y", "y1", "esp32")

        stats = DeviceManager.get_device_stats("owner-x")

        assert stats["total"] == 3
        assert stats["by_status"] == {"online": 1, "offline": 1, "error": 1}
        assert len(stats["devices"]) == 3

    def test_device_stats_empty_for_unknown_user(self, mongodb, app):
        stats = DeviceManager.get_device_stats("kimse-yok")
        assert stats["total"] == 0
        assert stats["by_status"] == {}
        assert stats["devices"] == []
