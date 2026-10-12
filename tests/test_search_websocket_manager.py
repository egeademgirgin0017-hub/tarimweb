"""`app/search/services.py` + `app/services/websocket_manager.py` dal kapsamı.

Dürüstlük notu: her iki sınıf da **üretimde hiçbir route/servisten import
edilmez** (bağlı-olmayan / orphan). Mevcut websocket testleri farklı bir modülü
(`app/services/websocket.py`) kapsar; `websocket_manager.py::WebSocketManager`
hiç doğrudan test edilmemişti (branch=0). Yine de her dal kapsanır.

`SearchService` saf (bellek içi); `WebSocketManager` thread-lock + mock socketio
ile doğrulanır.
"""

from unittest.mock import MagicMock

from app.search.services import SearchService
from app.services.websocket_manager import WebSocketManager


class TestSearchService:
    """SearchService — search / suggest / index CRUD."""

    def test_search_returns_template(self):
        svc = SearchService()
        result = svc.search("domates")

        assert result["query"] == "domates"
        assert result["results"] == []
        assert result["total"] == 0
        assert result["limit"] == 20
        assert result["offset"] == 0
        assert result["took_ms"] == 0

    def test_search_with_type_and_pagination(self):
        svc = SearchService()
        result = svc.search("buğday", search_type="farms", limit=5, offset=10)
        assert result["limit"] == 5
        assert result["offset"] == 10

    def test_suggest_rejects_short_or_empty_query(self):
        svc = SearchService()
        assert svc.suggest("") == []
        assert svc.suggest("a") == []  # len < 2

    def test_suggest_returns_two_suggestions(self):
        svc = SearchService()
        suggestions = svc.suggest("mısır")
        assert len(suggestions) == 2
        assert suggestions[0] == {"text": "mısır cihazları", "type": "device"}
        assert suggestions[1] == {"text": "mısır çiftlikleri", "type": "farm"}

    def test_index_item_with_defaults(self):
        svc = SearchService()
        svc.index_item("i1", "device", "Sensör 1")
        # metadata verilmezse {} olur.
        assert svc.index["i1"] == {
            "type": "device",
            "title": "Sensör 1",
            "description": "",
            "metadata": {},
        }

    def test_index_item_with_metadata_and_description(self):
        svc = SearchService()
        svc.index_item(
            "i2", "farm", "Çiftlik A", description="Konum", metadata={"loc": "Konya"}
        )
        assert svc.index["i2"]["description"] == "Konum"
        assert svc.index["i2"]["metadata"] == {"loc": "Konya"}

    def test_remove_from_index_existing_and_missing(self):
        svc = SearchService()
        svc.index_item("i1", "device", "T")
        svc.remove_from_index("i1")
        assert "i1" not in svc.index
        # Var olmayanı kaldırmak hata vermez (pop default None).
        svc.remove_from_index("yok")

    def test_clear_index(self):
        svc = SearchService()
        svc.index_item("i1", "device", "T")
        svc.index_item("i2", "device", "T2")
        svc.clear_index()
        assert svc.index == {}


class TestWebSocketConnection:
    """connect / disconnect / is_online / get_online_users."""

    def test_connect_marks_online(self):
        mgr = WebSocketManager()
        mgr.connect("u1", "sid-1")

        assert mgr.is_online("u1") is True
        assert mgr.get_online_users() == ["u1"]
        assert mgr._online_users["u1"]["sid"] == "sid-1"
        assert "connected_at" in mgr._online_users["u1"]

    def test_disconnect_removes_user(self):
        mgr = WebSocketManager()
        mgr.connect("u1", "sid-1")
        mgr.disconnect("u1")

        assert mgr.is_online("u1") is False
        assert mgr.get_online_users() == []

    def test_disconnect_unknown_user_is_safe(self):
        # Olmayan kullanıcı disconnect → `if user_id in` False dalı, hata yok.
        mgr = WebSocketManager()
        mgr.disconnect("yok")
        assert mgr.get_online_users() == []

    def test_disconnect_clears_device_subscriptions(self):
        mgr = WebSocketManager()
        mgr.connect("u1", "sid-1")
        mgr.subscribe_to_device("u1", "d1")
        assert mgr.get_subscribers("d1") == {"u1"}

        mgr.disconnect("u1")
        # Abonelik temizlenir.
        assert "u1" not in mgr.get_subscribers("d1")


class TestWebSocketDeviceSubscription:
    """subscribe_to_device / unsubscribe_from_device / get_subscribers."""

    def test_subscribe_and_get(self):
        mgr = WebSocketManager()
        mgr.subscribe_to_device("u1", "d1")
        mgr.subscribe_to_device("u2", "d1")
        assert mgr.get_subscribers("d1") == {"u1", "u2"}

    def test_unsubscribe_existing(self):
        mgr = WebSocketManager()
        mgr.subscribe_to_device("u1", "d1")
        mgr.unsubscribe_from_device("u1", "d1")
        assert mgr.get_subscribers("d1") == set()

    def test_unsubscribe_unknown_device_is_safe(self):
        # `if device_id in` False dalı → hata yok.
        mgr = WebSocketManager()
        mgr.unsubscribe_from_device("u1", "d-yok")
        assert mgr.get_subscribers("d-yok") == set()

    def test_get_subscribers_unknown_returns_empty(self):
        mgr = WebSocketManager()
        assert mgr.get_subscribers("yok") == set()


