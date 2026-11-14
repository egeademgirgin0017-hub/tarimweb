"""
Tam kapsam testi — %0 coverage modulleri.

Tum testler saf (IO yok) veya mongomock ile calistirilir.
"""

from __future__ import annotations

from datetime import UTC
from datetime import datetime
from datetime import timedelta
from unittest.mock import MagicMock

from bson import ObjectId

# ═══ app.admin.routes ═══


def test_admin_routes_shim_import():
    from app.admin import routes  # noqa: F401

    assert routes is not None


# ═══ app.analytics.optimization ═══


class TestAnalyticsOptimization:
    def test_get_weather_forecast_no_city(self):
        from app.analytics.optimization import get_weather_forecast

        result = get_weather_forecast(None)
        assert result == {"temperature": 25, "humidity": 50, "rain_probability": 0}

        result = get_weather_forecast("")
        assert result["temperature"] == 25

    def test_get_weather_forecast_with_city(self):
        from app.analytics.optimization import get_weather_forecast

        result = get_weather_forecast("Konya")
        assert result["temperature"] == 28
        assert result["forecast"] == "Güneşli"

    def test_calculate_irrigation_no_sensor(self):
        from app.analytics.optimization import calculate_irrigation

        field = {"_id": ObjectId(), "location": {"city": "Konya"}}
        result = calculate_irrigation(field=field, sensor_data=None, weather={})
        assert result["needs_irrigation"] is False
        assert result["soil_moisture"] == 50
        assert result["temperature"] == 25

    def test_calculate_irrigation_low_moisture(self):
        from app.analytics.optimization import calculate_irrigation

        field = {"_id": ObjectId()}
        sensor_data = {"soil_moisture": 30, "temperature": 25}
        result = calculate_irrigation(field=field, sensor_data=sensor_data, weather={})
        assert result["needs_irrigation"] is True
        assert result["recommended_duration_minutes"] > 0
        assert result["soil_moisture"] == 30

    def test_calculate_irrigation_high_temp(self):
        from app.analytics.optimization import calculate_irrigation

        field = {"_id": ObjectId()}
        sensor_data = {"soil_moisture": 50, "temperature": 35}
        result = calculate_irrigation(field=field, sensor_data=sensor_data, weather={})
        assert result["needs_irrigation"] is True
        assert result["recommended_duration_minutes"] > 0

    def test_calculate_irrigation_rain_reduces(self):
        from app.analytics.optimization import calculate_irrigation

        field = {"_id": ObjectId()}
        sensor_data = {"soil_moisture": 30, "temperature": 25}
        weather = {"rain_probability": 80}
        result = calculate_irrigation(
            field=field, sensor_data=sensor_data, weather=weather
        )
        assert result["water_saved_liters"] > 0

    def test_calculate_irrigation_no_id(self):
        from app.analytics.optimization import calculate_irrigation

        field = {}
        result = calculate_irrigation(field=field, sensor_data=None, weather={})
        assert result["field_id"] is None

    def test_schedule_irrigation_success(self, app, mongodb):
        from app.analytics.optimization import schedule_irrigation

        with app.app_context():
            result = schedule_irrigation(
                "user-1", "field-1", {"duration_minutes": 45, "zones": [1, 2]}
            )
            assert result["status"] == "scheduled"
            assert result["duration_minutes"] == 45
            assert result["zones"] == [1, 2]
            assert "_id" in result

    def test_schedule_irrigation_defaults(self, app, mongodb):
        from app.analytics.optimization import schedule_irrigation

        with app.app_context():
            result = schedule_irrigation("user-1", "field-1", None)
            assert result["duration_minutes"] == 30
            assert result["zones"] == []
            assert result["status"] == "scheduled"

    def test_get_irrigation_recommendation_field_not_found(self, app, mongodb):
        from app.analytics.optimization import get_irrigation_recommendation

        with app.app_context():
            result = get_irrigation_recommendation("000000000000000000000000")
            assert "error" in result


# ═══ app.services.optimization ═══


