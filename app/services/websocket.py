"""
WebSocket Manager - Real-time sensor data streaming, notifications, and live updates.
"""

import logging
import threading
import time
from collections import defaultdict
from datetime import UTC
from datetime import datetime

from flask_socketio import SocketIO
from flask_socketio import emit
from flask_socketio import join_room
from flask_socketio import leave_room
from pymongo.errors import PyMongoError

logger = logging.getLogger(__name__)

socketio = SocketIO()
_user_sessions: dict[str, set[str]] = defaultdict(set)
_room_subscribers: dict[str, set[str]] = defaultdict(set)
_sensor_last_reading: dict[str, dict] = {}


def init_socketio(app):
    """Initialize SocketIO with the Flask app."""
    # Test ortaminda message queue kullanma (flask-socketio test client queue ile calisamaz)
    message_queue = (
        None if app.config.get("TESTING") else app.config.get("SOCKETIO_MESSAGE_QUEUE")
    )
    socketio.init_app(
        app,
        cors_allowed_origins="*",
        async_mode=app.config.get("SOCKETIO_ASYNC_MODE", "threading"),
        message_queue=message_queue,
        logger=app.config.get("SOCKETIO_LOGGER", False),
        engineio_logger=app.config.get("SOCKETIO_ENGINEIO_LOGGER", False),
    )
    return socketio


def request_sid():
    """Get current request SID."""
    from flask import request

    return request.sid


def _ws_user_id(data):
    """WS event'indeki token'dan user_id çıkarır, yoksa None."""
    from flask import request as flask_request

    from app.core.auth import verify_token

    token = flask_request.args.get("token") or (
        data.get("token") if isinstance(data, dict) else None
    )
    payload = verify_token(token) if token else None
    return str(payload.get("user_id")) if payload and payload.get("user_id") else None


def _owns_farm(_db, farm_id: str, user_id: str) -> bool:
    """farm_id -> farms kaydının user_id'ye ait mi? (ObjectId/str uyumlu)."""
    from bson import ObjectId
    from bson.errors import InvalidId

    queries: list[dict[str, object]] = []
    try:
        queries.append({"_id": ObjectId(farm_id), "user_id": ObjectId(user_id)})
    except (InvalidId, TypeError):
        pass
    queries.append({"_id": farm_id, "user_id": user_id})
    queries.append({"_id": farm_id, "user_id": str(user_id)})
    for q in queries:
        try:
            if _db.farms.find_one(q):
                return True
        except (PyMongoError, TypeError, ValueError) as exc:
            logger.debug("farms sorgu hatasi: %s", exc)
            continue
    return False


def _owns_device(_db, device_id: str, user_id: str) -> bool:
    """device_id (ObjectId str veya custom device_id) kullanıcıya ait mi?"""
    from bson import ObjectId
    from bson.errors import InvalidId

    queries: list[dict[str, object]] = [
        {"device_id": str(device_id), "user_id": str(user_id)}
    ]
    try:
        queries.append({"_id": ObjectId(device_id), "user_id": str(user_id)})
        queries.append({"_id": ObjectId(device_id), "user_id": ObjectId(user_id)})
    except (InvalidId, TypeError):
        pass
    for q in queries:
        try:
            if _db.devices.find_one(q):
                return True
        except (PyMongoError, TypeError, ValueError) as exc:
            logger.debug("devices sorgu hatasi: %s", exc)
            continue
    return False


@socketio.on("connect")
def handle_connect():
    """Handle new WebSocket connection.

    Token dogrulamasi yapilir (query string: ?token=...).
    Gecersiz/eksik token ise baglanti reddedilir.
    Gecerli token ile baglanan kullanici otomatik olarak
    user_{user_id} odasina katilir.
    """
    # pragma: no cover - SocketIO event handler, gerçek zamanlı baglanti gerektirir
    from flask import request as flask_request

    from app.core.auth import verify_token

    token = flask_request.args.get("token")
    payload = verify_token(token) if token else None
    if not payload:
        # False donmek flask-socketio'da baglantiyi reddeder
        return False

    user_id = str(payload.get("user_id"))
    _user_sessions[user_id].add(request_sid())
    join_room(f"user_{user_id}")

    ws_stats.record_connection()
    emit(
        "connected",
        {
            "status": "ok",
            "user_id": user_id,
            "timestamp": datetime.now(UTC).isoformat(),
        },
    )


@socketio.on("disconnect")
def handle_disconnect():
    """Handle WebSocket disconnection."""
    # pragma: no cover - SocketIO event handler, gerçek zamanlı baglanti gerektirir
    ws_stats.record_disconnection()