class TestWebSocketFarmSubscription:
    """subscribe_to_farm / unsubscribe_from_farm."""

    def test_subscribe_farm(self):
        mgr = WebSocketManager()
        mgr.subscribe_to_farm("u1", "f1")
        assert "farm:f1" in mgr._user_rooms["u1"]

    def test_unsubscribe_farm_existing(self):
        mgr = WebSocketManager()
        mgr.subscribe_to_farm("u1", "f1")
        mgr.unsubscribe_from_farm("u1", "f1")
        assert "farm:f1" not in mgr._user_rooms["u1"]

    def test_unsubscribe_farm_not_subscribed_is_safe(self):
        # `if room in` False dalı → hata yok.
        mgr = WebSocketManager()
        mgr.unsubscribe_from_farm("u1", "f1")
        assert "farm:f1" not in mgr._user_rooms.get("u1", set())


class TestWebSocketBroadcast:
    """broadcast_* — mock socketio ile emit doğrulaması."""

    def test_broadcast_sensor_data_to_room_and_subscribers(self):
        mgr = WebSocketManager()
        mgr.subscribe_to_device("u1", "d1")
        sock = MagicMock()

        mgr.broadcast_sensor_data(sock, "d1", {"temperature": 22.5})

        # Cihaz odasına 1 + aboneye 1 = 2 emit.
        assert sock.emit.call_count == 2
        first_call = sock.emit.call_args_list[0]
        assert first_call.args[0] == "sensor_data"
        assert first_call.kwargs["room"] == "device:d1"
        assert first_call.args[1]["device_id"] == "d1"
        assert first_call.args[1]["temperature"] == 22.5
        assert "timestamp" in first_call.args[1]
        # İkinci çağrı abone kullanıcı odasına.
        second_call = sock.emit.call_args_list[1]
        assert second_call.kwargs["room"] == "user:u1"

    def test_broadcast_sensor_data_no_subscribers(self):
        mgr = WebSocketManager()
        sock = MagicMock()
        mgr.broadcast_sensor_data(sock, "d-none", {"temperature": 20})
        # Abone yok → yalnız cihaz odasına 1 emit.
        assert sock.emit.call_count == 1

    def test_broadcast_device_status(self):
        mgr = WebSocketManager()
        mgr.subscribe_to_device("u1", "d1")
        sock = MagicMock()

        mgr.broadcast_device_status(sock, "d1", "online", battery=80)

        assert sock.emit.call_count == 2
        call = sock.emit.call_args_list[0]
        assert call.args[0] == "device_status"
        assert call.args[1]["status"] == "online"
        assert call.args[1]["battery"] == 80  # **kwargs birleşir

    def test_send_notification(self):
        mgr = WebSocketManager()
        sock = MagicMock()
        mgr.send_notification(sock, "u1", {"title": "Sulama", "body": "Zamanı"})

        sock.emit.assert_called_once()
        call = sock.emit.call_args
        assert call.args[0] == "notification"
        assert call.kwargs["room"] == "user:u1"
        assert call.args[1]["title"] == "Sulama"
        assert "timestamp" in call.args[1]

    def test_broadcast_irrigation_alert(self):
        mgr = WebSocketManager()
        sock = MagicMock()
        mgr.broadcast_irrigation_alert(sock, "f1", "fld1", "low_moisture", 15.0)

        sock.emit.assert_called_once()
        call = sock.emit.call_args
        assert call.args[0] == "irrigation_alert"
        assert call.kwargs["room"] == "farm:f1"
        assert call.args[1]["farm_id"] == "f1"
        assert call.args[1]["field_id"] == "fld1"
        assert call.args[1]["value"] == 15.0


class TestWebSocketStats:
    """get_stats — çevrimiçi + abonelik sayaçları."""

    def test_stats_empty(self):
        mgr = WebSocketManager()
        stats = mgr.get_stats()
        assert stats["online_users"] == 0
        assert stats["device_subscriptions"] == {}
        assert stats["total_subscriptions"] == 0

    def test_stats_with_activity(self):
        mgr = WebSocketManager()
        mgr.connect("u1", "s1")
        mgr.connect("u2", "s2")
        mgr.subscribe_to_device("u1", "d1")
        mgr.subscribe_to_device("u2", "d1")
        mgr.subscribe_to_device("u1", "d2")

        stats = mgr.get_stats()
        assert stats["online_users"] == 2
        assert stats["device_subscriptions"] == {"d1": 2, "d2": 1}
        assert stats["total_subscriptions"] == 3