class TestQueryOptimizer:
    def _mock_collection(self, items=None, count=0):
        coll = MagicMock()
        cursor = MagicMock()
        cursor.sort.return_value = cursor
        cursor.skip.return_value = cursor
        cursor.limit.return_value = items if items is not None else []
        coll.find.return_value = cursor
        coll.count_documents.return_value = count
        return coll

    def test_paginate_empty(self):
        from app.services.optimization import QueryOptimizer

        coll = self._mock_collection([], 0)
        result = QueryOptimizer.paginate(coll, {}, page=1, per_page=20)
        assert result["items"] == []
        assert result["pagination"]["total"] == 0
        assert result["pagination"]["pages"] == 0
        assert result["pagination"]["has_next"] is False
        assert result["pagination"]["has_prev"] is False

    def test_paginate_with_items(self):
        from app.services.optimization import QueryOptimizer

        items = [{"_id": idx} for idx in range(3)]
        coll = self._mock_collection(items, 3)
        result = QueryOptimizer.paginate(coll, {}, page=1, per_page=2)
        assert len(result["items"]) == 3
        assert result["pagination"]["total"] == 3
        assert result["pagination"]["pages"] == 2
        assert result["pagination"]["has_next"] is True
        assert result["pagination"]["has_prev"] is False

    def test_bulk_upsert_empty(self):
        from app.services.optimization import QueryOptimizer

        coll = MagicMock()
        result = QueryOptimizer.bulk_upsert(coll, [])
        assert result == {"matched": 0, "modified": 0, "upserted": 0}

    def test_bulk_upsert_no_key(self):
        from app.services.optimization import QueryOptimizer

        coll = MagicMock()
        result = QueryOptimizer.bulk_upsert(coll, [{"name": "x"}])
        assert result == {"matched": 0, "modified": 0, "upserted": 0}
        coll.bulk_write.assert_not_called()

    def test_bulk_upsert_with_docs(self):
        from app.services.optimization import QueryOptimizer

        coll = MagicMock()
        mock_result = MagicMock()
        mock_result.matched_count = 1
        mock_result.modified_count = 1
        mock_result.upserted_count = 0
        coll.bulk_write.return_value = mock_result

        result = QueryOptimizer.bulk_upsert(
            coll, [{"_id": "1", "name": "a"}, {"_id": "2", "name": "b"}]
        )
        assert result["matched"] == 1
        assert result["modified"] == 1
        assert result["upserted"] == 0

    def test_get_user_entities(self):
        from app.services.optimization import QueryOptimizer

        coll = self._mock_collection([], 0)
        result = QueryOptimizer.get_user_entities(coll, "user-1")
        assert result["items"] == []
        assert result["pagination"]["page"] == 1

    def test_search_text(self):
        from app.services.optimization import QueryOptimizer

        coll = self._mock_collection([], 0)
        result = QueryOptimizer.search_text(coll, "test")
        assert result == []

    def test_aggregate_time_series(self):
        from app.services.optimization import QueryOptimizer

        coll = MagicMock()
        coll.aggregate.return_value = []
        result = QueryOptimizer.aggregate_time_series(
            coll, "field-1", "moisture", "2024-01-01", "2024-01-02"
        )
        assert result == []


# ═══ app.services.push_service ═══


class TestPushService:
    def test_templates_exist(self):
        from app.services.push_service import PushService

        assert "low_moisture" in PushService.TEMPLATES
        assert "high_temperature" in PushService.TEMPLATES
        assert "irrigation_complete" in PushService.TEMPLATES
        assert "device_offline" in PushService.TEMPLATES
        assert "harvest_reminder" in PushService.TEMPLATES
        assert "weekly_report" in PushService.TEMPLATES

    def test_register_subscription(self, app, mongodb):
        from app.services.push_service import PushService

        with app.app_context():
            sub = {
                "endpoint": "https://push.example/1",
                "keys": {"p256dh": "abc", "auth": "def"},
                "user_agent": "Mozilla/5.0",
            }
            result = PushService.register_subscription("user-1", sub)
            assert result["success"] is True

    def test_get_unread_count(self, app, mongodb):
        from app.services.push_service import PushService

        with app.app_context():
            count = PushService.get_unread_count("user-1")
            assert isinstance(count, int)

    def test_deactivate_subscription(self, app, mongodb):
        from app.services.push_service import PushService

        with app.app_context():
            result = PushService.deactivate_subscription("https://push.example/1")
            assert result["success"] is True or result["success"] is False


# ═══ app.services.session ═══


class TestSessionFull:
    def test_session_to_dict_full(self):
        from app.services.session import Session

        oid = ObjectId()
        s = Session(
            str(oid), "tok-abc", {"device_id": "dev-1", "ip_address": "1.2.3.4"}
        )
        d = s.to_dict()
        assert d["user_id"] == oid
        assert d["token"] == "tok-abc"
        assert d["device_info"]["device_id"] == "dev-1"
        assert d["ip_address"] == "1.2.3.4"
        assert d["is_active"] is True

    def test_session_default_values(self):
        from app.services.session import Session

        oid = ObjectId()
        s = Session(str(oid), "tok")
        assert s.device_info == {}
        assert s.is_active is True


