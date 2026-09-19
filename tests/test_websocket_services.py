"""WebSocket service broadcast tests."""
import pytest
from unittest.mock import MagicMock, patch


# ============================================================================
# Broadcast fonksiyonları - socketio.emit mock ile test edilir
# ============================================================================


def test_broadcast_notification_calls_emit():
    """broadcast_notification should call socketio.emit with correct args."""
    with patch("app.services.websocket.socketio") as mock_socketio:
        from app.services.websocket import broadcast_notification

        broadcast_notification("user-123", {"msg": "test"})

        assert mock_socketio.emit.call_count == 1
        call_args = mock_socketio.emit.call_args
        assert call_args[0][0] == "notification"
        assert call_args[0][1] == {"msg": "test"}
        assert call_args[1]["room"] == "user_user-123"


def test_broadcast_sensor_data_calls_emit():
    """broadcast_sensor_data should call socketio.emit with sensor data."""
    with patch("app.services.websocket.socketio") as mock_socketio:
        from app.services.websocket import broadcast_sensor_data

        broadcast_sensor_data("user-123", "dev-1", {"temperature": 25.0, "humidity": 60.0})

        assert mock_socketio.emit.call_count == 2
        first_call = mock_socketio.emit.call_args_list[0]
        assert first_call[0][0] == "sensor_update"
        assert first_call[1]["room"] == "user_user-123"
        second_call = mock_socketio.emit.call_args_list[1]
        assert second_call[0][0] == "sensor_update"
        assert second_call[1]["room"] == "device_dev-1"


def test_socketio_initialized():
    """socketio should be a flask_socketio.SocketIO instance."""
    import flask_socketio
    from app.services.websocket import socketio

    assert isinstance(socketio, flask_socketio.SocketIO)


# ============================================================================
# WebSocketStats Tests - Her test'ta yeni instance oluşturulur
# (Singleton pattern'ı test için bypass edilir)
# ============================================================================

class TestWebSocketStats:
    """WebSocketStats — bağlantı ve mesaj istatistiklerini takip eder."""

    def _create_fresh_stats(self):
        """WebSocketStats.singleton bypass: yeni instance oluştur."""
        from app.services.websocket import WebSocketStats
        import app.services.websocket as ws_module

        # Singleton'i bypass etmek için instance'ı sýfýrla
        ws_module.WebSocketStats._instance = None
        if hasattr(ws_module, 'ws_stats'):
            del ws_module.ws_stats

        return WebSocketStats()

    def test_singleton_returns_same_instance(self):
        """Normal koşullarda her çağrıda aynı instance döndürülür (singleton)."""
        from app.services.websocket import WebSocketStats
        import app.services.websocket as ws_module

        ws_module.WebSocketStats._instance = None
        s1 = WebSocketStats()
        s2 = WebSocketStats()
        assert s1 is s2

    def test_initial_stats_are_zero(self):
        """Yeni instance'da tüm sayaçlar sıfırdır."""
        ws = self._create_fresh_stats()
        stats = ws.get_stats()
        assert stats["total_connections"] == 0
        assert stats["active_connections"] == 0
        assert stats["messages_sent"] == 0
        assert stats["messages_received"] == 0

    def test_record_connection_increments_counters(self):
        """record_connection() total ve active'ı artırır."""
        ws = self._create_fresh_stats()
        ws.record_connection()
        ws.record_connection()

        stats = ws.get_stats()
        assert stats["total_connections"] == 2
        assert stats["active_connections"] == 2

    def test_record_disconnection_decrements_active(self):
        """record_disconnection() active'ı azaltır."""
        ws = self._create_fresh_stats()
        ws.record_connection()
        ws.record_connection()
        ws.record_disconnection()

        stats = ws.get_stats()
        assert stats["total_connections"] == 2
        assert stats["active_connections"] == 1

    def test_record_message_sent_increments_counter(self):
        """record_message_sent() messages_sent'ı artırır."""
        ws = self._create_fresh_stats()
        ws.record_message_sent()
        ws.record_message_sent()

        stats = ws.get_stats()
        assert stats["messages_sent"] == 2

    def test_record_message_received_increments_counter(self):
        """record_message_received() messages_received'ı artırır."""
        ws = self._create_fresh_stats()
        ws.record_message_received()

        stats = ws.get_stats()
        assert stats["messages_received"] == 1

    def test_get_stats_includes_uptime(self):
        """get_stats() uptime bilgisi döndürür."""
        import time
        ws = self._create_fresh_stats()
        time.sleep(0.01)
        stats = ws.get_stats()

        assert "uptime_seconds" in stats
        assert "uptime_hours" in stats
        assert stats["uptime_seconds"] >= 0
        assert stats["uptime_hours"] >= 0

    def test_uptime_hours_calculated_correctly(self):
        """uptime_hours = uptime_seconds / 3600."""
        import time
        ws = self._create_fresh_stats()
        time.sleep(0.02)
        stats = ws.get_stats()

        expected_hours = round(stats["uptime_seconds"] / 3600, 2)
        assert stats["uptime_hours"] == expected_hours

    def test_zz_restore_ws_stats_singleton(self):
        """Son test: silinen ws_stats modül niteliğini geri yükle.

        _create_fresh_stats singleton bypass için modülden ws_stats'ı siler.
        Bu dosya tek başına koşunca sorun olmaz ama tam süitte sonra gelen
        testler (app import edenler) ImportError yer. O yüzden en sonda
        geri yükle. İsim sıralı koşumda en son çalışması için zz_ prefix.
        """
        import app.services.websocket as ws_module
        from app.services.websocket import WebSocketStats

        ws_module.WebSocketStats._instance = None
        ws_module.ws_stats = WebSocketStats()
        assert ws_module.ws_stats is not None
