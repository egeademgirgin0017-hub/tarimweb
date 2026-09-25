"""WebSocket bağlılık ve yayın testleri."""

from unittest.mock import patch

from app.services.websocket import broadcast
from app.services.websocket import broadcast_notification
from app.services.websocket import broadcast_sensor_data
from app.services.websocket import broadcast_sensor_update
from app.services.websocket import broadcast_to_farm
from app.services.websocket import broadcast_to_user
from app.services.websocket import get_farm_subscribers
from app.services.websocket import get_sensor_last_reading
from app.services.websocket import socketio
from app.services.websocket import ws_stats


class TestBroadcastFunctions:
    """WebSocket yayın fonksiyonlarını test eder."""

    def test_broadcast_sensor_data(self):
        """Sensör verisini doğru odalara gönderir."""
        reading = {"temperature": 24.5, "soil_moisture": 38}
        with patch.object(socketio, "emit") as mock_emit:
            broadcast_sensor_data("user123", "dev456", reading)
            assert mock_emit.call_count == 2
            # İlk çağrı user odasına
            args1 = mock_emit.call_args_list[0]
            assert args1[0][0] == "sensor_update"
            assert args1[1]["room"] == "user_user123"
            # İkinci çağrı cihaz odasına
            args2 = mock_emit.call_args_list[1]
            assert args2[1]["room"] == "device_dev456"

    def test_broadcast_notification(self):
        """Bildirimi doğru kullanıcı odasına gönderir."""
        notification = {
            "id": "notif1",
            "type": "soil_low",
            "title": "Toprak nemi düşük",
            "message": "Toprak nemi eşik altında",
            "severity": "warning",
        }
        with patch.object(socketio, "emit") as mock_emit:
            broadcast_notification("user123", notification)
            mock_emit.assert_called_once_with(
                "notification", notification, room="user_user123"
            )

    def test_broadcast_sensor_data_structure(self):
        """Gönderilen sensör verisi yapısı doğru olmalı."""
        reading = {
            "temperature": 22.0,
            "humidity": 55,
            "soil_moisture": 42,
            "light": 600,
        }
        with patch.object(socketio, "emit") as mock_emit:
            broadcast_sensor_data("user99", "dev10", reading)
            # Veri yapısı kontrolü
            first_call_data = mock_emit.call_args_list[0][0][1]
            assert "device_id" in first_call_data
            assert "reading" in first_call_data
            assert first_call_data["device_id"] == "dev10"
            assert first_call_data["reading"]["temperature"] == 22.0


class TestBroadcastHelpers:
    """Yardımcı yayın fonksiyonları ve son-okuma/abone yardımcıları."""

    def test_broadcast_to_farm_and_user(self):
        with patch.object(socketio, "emit") as mock_emit:
            broadcast_to_farm("farm1", "irrigation_started", {"valve": 2})
            broadcast_to_user("user1", "notification", {"title": "x"})

        assert mock_emit.call_args_list[0][0] == ("irrigation_started", {"valve": 2})
        assert mock_emit.call_args_list[0][1]["room"] == "farm_farm1"
        assert mock_emit.call_args_list[1][1]["room"] == "user_user1"

    def test_broadcast_sensor_update(self):
        with patch.object(socketio, "emit") as mock_emit:
            broadcast_sensor_update("sensor9", {"soil": 30})

        mock_emit.assert_called_once_with(
            "sensor_update", {"soil": 30}, room="sensor_sensor9"
        )

    def test_broadcast_all_clients(self):
        with patch.object(socketio, "emit") as mock_emit:
            broadcast("maintenance", {"at": "now"})

        mock_emit.assert_called_once_with("maintenance", {"at": "now"})

    def test_sensor_last_reading_and_farm_subscribers(self):
        with patch.object(socketio, "emit"):
            broadcast_sensor_data("user1", "device-last", {"temperature": 21})

        assert get_sensor_last_reading("device-last") == {"temperature": 21}
        assert get_sensor_last_reading("yok-boyle-cihaz") is None
        assert get_farm_subscribers("bos-farm") == 0


class TestWebSocketStats:
    """Bağlantı istatistikleri (singleton + sayaçlar)."""

    def test_stats_singleton_and_counters(self):
        from app.services.websocket import WebSocketStats

        first = WebSocketStats()
        second = WebSocketStats()
        assert first is second

        before = ws_stats.get_stats()
        ws_stats.record_connection()
        ws_stats.record_disconnection()
        ws_stats.record_message_received()
        after = ws_stats.get_stats()

        assert after["total_connections"] == before["total_connections"] + 1
        assert after["messages_received"] == before["messages_received"] + 1
        assert after["uptime_seconds"] >= 0