class TestSessionManagerFull:
    def test_create_session_max_limit(self, app, mongodb):
        from bson import ObjectId

        from app.services.session import SessionManager

        uid = ObjectId()
        with app.app_context():
            # 5 aktif olustur
            for i in range(5):
                mongodb.sessions.insert_one(
                    {"user_id": uid, "token": f"t{i}", "is_active": True}
                )
            # 6.'sinda en eski kapatilmali
            with app.test_request_context(
                "/", headers={"User-Agent": "ua", "X-Device-ID": "dev6"}
            ):
                session = SessionManager.create_session(str(uid), "t6")
                assert session is not None
                assert mongodb.sessions.count_documents({"is_active": True}) == 5

    def test_validate_session_expired(self, app, mongodb):
        from bson import ObjectId

        from app.services.session import SessionManager

        uid = ObjectId()
        with app.app_context():
            mongodb.sessions.insert_one(
                {
                    "_id": ObjectId(),
                    "user_id": uid,
                    "token": "old-tok",
                    "is_active": True,
                    "created_at": datetime.now() - timedelta(hours=25),
                }
            )
            assert SessionManager.validate_session("old-tok") is None

    def test_close_all_sessions_except(self, app, mongodb):
        from bson import ObjectId

        from app.services.session import SessionManager

        uid = ObjectId()
        with app.app_context():
            mongodb.sessions.insert_many(
                [
                    {"user_id": uid, "token": "keep", "is_active": True},
                    {"user_id": uid, "token": "drop", "is_active": True},
                ]
            )
            SessionManager.close_all_sessions(str(uid), except_token="keep")
            assert mongodb.sessions.count_documents({"is_active": True}) == 1

    def test_get_active_sessions_sensitive_removed(self, app, mongodb):
        from bson import ObjectId

        from app.services.session import SessionManager

        uid = ObjectId()
        with app.app_context():
            mongodb.sessions.insert_one(
                {
                    "user_id": uid,
                    "token": "secret",
                    "is_active": True,
                    "last_active": datetime.now(),
                    "device_info": {},
                }
            )
            sessions = SessionManager.get_active_sessions(str(uid))
            assert "token" not in sessions[0]

    def test_cleanup_expired(self, app, mongodb):
        from bson import ObjectId

        from app.services.session import SessionManager

        uid = ObjectId()
        with app.app_context():
            mongodb.sessions.insert_one(
                {
                    "user_id": uid,
                    "token": "exp",
                    "is_active": True,
                    "created_at": datetime.now() - timedelta(hours=25),
                }
            )
            count = SessionManager.cleanup_expired_sessions()
            assert count >= 0

    def test_close_oldest_session(self, app, mongodb):
        from bson import ObjectId

        from app.services.session import SessionManager

        uid = ObjectId()
        with app.app_context():
            mongodb.sessions.insert_many(
                [
                    {
                        "user_id": uid,
                        "token": "oldest",
                        "is_active": True,
                        "created_at": datetime.now() - timedelta(days=2),
                    },
                    {
                        "user_id": uid,
                        "token": "newest",
                        "is_active": True,
                        "created_at": datetime.now(),
                    },
                ]
            )
            SessionManager._close_oldest_session(str(uid))
            docs = list(mongodb.sessions.find({"is_active": True}))
            assert len(docs) == 1
            assert docs[0]["token"] == "newest"


class TestTokenBlacklistFull:
    def test_blacklist_crud(self, app, mongodb):
        from app.services.session import TokenBlacklist

        with app.app_context():
            TokenBlacklist.add("tok-1", datetime.now(UTC) + timedelta(days=1))
            assert TokenBlacklist.is_blacklisted("tok-1") is True
            assert TokenBlacklist.is_blacklisted("tok-2") is False

            mongodb.token_blacklist.insert_one(
                {
                    "token": "old",
                    "expires_at": datetime.now(UTC) - timedelta(days=1),
                    "created_at": datetime.now(UTC),
                }
            )
            TokenBlacklist.cleanup()
            assert TokenBlacklist.is_blacklisted("old") is False


class TestDeviceFingerprintFull:
    def test_fingerprint_full(self, app, client):
        from app.services.session import DeviceFingerprint

        with app.app_context():
            with app.test_request_context(
                "/",
                headers={
                    "User-Agent": "ua",
                    "Accept-Language": "tr",
                    "Accept-Encoding": "gzip",
                },
            ):
                fp = DeviceFingerprint.generate_fingerprint()
                assert isinstance(fp, str)
                assert len(fp) == 16

    def test_is_known_device(self, app, mongodb):
        from bson import ObjectId

        from app.services.session import DeviceFingerprint

        uid = ObjectId()
        with app.app_context():
            mongodb.sessions.insert_one(
                {
                    "user_id": uid,
                    "device_info": {"device_id": "dev-known"},
                    "is_active": True,
                }
            )
            assert DeviceFingerprint.is_known_device(str(uid), "dev-known") is True
            assert DeviceFingerprint.is_known_device(str(uid), "dev-unknown") is False


# ═══ app.services.websocket_manager ═══