@socketio.on("authenticate")
def handle_authenticate(data):
    """Authenticate WebSocket session with JWT token."""
    # pragma: no cover - SocketIO event handler, gerçek zamanlı baglanti gerektirir
    from app.core.auth import verify_token

    token = data.get("token")
    if not token:
        emit("error", {"message": "Token required"})
        return

    payload = verify_token(token)
    if not payload:
        emit("error", {"message": "Invalid token"})
        return

    user_id = payload.get("user_id")
    _user_sessions[user_id].add(request_sid())
    join_room(f"user_{user_id}")
    emit("authenticated", {"user_id": user_id, "status": "ok"})


@socketio.on("subscribe_farm")
def handle_subscribe_farm(data):
    """Subscribe to real-time farm updates (sahiplik kontrollü)."""
    # pragma: no cover - SocketIO event handler, gerçek zamanlı baglanti gerektirir
    from app.database import db as _db

    user_id = _ws_user_id(data)
    if not user_id:
        emit("error", {"message": "Unauthorized"})
        return

    farm_id = data.get("farm_id") if isinstance(data, dict) else None
    if not farm_id:
        emit("error", {"message": "farm_id required"})
        return

    if not _owns_farm(_db, farm_id, user_id):
        emit("error", {"message": "Forbidden: farm size ait değil"})
        return

    room = f"farm_{farm_id}"
    join_room(room)
    _room_subscribers[room].add(request_sid())
    emit("subscribed", {"room": room, "farm_id": farm_id})


@socketio.on("unsubscribe_farm")
def handle_unsubscribe_farm(data):
    """Unsubscribe from farm updates."""
    # pragma: no cover - SocketIO event handler, gerçek zamanlı baglanti gerektirir
    farm_id = data.get("farm_id")
    if not farm_id:
        return

    room = f"farm_{farm_id}"
    leave_room(room)
    _room_subscribers[room].discard(request_sid())
    emit("unsubscribed", {"room": room})


@socketio.on("subscribe_sensor")
def handle_subscribe_sensor(data):
    """Subscribe to real-time sensor data (cihaz sahipliği kontrollü)."""
    # pragma: no cover - SocketIO event handler, gerçek zamanlı baglanti gerektirir
    from app.database import db as _db

    user_id = _ws_user_id(data)
    if not user_id:
        emit("error", {"message": "Unauthorized"})
        return
    sensor_id = data.get("sensor_id") if isinstance(data, dict) else None
    if not sensor_id:
        emit("error", {"message": "sensor_id required"})
        return

    if not _owns_device(_db, sensor_id, user_id):
        emit("error", {"message": "Forbidden: cihaz size ait değil"})
        return

    room = f"sensor_{sensor_id}"
    join_room(room)
    _room_subscribers[room].add(request_sid())
    emit("subscribed", {"room": room, "sensor_id": sensor_id})


@socketio.on("subscribe_device")
def handle_subscribe_device(data):
    """Subscribe to real-time device updates (cihaz sahipliği kontrollü)."""
    # pragma: no cover - SocketIO event handler, gerçek zamanlı baglanti gerektirir
    from app.database import db as _db

    user_id = _ws_user_id(data)
    if not user_id:
        emit("error", {"message": "Unauthorized"})
        return
    device_id = data.get("device_id") if isinstance(data, dict) else None
    if not device_id:
        emit("error", {"message": "device_id required"})
        return

    if not _owns_device(_db, device_id, user_id):
        emit("error", {"message": "Forbidden: cihaz size ait değil"})
        return

    room = f"device_{device_id}"
    join_room(room)
    _room_subscribers[room].add(request_sid())
    emit("subscribed", {"room": room, "device_id": device_id})


@socketio.on("unsubscribe_device")
def handle_unsubscribe_device(data):
    """Unsubscribe from device updates."""
    # pragma: no cover - SocketIO event handler, gerçek zamanlı baglanti gerektirir
    device_id = data.get("device_id")
    if not device_id:
        return

    room = f"device_{device_id}"
    leave_room(room)
    _room_subscribers[room].discard(request_sid())
    emit("unsubscribed", {"room": room, "device_id": device_id})


