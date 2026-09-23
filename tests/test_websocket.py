"""WebSocket bağlılık ve yayın testleri."""

from unittest.mock import patch

from app.services.websocket import broadcast_notification
from app.services.websocket import broadcast_sensor_data
from app.services.websocket import socketio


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