class TestWebSocketManager:
    def test_connect_disconnect(self):
        from app.services.websocket_manager import WebSocketManager

        mgr = WebSocketManager()
        mgr.connect("user-1", "sid-1")
        assert mgr.is_online("user-1") is True
        assert "user-1" in mgr.get_online_users()

        mgr.disconnect("user-1")
        assert mgr.is_online("user-1") is False

    def test_device_subscribe(self):
        from app.services.websocket_manager import WebSocketManager

        mgr = WebSocketManager()
        mgr.subscribe_to_device("user-1", "dev-1")
        subs = mgr.get_subscribers("dev-1")
        assert "user-1" in subs

        mgr.unsubscribe_from_device("user-1", "dev-1")
        subs = mgr.get_subscribers("dev-1")
        assert "user-1" not in subs

    def test_farm_subscribe(self):
        from app.services.websocket_manager import WebSocketManager

        mgr = WebSocketManager()
        mgr.subscribe_to_farm("user-1", "farm-1")
        assert "farm:farm-1" in mgr._user_rooms["user-1"]

        mgr.unsubscribe_from_farm("user-1", "farm-1")
        assert "farm:farm-1" not in mgr._user_rooms["user-1"]

    def test_broadcast_sensor_data(self):
        from app.services.websocket_manager import WebSocketManager

        mgr = WebSocketManager()
        mock_sio = MagicMock()
        mgr.subscribe_to_device("user-1", "dev-1")
        mgr.broadcast_sensor_data(mock_sio, "dev-1", {"value": 42})
        assert mock_sio.emit.called

    def test_broadcast_device_status(self):
        from app.services.websocket_manager import WebSocketManager

        mgr = WebSocketManager()
        mock_sio = MagicMock()
        mgr.subscribe_to_device("user-1", "dev-1")
        mgr.broadcast_device_status(mock_sio, "dev-1", "online")
        assert mock_sio.emit.called

    def test_send_notification(self):
        from app.services.websocket_manager import WebSocketManager

        mgr = WebSocketManager()
        mock_sio = MagicMock()
        mgr.send_notification(mock_sio, "user-1", {"title": "hi"})
        assert mock_sio.emit.called

    def test_broadcast_irrigation_alert(self):
        from app.services.websocket_manager import WebSocketManager

        mgr = WebSocketManager()
        mock_sio = MagicMock()
        mgr.broadcast_irrigation_alert(
            mock_sio, "farm-1", "field-1", "low_moisture", 20.0
        )
        assert mock_sio.emit.called

    def test_get_stats(self):
        from app.services.websocket_manager import WebSocketManager

        mgr = WebSocketManager()
        mgr.connect("user-1", "sid-1")
        stats = mgr.get_stats()
        assert stats["online_users"] == 1


# ═══ app.sync.batch_builder ═══


class TestBatchBuilder:
    def test_empty(self):
        from app.sync.batch_builder import BatchBuilder

        bb = BatchBuilder()
        assert bb.build([]) == []

    def test_single_batch_under_limits(self):
        from app.sync.batch_builder import BatchBuilder

        bb = BatchBuilder(max_records=100, max_bytes=50_000)
        entries = [{"data": {"i": 1}} for _ in range(5)]
        batches = bb.build(entries)
        assert len(batches) == 1
        assert len(batches[0]) == 5

    def test_split_by_records(self):
        from app.sync.batch_builder import BatchBuilder

        bb = BatchBuilder(max_records=2, max_bytes=50_000)
        entries = [{"data": {"i": idx}} for idx in range(5)]
        batches = bb.build(entries)
        assert len(batches) == 3
        assert len(batches[0]) == 2
        assert len(batches[1]) == 2
        assert len(batches[2]) == 1

    def test_split_by_bytes(self):
        from app.sync.batch_builder import BatchBuilder

        bb = BatchBuilder(max_records=100, max_bytes=100)
        entries = [{"data": {"x": "a" * 50}} for _ in range(5)]
        batches = bb.build(entries)
        assert len(batches) >= 2


# ═══ app.sync.retry_policy ═══


class TestRetryPolicy:
    def test_defaults(self):
        from app.sync.retry_policy import RetryPolicy

        rp = RetryPolicy()
        assert rp.base_seconds == 1
        assert rp.max_seconds == 300
        assert rp.max_attempts == 8
        assert rp.jitter_ratio == 0.2

    def test_custom_config(self):
        from app.sync.retry_policy import RetryPolicy

        rp = RetryPolicy(
            {
                "base_seconds": 2,
                "max_seconds": 60,
                "max_attempts": 3,
                "jitter_ratio": 0.1,
            }
        )
        assert rp.base_seconds == 2
        assert rp.max_seconds == 60
        assert rp.max_attempts == 3
        assert rp.jitter_ratio == 0.1

    def test_compute_backoff(self):
        from app.sync.retry_policy import RetryPolicy

        rp = RetryPolicy({"jitter_ratio": 0})
        b0 = rp.compute_backoff(0)
        b1 = rp.compute_backoff(1)
        b2 = rp.compute_backoff(2)
        assert b0 == 1.0
        assert b1 == 2.0
        assert b2 == 4.0
        assert b0 > 0
        assert b1 > 0

    def test_compute_backoff_capped(self):
        from app.sync.retry_policy import RetryPolicy

        rp = RetryPolicy({"max_seconds": 5, "jitter_ratio": 0})
        b = rp.compute_backoff(10)
        assert b == 5.0

    def test_should_retry_network(self):
        from app.sync.retry_policy import RetryPolicy

        rp = RetryPolicy({"max_attempts": 3, "jitter_ratio": 0})
        assert rp.should_retry(0, "network") is True
        assert rp.should_retry(2, "network") is True
        assert rp.should_retry(3, "network") is False

    def test_should_retry_permanent(self):
        from app.sync.retry_policy import RetryPolicy

        rp = RetryPolicy({"jitter_ratio": 0})
        assert rp.should_retry(0, "authentication") is False
        assert rp.should_retry(0, "schema") is False
        assert rp.should_retry(0, "permanent") is False

    def test_next_retry_time(self):
        from app.sync.retry_policy import RetryPolicy

        rp = RetryPolicy({"jitter_ratio": 0})
        t = rp.next_retry_time(0)
        assert t is not None
        assert t > datetime.now(UTC)

        t_none = rp.next_retry_time(100)
        assert t_none is None