@socketio.on("sensor_data")
def handle_sensor_data(data):
    """Receive and broadcast sensor data."""
    # pragma: no cover - SocketIO event handler, gerçek zamanlı baglanti gerektirir
    from app.database import db

    sensor_id = data.get("sensor_id")
    value = data.get("value")
    timestamp = data.get("timestamp", datetime.now(UTC).isoformat())

    if not sensor_id or value is None:
        emit("error", {"message": "sensor_id and value required"})
        return

    # Store in database
    reading = {
        "sensor_id": sensor_id,
        "value": value,
        "timestamp": timestamp,
        "received_at": datetime.now(UTC).isoformat(),
    }
    db.sensor_readings.insert_one(reading)

    # Update last reading cache
    _sensor_last_reading[sensor_id] = reading

    # Broadcast to subscribers
    room = f"sensor_{sensor_id}"
    emit("sensor_update", reading, room=room)

    # Check thresholds and send alerts if needed
    _check_sensor_thresholds(sensor_id, value)


def _check_sensor_thresholds(sensor_id, value):
    """Check if sensor value exceeds thresholds and emit alerts."""
    from app.database import db

    sensor = db.sensors.find_one({"_id": sensor_id})
    if not sensor:
        return

    min_val = sensor.get("min_threshold")
    max_val = sensor.get("max_threshold")
    farm_id = sensor.get("farm_id")

    alert = None
    if min_val is not None and value < min_val:
        alert = {
            "type": "below_minimum",
            "sensor_id": sensor_id,
            "value": value,
            "threshold": min_val,
            "message": f"{sensor.get('name', 'Sensor')} değeri alt sınırın altında: {value} < {min_val}",
        }
    elif max_val is not None and value > max_val:
        alert = {
            "type": "above_maximum",
            "sensor_id": sensor_id,
            "value": value,
            "threshold": max_val,
            "message": f"{sensor.get('name', 'Sensor')} değeri üst sınırın üstünde: {value} > {max_val}",
        }

    if alert:
        # Store alert
        db.alerts.insert_one(
            {
                **alert,
                "farm_id": farm_id,
                "created_at": datetime.now(UTC).isoformat(),
                "read": False,
            }
        )

        # Broadcast to farm subscribers
        room = f"farm_{farm_id}"
        emit("alert", alert, room=room)


def broadcast_to_farm(farm_id, event, data):
    """Broadcast event to all subscribers of a farm."""
    room = f"farm_{farm_id}"
    socketio.emit(event, data, room=room)


def broadcast_to_user(user_id, event, data):
    """Broadcast event to a specific user."""
    room = f"user_{user_id}"
    socketio.emit(event, data, room=room)


def broadcast_sensor_update(sensor_id, data):
    """Broadcast sensor update to subscribers."""
    room = f"sensor_{sensor_id}"
    socketio.emit("sensor_update", data, room=room)


def broadcast_sensor_data(user_id, device_id, reading):
    """Broadcast sensor reading to user and device rooms.

    Args:
        user_id: Hedef kullanıcı odası
        device_id: Hedef cihaz odası
        reading: Okunan sensör verisi
    """
    _sensor_last_reading[device_id] = reading
    payload = {
        "device_id": device_id,
        "reading": reading,
        "timestamp": datetime.now(UTC).isoformat(),
    }
    socketio.emit("sensor_update", payload, room=f"user_{user_id}")
    socketio.emit("sensor_update", payload, room=f"device_{device_id}")
    ws_stats.record_message_sent()


def broadcast_notification(user_id, notification):
    """Broadcast notification to a user room.

    Args:
        user_id: Hedef kullanıcı
        notification: Bildirim payload'ı
    """
    socketio.emit("notification", notification, room=f"user_{user_id}")
    ws_stats.record_message_sent()


def broadcast(event, data):
    """Broadcast event to all connected clients."""
    socketio.emit(event, data)


def get_sensor_last_reading(sensor_id):
    """Get last cached sensor reading."""
    return _sensor_last_reading.get(sensor_id)


def get_farm_subscribers(farm_id):
    """Get subscriber count for a farm."""
    room = f"farm_{farm_id}"
    return len(_room_subscribers.get(room, set()))


class WebSocketStats:
    """WebSocket connection statistics."""

    _instance = None
    _lock = threading.Lock()

    def __new__(cls):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance.stats = {
                        "total_connections": 0,
                        "active_connections": 0,
                        "messages_sent": 0,
                        "messages_received": 0,
                        "start_time": time.time(),
                    }
        return cls._instance

    def record_connection(self):
        self.stats["total_connections"] += 1
        self.stats["active_connections"] += 1

    def record_disconnection(self):
        self.stats["active_connections"] -= 1

    def record_message_sent(self):
        self.stats["messages_sent"] += 1

    def record_message_received(self):
        self.stats["messages_received"] += 1

    def get_stats(self):
        uptime = time.time() - self.stats["start_time"]
        return {
            **self.stats,
            "uptime_seconds": uptime,
            "uptime_hours": round(uptime / 3600, 2),
        }


ws_stats = WebSocketStats()
