"""
Gerçek Zamanlı Sensör Veri Akışı
===================================
WebSocket ile canlı sensör verisi gönderimi.
"""

from datetime import UTC, datetime
from flask import Blueprint, jsonify, request
from flask_socketio import emit, join_room, leave_room

from app.core.security import user_auth_required
from app.database import db

sensor_stream_bp = Blueprint("sensor_stream", __name__, url_prefix="/api/sensor-stream")

# Aktif sensör bağlantıları
active_sensors = {}


@sensor_stream_bp.route("/devices/<device_id>/latest", methods=["GET"])
@user_auth_required
def get_latest_reading(device_id):
    """Cihazın son sensör okumasını getir."""
    try:
        reading = db.sensor_readings.find_one({"device_id": device_id}, sort=[("timestamp", -1)])
        if not reading:
            return jsonify({"error": "Veri bulunamadı"}), 404

        reading["_id"] = str(reading["_id"])
        if "timestamp" in reading:
            reading["timestamp"] = reading["timestamp"].isoformat()

        return jsonify(reading), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@sensor_stream_bp.route("/devices/<device_id>/history", methods=["GET"])
@user_auth_required
def get_device_history(device_id):
    """Cihazın sensör geçmişini getir."""
    try:
        limit = min(int(request.args.get("limit", 100)), 1000)
        hours = int(request.args.get("hours", 24))

        from datetime import datetime, timedelta

        since = datetime.now(UTC).replace(tzinfo=None) - timedelta(hours=hours)

        readings = list(
            db.sensor_readings.find({"device_id": device_id, "timestamp": {"$gte": since}})
            .sort("timestamp", -1)
            .limit(limit)
        )

        for r in readings:
            r["_id"] = str(r["_id"])
            if "timestamp" in r:
                r["timestamp"] = r["timestamp"].isoformat()

        return jsonify({"readings": readings, "count": len(readings)}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# WebSocket event handlers
def init_socketio_handlers(socketio):
    """SocketIO event handler'larını kaydet."""

    @socketio.on("subscribe_sensor")
    def handle_subscribe(data):
        """Sensör verilerine abone ol."""
        device_id = data.get("device_id")
        if device_id:
            join_room(device_id)
            emit("subscribed", {"device_id": device_id, "status": "ok"})

    @socketio.on("unsubscribe_sensor")
    def handle_unsubscribe(data):
        """Sensör verilerinden ayrıl."""
        device_id = data.get("device_id")
        if device_id:
            leave_room(device_id)
            emit("unsubscribed", {"device_id": device_id, "status": "ok"})

    @socketio.on("sensor_data")
    def handle_sensor_data(data):
        """Sensör verisini kaydet ve yayınla."""
        device_id = data.get("device_id")
        if not device_id:
            return

        # Veritabanına kaydet
        reading = {
            "device_id": device_id,
            "timestamp": __import__("datetime").datetime.now(UTC).replace(tzinfo=None),
            "soil_moisture": data.get("soil_moisture"),
            "temperature": data.get("temperature"),
            "humidity": data.get("humidity"),
            "light": data.get("light"),
            "battery": data.get("battery"),
        }

        try:
            db.sensor_readings.insert_one(reading)
        except Exception:
            pass

        # Odada yayınla
        emit(
            "new_reading",
            {
                "device_id": device_id,
                "data": {k: v for k, v in reading.items() if k not in ("_id", "timestamp")},
                "timestamp": reading["timestamp"].isoformat(),
            },
            room=device_id,
        )