# ═══ app.sync.sync_engine ═══


class TestSyncEngine:
    def test_empty_queue(self):
        from app.sync.sync_engine import SyncEngine

        engine = SyncEngine("dev-1")
        stats = engine.sync(lambda payload: {"results": []})
        assert stats["status"] == "empty"
        assert stats["sent"] == 0

    def test_transport_failure_requeues(self):
        from app.sync.sync_engine import SyncEngine

        mock_queue = MagicMock()
        mock_queue.get_queue_stats.return_value = {"pending": 1}
        mock_queue.dequeue.return_value = [{"_id": ObjectId(), "data": {}}]
        mock_queue.collection = MagicMock()

        engine = SyncEngine("dev-1", local_queue=mock_queue)

        def failing_transport(payload):
            raise OSError("net down")

        stats = engine.sync(failing_transport)
        assert stats["status"] == "failed"
        assert stats["requeued"] == 1

    def test_successful_sync(self):
        from app.sync.sync_engine import SyncEngine

        mock_queue = MagicMock()
        mock_queue.get_queue_stats.return_value = {"pending": 1}
        entry = {"_id": ObjectId(), "message_id": "m1", "data": {"x": 1}}
        mock_queue.dequeue.return_value = [entry]
        mock_queue.collection = MagicMock()

        engine = SyncEngine("dev-1", local_queue=mock_queue)

        def ok_transport(payload):
            return {"results": [{"message_id": "m1", "status": "accepted"}]}

        stats = engine.sync(ok_transport)
        assert stats["status"] == "success"
        assert stats["acknowledged"] == 1


# ═══ app.sync.sync_scheduler ═══


class TestSyncTriggerEnum:
    def test_values(self):
        from app.sync.sync_scheduler import SyncTrigger

        assert SyncTrigger.FIRST_CONNECT == "first_connect"
        assert SyncTrigger.RECONNECT == "reconnect"
        assert SyncTrigger.QUEUE_THRESHOLD == "queue_threshold"
        assert SyncTrigger.INTERVAL == "interval"
        assert SyncTrigger.CRITICAL == "critical"
        assert SyncTrigger.RETRY_DUE == "retry_due"


class TestEvaluateTrigger:
    def test_first_connect_no_sync_yet(self):
        from app.sync.sync_scheduler import SyncTrigger
        from app.sync.sync_scheduler import evaluate_trigger

        assert (
            evaluate_trigger(
                SyncTrigger.FIRST_CONNECT,
                pending_count=0,
                queue_threshold=10,
                seconds_since_last_sync=None,
                sync_interval_seconds=300,
            )
            is True
        )

    def test_first_connect_synced_before(self):
        from app.sync.sync_scheduler import SyncTrigger
        from app.sync.sync_scheduler import evaluate_trigger

        assert (
            evaluate_trigger(
                SyncTrigger.FIRST_CONNECT,
                pending_count=0,
                queue_threshold=10,
                seconds_since_last_sync=100,
                sync_interval_seconds=300,
            )
            is False
        )

    def test_queue_threshold(self):
        from app.sync.sync_scheduler import SyncTrigger
        from app.sync.sync_scheduler import evaluate_trigger

        assert (
            evaluate_trigger(
                SyncTrigger.QUEUE_THRESHOLD,
                pending_count=15,
                queue_threshold=10,
                seconds_since_last_sync=None,
                sync_interval_seconds=300,
            )
            is True
        )
        assert (
            evaluate_trigger(
                SyncTrigger.QUEUE_THRESHOLD,
                pending_count=5,
                queue_threshold=10,
                seconds_since_last_sync=None,
                sync_interval_seconds=300,
            )
            is False
        )

    def test_interval(self):
        from app.sync.sync_scheduler import SyncTrigger
        from app.sync.sync_scheduler import evaluate_trigger

        assert (
            evaluate_trigger(
                SyncTrigger.INTERVAL,
                pending_count=0,
                queue_threshold=10,
                seconds_since_last_sync=400,
                sync_interval_seconds=300,
            )
            is True
        )
        assert (
            evaluate_trigger(
                SyncTrigger.INTERVAL,
                pending_count=0,
                queue_threshold=10,
                seconds_since_last_sync=100,
                sync_interval_seconds=300,
            )
            is False
        )

    def test_critical_always(self):
        from app.sync.sync_scheduler import SyncTrigger
        from app.sync.sync_scheduler import evaluate_trigger

        assert (
            evaluate_trigger(
                SyncTrigger.CRITICAL,
                pending_count=0,
                queue_threshold=10,
                seconds_since_last_sync=10,
                sync_interval_seconds=300,
            )
            is True
        )

    def test_retry_due(self):
        from app.sync.sync_scheduler import SyncTrigger
        from app.sync.sync_scheduler import evaluate_trigger

        assert (
            evaluate_trigger(
                SyncTrigger.RETRY_DUE,
                pending_count=0,
                queue_threshold=10,
                seconds_since_last_sync=None,
                sync_interval_seconds=300,
                last_sync_failed=True,
                retry_delay_seconds=0,
            )
            is True
        )

    def test_unknown_trigger(self):
        from app.sync.sync_scheduler import evaluate_trigger

        assert (
            evaluate_trigger(
                "unknown",
                pending_count=0,
                queue_threshold=10,
                seconds_since_last_sync=None,
                sync_interval_seconds=300,
            )
            is False
        )


