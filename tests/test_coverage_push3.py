"""Kapsam bosluklari: websocket manager, iot device manager, analytics, cache."""

from unittest.mock import MagicMock
from unittest.mock import patch

from bson import ObjectId

from app.iot.device_manager import DeviceManager
from app.services import websocket_manager as wsm

# ------------------------------------------------------- websocket manager


def test_ws_manager_connect_subscribe_disconnect():
    mgr = wsm.WebSocketManager()
    mgr.connect("u1", "sid-1")
    assert mgr.is_online("u1") is True
    assert mgr.get_online_users() == ["u1"]

    mgr.subscribe_to_device("u1", "d1")
    assert mgr.get_subscribers("d1") == {"u1"}
    mgr.subscribe_to_farm("u1", "f1")
    mgr.unsubscribe_from_farm("u1", "f1")
    assert mgr._user_rooms["u1"] == set()

    mgr.unsubscribe_from_device("u1", "d1")
    assert mgr.get_subscribers("d1") == set()

    mgr.disconnect("u1")
    assert mgr.is_online("u1") is False


def test_ws_manager_broadcasts_and_stats():
    mgr = wsm.WebSocketManager()
    mgr.subscribe_to_device("u1", "d1")
    socketio = MagicMock()

    mgr.broadcast_sensor_data(socketio, "d1", {"value": 1})
    assert socketio.emit.call_count == 2

    mgr.broadcast_device_status(socketio, "d1", "online", battery=90)
    mgr.send_notification(socketio, "u1", {"title": "bildirim"})
    mgr.broadcast_irrigation_alert(socketio, "f1", "field-1", "low_moisture", 12.5)
    assert socketio.emit.called

    stats = mgr.get_stats()
    assert stats["online_users"] == 0
    assert stats["device_subscriptions"] == {"d1": 1}
    assert stats["total_subscriptions"] == 1


# ---------------------------------------------------------- device manager


@patch("app.iot.device_manager.db")
def test_device_manager_crud_and_commands(mock_db):
    mock_db.devices.find_one_and_update.return_value = {"device_id": "d1"}
    assert DeviceManager.register_device("u1", "d1", "esp32")["device_id"] == "d1"

    mock_db.devices.find.return_value.sort.return_value = [{"device_id": "d1"}]
    assert DeviceManager.get_user_devices("u1") == [{"device_id": "d1"}]

    mock_db.devices.find_one.return_value = {"device_id": "d1"}
    assert DeviceManager.get_device("d1")["device_id"] == "d1"
    assert DeviceManager.update_status("d1", "online", {"a": 1})["device_id"] == "d1"

    mock_db.device_commands.insert_one.return_value = MagicMock(inserted_id="c1")
    assert DeviceManager.send_command("d1", "reboot")["_id"] == "c1"

    mock_db.device_commands.find.return_value.sort.return_value = [{"_id": "c1"}]
    assert DeviceManager.get_pending_commands("d1") == [{"_id": "c1"}]
    assert mock_db.device_commands.update_many.called

    mock_db.device_commands.find_one_and_update.return_value = {"_id": "c1"}
    assert DeviceManager.acknowledge_command(str(ObjectId()))["_id"] == "c1"

    mock_db.devices.aggregate.return_value = [
        {"_id": "online", "count": 2, "last_seen": None}
    ]
    stats = DeviceManager.get_device_stats("u1")
    assert stats["total"] == 2
    assert stats["by_status"] == {"online": 2}


def test_device_manager_offline_and_empty_commands():
    with patch("app.iot.device_manager.db") as mock_db:
        mock_db.devices.find.return_value = []
        assert DeviceManager.get_offline_devices(threshold_minutes=15) == []

        mock_db.device_commands.find.return_value.sort.return_value = []
        assert DeviceManager.get_pending_commands("d1") == []
        assert not mock_db.device_commands.update_many.called
