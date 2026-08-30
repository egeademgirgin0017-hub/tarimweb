"""WebSocket modülü - Gerçek zamanlı sensör verileri."""
from flask_socketio import SocketIO, emit, join_room, leave_room
from flask import request
from app.core.security import decode_token
from app.database import db

socketio = SocketIO()


def init_socketio(app):
    """SocketIO'yu başlat."""
    socketio.init_app(
        app,
        async_mode=app.config.get("SOCKETIO_ASYNC_MODE", "threading"),
        # Redis kuyruğu → çoklu Gunicorn worker'ında WebSocket olayları
        # tüm worker'lara yayınlanır (yatay ölçekleme)
        message_queue=app.config.get("SOCKETIO_MESSAGE_QUEUE") or None,
    )
    
    @socketio.on("connect")
    def handle_connect():
        """Bağlantı kurulduğunda."""
        token = request.args.get("token")
        if not token:
            return False
        
        payload = decode_token(token)
        if not payload:
            return False
        
        user_id = payload.get("user_id")
        if user_id:
            join_room(f"user_{user_id}")
            emit("connected", {"status": "success", "user_id": user_id})
        return True
    
    @socketio.on("disconnect")
    def handle_disconnect():
        """Bağlantı kesildiğinde."""
        pass
    
    @socketio.on("subscribe_device")
    def handle_subscribe(data):
        """Cihaz kanalına abone ol."""
        device_id = data.get("device_id")
        if device_id:
            join_room(f"device_{device_id}")
            emit("subscribed", {"device_id": device_id})
    
    @socketio.on("unsubscribe_device")
    def handle_unsubscribe(data):
        """Cihaz kanalından çık."""
        device_id = data.get("device_id")
        if device_id:
            leave_room(f"device_{device_id}")
            emit("unsubscribed", {"device_id": device_id})
    
    return socketio


def broadcast_sensor_data(user_id, device_id, reading):
    """Sensör verisini bağlı kullanıcılara gönder."""
    socketio.emit("sensor_update", {
        "device_id": device_id,
        "reading": reading
    }, room=f"user_{user_id}")
    
    socketio.emit("sensor_update", {
        "device_id": device_id,
        "reading": reading
    }, room=f"device_{device_id}")


def broadcast_notification(user_id, notification):
    """Bildirim gönder."""
    socketio.emit("notification", notification, room=f"user_{user_id}")