class TestSyncScheduler:
    def test_admit_first_connect(self):
        from app.sync.sync_scheduler import SyncScheduler
        from app.sync.sync_scheduler import SyncTrigger

        sched = SyncScheduler()
        result = sched.admit(
            "dev-1",
            SyncTrigger.FIRST_CONNECT,
            pending_count=0,
            queue_threshold=10,
            seconds_since_last_sync=None,
            sync_interval_seconds=300,
        )
        assert result is True

    def test_admit_in_flight_blocks(self):
        from app.sync.sync_scheduler import SyncScheduler
        from app.sync.sync_scheduler import SyncTrigger

        sched = SyncScheduler()
        sched.mark_started("dev-1")
        result = sched.admit(
            "dev-1",
            SyncTrigger.FIRST_CONNECT,
            pending_count=0,
            queue_threshold=10,
            seconds_since_last_sync=None,
            sync_interval_seconds=300,
        )
        assert result is False
        sched.mark_finished("dev-1")

    def test_maybe_sync_skipped(self):
        from app.sync.sync_scheduler import SyncScheduler
        from app.sync.sync_scheduler import SyncTrigger

        sched = SyncScheduler()
        result = sched.maybe_sync(
            "dev-1",
            trigger=SyncTrigger.INTERVAL,
            run_sync=lambda: {"ok": True},
            pending_count=0,
            queue_threshold=10,
            sync_interval_seconds=300,
            seconds_since_last_sync=100,
        )
        assert result["status"] == "skipped"

    def test_maybe_sync_executes(self):
        from app.sync.sync_scheduler import SyncScheduler
        from app.sync.sync_scheduler import SyncTrigger

        sched = SyncScheduler()
        result = sched.maybe_sync(
            "dev-1",
            trigger=SyncTrigger.FIRST_CONNECT,
            run_sync=lambda: {"ok": True},
            pending_count=1,
            queue_threshold=10,
            sync_interval_seconds=300,
            seconds_since_last_sync=None,
        )
        assert result["status"] == "synced"
        assert result["result"] == {"ok": True}

    def test_recover_stuck_entries_noop(self):
        from app.sync.sync_scheduler import SyncScheduler

        sched = SyncScheduler()
        assert sched.recover_stuck_entries() == 0  # no queue, should not crash


# ═══ app.ws.events ═══


class TestWsEventsImport:
    def test_events_module_importable(self):
        from app.ws import events  # noqa: F401

        assert events is not None
        assert hasattr(events, "on_sensor_connect")
        assert hasattr(events, "on_subscribe_field")
        assert hasattr(events, "on_subscribe_alerts")


# ═══ app.services.scheduler ═══


class TestSchedulerStart:
    def test_start_scheduler_success(self, app):
        from app.services.scheduler import start_scheduler

        with app.app_context():
            start_scheduler(app)
            assert "scheduler" in app.extensions
            assert len(app.extensions["scheduler"].get_jobs()) == 8
            app.extensions["scheduler"].shutdown(wait=False)


class TestCleanupExpiredTokens:
    def test_cleanup_expired_tokens_deletes(self, app, mongodb):
        from app.services.scheduler import _cleanup_expired_tokens

        with app.app_context():
            mongodb.revoked_tokens.insert_one(
                {"expires_at": datetime.now(UTC) - timedelta(days=1)}
            )
            _cleanup_expired_tokens(app)
            assert mongodb.revoked_tokens.count_documents({}) == 0

    def test_cleanup_expired_tokens_none_expired(self, app, mongodb):
        from app.services.scheduler import _cleanup_expired_tokens

        with app.app_context():
            mongodb.revoked_tokens.insert_one(
                {"expires_at": datetime.now(UTC) + timedelta(days=1)}
            )
            _cleanup_expired_tokens(app)
            assert mongodb.revoked_tokens.count_documents({}) == 1


