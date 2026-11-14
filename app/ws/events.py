"""WebSocket (SocketIO) event handler'ları.

Bu modül /sensor ve /alerts namespace'leri için
bağlantı, mesaj ve abonelik olaylarını işler.
"""

import logging

from flask_socketio import emit
from flask_socketio import join_room
from flask_socketio import leave_room

from app.services.websocket import socketio

logger = logging.getLogger(__name__)


# ── /sensor namespace ──
@socketio.on("connect", namespace="/sensor")
def on_sensor_connect():
    """Sensör namespace'ine istemci bağlandığında."""
    logger.info("Sensor WS: client connected")
    emit("connected", {"status": "ok", "namespace": "/sensor"}, namespace="/sensor")


@socketio.on("disconnect", namespace="/sensor")
def on_sensor_disconnect():
    """Sensör namespace'inden istemci ayrıldığında."""
    logger.info("Sensor WS: client disconnected")


@socketio.on("subscribe_field", namespace="/sensor")
def on_subscribe_field(data):
    """İstemci belirli bir tarla odasına abone olur."""
    field_id = data.get("field_id") if data else None
    if field_id:
        join_room(f"field:{field_id}", namespace="/sensor")
        emit(
            "subscribed",
            {"field_id": field_id, "status": "subscribed"},
            namespace="/sensor",
            room=f"field:{field_id}",
        )


@socketio.on("unsubscribe_field", namespace="/sensor")
def on_unsubscribe_field(data):
    """İstemci tarla odasından ayrılır."""
    field_id = data.get("field_id") if data else None
    if field_id:
        leave_room(f"field:{field_id}", namespace="/sensor")
        emit(
            "unsubscribed",
            {"field_id": field_id, "status": "unsubscribed"},
            namespace="/sensor",
            room=f"field:{field_id}",
        )


# ── /alerts namespace ──
@socketio.on("connect", namespace="/alerts")
def on_alerts_connect():
    """Uyarı namespace'ine istemci bağlandığında."""
    logger.info("Alerts WS: client connected")
    emit(
        "connected",
        {"status": "ok", "namespace": "/alerts"},
        namespace="/alerts",
    )


@socketio.on("disconnect", namespace="/alerts")
def on_alerts_disconnect():
    """Uyarı namespace'inden istemci ayrıldığında."""
    logger.info("Alerts WS: client disconnected")


@socketio.on("subscribe_alerts", namespace="/alerts")
def on_subscribe_alerts(data):
    """İstemci tüm uyarı odasına abone olur."""
    join_room("alerts:all", namespace="/alerts")
    emit(
        "subscribed",
        {"status": "subscribed", "room": "alerts:all"},
        namespace="/alerts",
        room="alerts:all",
    )
