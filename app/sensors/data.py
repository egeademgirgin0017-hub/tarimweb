"""
Sensör Veri Akışı Servisi
===========================
Sensör verilerini kaydet ve getir.
"""

from datetime import UTC
from datetime import datetime
from datetime import timedelta

from flask import Blueprint
from flask import jsonify
from flask import request
from pymongo.errors import PyMongoError

from app.core.security import user_auth_required
from app.database import db

sensors_data_bp = Blueprint("sensors_data", __name__, url_prefix="/api/sensors")


@sensors_data_bp.route("/readings", methods=["POST"])
@user_auth_required
def save_reading():
    """Sensör okumasını kaydet."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Geçersiz JSON gövdesi"}), 400

    try:
        reading = {
            "device_id": data.get("device_id"),
            "user_id": request.user_id,
            "soil_moisture": data.get("soil_moisture"),
            "temperature": data.get("temperature"),
            "humidity": data.get("humidity"),
            "light": data.get("light"),
            "battery": data.get("battery"),
            "timestamp": datetime.now(UTC),
        }

        result = db.sensor_readings.insert_one(reading)
        reading["_id"] = str(result.inserted_id)

        return jsonify({"message": "Veri kaydedildi", "reading": reading}), 201
    except (PyMongoError, TypeError, ValueError, AttributeError) as e:
        return jsonify({"error": str(e)}), 500


@sensors_data_bp.route("/readings/<device_id>", methods=["GET"])
@user_auth_required
def get_readings(device_id):
    """Sensör okumalarını getir."""
    try:
        limit = int(request.args.get("limit", 100))
        hours = int(request.args.get("hours", 24))
    except (TypeError, ValueError):
        return jsonify({"error": "limit ve hours sayısal olmalı"}), 400
    if not 1 <= limit <= 1000 or hours <= 0:
        return jsonify({"error": "limit 1-1000, hours pozitif olmalı"}), 400

    try:
        since = datetime.now(UTC) - timedelta(hours=hours)

        readings = list(
            db.sensor_readings.find(
                {"device_id": device_id, "timestamp": {"$gte": since}}
            )
            .sort("timestamp", -1)
            .limit(limit)
        )

        for r in readings:
            r["_id"] = str(r["_id"])
            if "timestamp" in r:
                r["timestamp"] = r["timestamp"].isoformat()

        return jsonify({"readings": readings, "count": len(readings)}), 200
    except (PyMongoError, TypeError, ValueError, AttributeError) as e:
        return jsonify({"error": str(e)}), 500


@sensors_data_bp.route("/latest/<device_id>", methods=["GET"])
@user_auth_required
def get_latest_reading(device_id):
    """Son sensör okumasını getir."""
    try:
        reading = db.sensor_readings.find_one(
            {"device_id": device_id}, sort=[("timestamp", -1)]
        )

        if not reading:
            return jsonify({"error": "Veri bulunamadı"}), 404

        reading["_id"] = str(reading["_id"])
        if "timestamp" in reading:
            reading["timestamp"] = reading["timestamp"].isoformat()

        return jsonify(reading), 200
    except (PyMongoError, TypeError, ValueError, AttributeError) as e:
        return jsonify({"error": str(e)}), 500


@sensors_data_bp.route("/stats/<device_id>", methods=["GET"])
@user_auth_required
def get_sensor_stats(device_id):
    """Sensör istatistikleri."""
    try:
        hours = int(request.args.get("hours", 24))
    except (TypeError, ValueError):
        return jsonify({"error": "hours sayısal olmalı"}), 400
    if hours <= 0:
        return jsonify({"error": "hours pozitif olmalı"}), 400

    try:
        since = datetime.now(UTC) - timedelta(hours=hours)

        pipeline = [
            {"$match": {"device_id": device_id, "timestamp": {"$gte": since}}},
            {
                "$group": {
                    "_id": None,
                    "avg_temperature": {"$avg": "$temperature"},
                    "avg_humidity": {"$avg": "$humidity"},
                    "avg_soil_moisture": {"$avg": "$soil_moisture"},
                    "min_temperature": {"$min": "$temperature"},
                    "max_temperature": {"$max": "$temperature"},
                    "readings_count": {"$sum": 1},
                }
            },
        ]

        result = list(db.sensor_readings.aggregate(pipeline))

        if not result:
            return jsonify({"error": "Veri bulunamadı"}), 404

        stats = result[0]
        stats.pop("_id", None)

        return jsonify(stats), 200
    except (PyMongoError, TypeError, ValueError, AttributeError) as e:
        return jsonify({"error": str(e)}), 500