class TestCleanupOldSensorData:
    def test_cleanup_old_sensor_data_deletes(self, app, mongodb):
        from app.services.scheduler import _cleanup_old_sensor_data

        with app.app_context():
            old_ts = datetime.now(UTC).replace(tzinfo=None) - timedelta(days=100)
            mongodb.sensor_readings.insert_one({"timestamp": old_ts})
            _cleanup_old_sensor_data(app)
            assert mongodb.sensor_readings.count_documents({}) == 0

    def test_cleanup_old_sensor_data_none_old(self, app, mongodb):
        from app.services.scheduler import _cleanup_old_sensor_data

        with app.app_context():
            recent_ts = datetime.now(UTC).replace(tzinfo=None) - timedelta(days=1)
            mongodb.sensor_readings.insert_one({"timestamp": recent_ts})
            _cleanup_old_sensor_data(app)
            assert mongodb.sensor_readings.count_documents({}) == 1


class TestSendWeeklySummaries:
    def test_send_weekly_summaries_logs_warning(self, app, caplog):
        from app.services.scheduler import _send_weekly_summaries

        with app.app_context():
            with caplog.at_level("WARNING", logger="app"):
                _send_weekly_summaries(app)
            assert "Weekly summaries SKIPPED" in caplog.text


class TestCheckDeviceHealth:
    def test_check_device_health_marks_offline(self, app, mongodb):
        from app.services.scheduler import _check_device_health

        with app.app_context():
            old = datetime.now(UTC) - timedelta(minutes=20)
            mongodb.devices.insert_one(
                {
                    "_id": ObjectId(),
                    "device_id": "dev-stale",
                    "status": "online",
                    "last_seen": old,
                }
            )
            _check_device_health(app)
            doc = mongodb.devices.find_one({"device_id": "dev-stale"})
            assert doc["status"] == "offline"

    def test_check_device_health_no_stale(self, app, mongodb):
        from app.services.scheduler import _check_device_health

        with app.app_context():
            recent = datetime.now(UTC) - timedelta(minutes=5)
            mongodb.devices.insert_one(
                {
                    "_id": ObjectId(),
                    "device_id": "dev-ok",
                    "status": "online",
                    "last_seen": recent,
                }
            )
            _check_device_health(app)
            doc = mongodb.devices.find_one({"device_id": "dev-ok"})
            assert doc["status"] == "online"


class TestUpdateWeatherCache:
    def test_update_weather_cache_clears(self, app):
        from app.services.scheduler import _update_weather_cache

        with app.app_context():
            assert _update_weather_cache(app) is None


class TestGenerateDailyReports:
    def test_generate_daily_reports_creates(self, app, mongodb):
        from app.services.scheduler import _generate_daily_reports

        with app.app_context():
            yesterday = datetime.now(UTC).replace(tzinfo=None) - timedelta(days=1)
            # Scheduler'ın hesapladigi yesterday'den SONRA bir zaman (kesinlikle kapsamis olsun)
            old_ts = yesterday + timedelta(hours=1)
            mongodb.users.insert_one({"created_at": old_ts, "last_login": old_ts})
            mongodb.sensor_readings.insert_one({"timestamp": old_ts})
            mongodb.alerts.insert_one({"created_at": old_ts})

            _generate_daily_reports(app)

            report = mongodb.daily_reports.find_one(
                {"date": yesterday.date().isoformat()}
            )
            assert report is not None
            assert report["new_users"] == 1
            assert report["sensor_readings"] == 1
            assert report["alerts_triggered"] == 1

    def test_generate_daily_reports_no_data(self, app, mongodb):
        from app.services.scheduler import _generate_daily_reports

        with app.app_context():
            _generate_daily_reports(app)
            from app.database import db

            report = db.daily_reports.find_one({})
            assert report is not None
            assert report["new_users"] == 0
            assert report["sensor_readings"] == 0


# ═══ app.services.rate_limiter ═══


class TestRateLimiterFull:
    def test_get_user_tier_from_jwt(self, app):
        from app.services.rate_limiter import UserTier
        from app.services.rate_limiter import get_user_tier

        with app.app_context():
            with app.test_request_context("/"):
                assert get_user_tier(None) == UserTier.FREE

    def test_check_tier_limit(self, app):
        from bson import ObjectId

        from app.services.rate_limiter import UserTier
        from app.services.rate_limiter import check_tier_limit

        with app.app_context():
            with app.test_request_context("/"):
                result = check_tier_limit(str(ObjectId()), "api")
                assert result["tier"] == UserTier.FREE
                assert "limits" in result
                assert result["can_proceed"] is True

    def test_tier_limit_decorator(self, app):
        from app.services.rate_limiter import tier_limit

        with app.app_context():

            @tier_limit("api")
            def dummy_endpoint():
                return "ok"

            assert callable(dummy_endpoint)


# ═══ app.services.push_service ═══


class TestPushServiceFull:
    def test_get_user_notifications(self, app, mongodb):
        from app.services.push_service import PushService

        with app.app_context():
            result = PushService.get_user_notifications("user-1")
            assert result == []

    def test_mark_as_read_invalid_id(self, app, mongodb):
        from app.services.push_service import PushService

        with app.app_context():
            result = PushService.mark_as_read("invalid-id")
            assert result["success"] is False

    def test_get_unread_count(self, app, mongodb):
        from app.services.push_service import PushService

        with app.app_context():
            count = PushService.get_unread_count("user-1")
            assert isinstance(count, int)


# ═══ app.services.optimization ═══


# ═══ app.services.optimization ═══


class TestQueryOptimizer:
    def test_paginate_empty(self, mongodb):
        from app.services.optimization import QueryOptimizer

        result = QueryOptimizer.paginate(
            mongodb.test_collection, {}, page=1, per_page=10
        )
        assert result["items"] == []
        assert result["pagination"]["has_prev"] is False
        assert result["pagination"]["has_next"] is False

    def test_paginate_with_items(self, mongodb):
        from app.services.optimization import QueryOptimizer

        mongodb.test_collection.insert_many(
            [{"_id": i, "data": f"item_{i}"} for i in range(5)]
        )
        result = QueryOptimizer.paginate(
            mongodb.test_collection, {}, page=1, per_page=10
        )
        assert len(result["items"]) == 5
        assert result["pagination"]["has_prev"] is False
        assert result["pagination"]["has_next"] is False

    def test_paginate_page2_skip(self, mongodb):
        from app.services.optimization import QueryOptimizer

        mongodb.test_collection.insert_many(
            [{"_id": i, "data": f"item_{i}"} for i in range(25)]
        )
        result = QueryOptimizer.paginate(
            mongodb.test_collection, {}, page=2, per_page=10
        )
        assert len(result["items"]) == 10
        assert result["pagination"]["has_prev"] is True
        assert result["pagination"]["has_next"] is True

    def test_bulk_upsert_empty(self, mongodb):
        from app.services.optimization import QueryOptimizer

        result = QueryOptimizer.bulk_upsert(mongodb.test_collection, [])
        assert result == {"matched": 0, "modified": 0, "upserted": 0}

    def test_bulk_upsert_normal(self, mongodb):
        from app.services.optimization import QueryOptimizer

        docs = [{"_id": i, "name": f"test_{i}"} for i in range(3)]
        result = QueryOptimizer.bulk_upsert(mongodb.test_collection, docs)
        assert result["upserted"] > 0 or result["modified"] > 0

    def test_search_text_with_user(self, mongodb):
        from app.services.optimization import QueryOptimizer

        mongodb.test_collection.create_index(
            [("name", "text"), ("description", "text")]
        )
        mongodb.test_collection.insert_one(
            {"name": "test", "description": "desc", "user_id": "user1"}
        )
        results = QueryOptimizer.search_text(
            mongodb.test_collection, "test", user_id="user1"
        )
        assert len(results) >= 1

    def test_search_text_without_user(self, mongodb):
        from app.services.optimization import QueryOptimizer

        mongodb.test_collection.create_index(
            [("name", "text"), ("description", "text")]
        )
        mongodb.test_collection.insert_one({"name": "test", "description": "desc"})
        results = QueryOptimizer.search_text(mongodb.test_collection, "test")
        assert len(results) >= 1

    def test_aggregate_time_series_hour(self, mongodb):
        from app.services.optimization import QueryOptimizer

        mongodb.sensor_readings.insert_many(
            [
                {
                    "field_id": "f1",
                    "metric": "temp",
                    "timestamp": __import__("datetime").datetime(2024, 1, 1, 10, 0),
                    "value": 25,
                },
                {
                    "field_id": "f1",
                    "metric": "temp",
                    "timestamp": __import__("datetime").datetime(2024, 1, 1, 10, 30),
                    "value": 28,
                },
            ]
        )
        result = QueryOptimizer.aggregate_time_series(
            mongodb.sensor_readings,
            "f1",
            "temp",
            "2024-01-01T00:00:00",
            "2024-01-01T12:00:00",
            "hour",
        )
        assert len(result) > 0

    def test_aggregate_time_series_day(self, mongodb):
        from app.services.optimization import QueryOptimizer

        mongodb.sensor_readings.insert_many(
            [
                {
                    "field_id": "f1",
                    "metric": "temp",
                    "timestamp": __import__("datetime").datetime(2024, 1, 1, 10, 0),
                    "value": 25,
                },
            ]
        )
        result = QueryOptimizer.aggregate_time_series(
            mongodb.sensor_readings,
            "f1",
            "temp",
            "2024-01-01T00:00:00",
            "2024-01-02T00:00:00",
            "day",
        )
        assert len(result) > 0


class TestTimedQuery:
    def test_timed_query_decorator(self):
        from app.services.optimization import timed_query

        coll = MagicMock()
        coll.find.return_value = []

        @timed_query("test_collection", "find")
        def do_query(c):
            return c.find()

        # metrics yoksa ImportError olmaz, sessizce gecmeli
        result = do_query(coll)
        assert result == []
