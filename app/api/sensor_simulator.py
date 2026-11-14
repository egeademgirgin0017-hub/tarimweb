"""
TOPRAK - Sensor Simülatörü API (app/api/sensor_simulator.py)

Test amaçlı gerçekçi sensör verisi üretir ve WebSocket üzerinden broadcast eder.
Gerçek cihaz olmadan dashboard'daki canlı akışı test etmek için kullanilir.

Endpoints:
  POST /api/simulator/start    - Simulasyonu baslat
  POST /api/simulator/stop     - Simulasyonu durdur
  POST /api/simulator/trigger-alert  - Test alarmi tetikle
  GET  /api/simulator/status   - Simulasyon durumunu dondur
"""

from __future__ import annotations

import logging
import random
import threading
import time
from datetime import UTC
from datetime import datetime
from functools import wraps
from typing import Any
from typing import Dict

from flask import Blueprint
from flask import current_app
from flask import jsonify
from flask import request
from pymongo.errors import PyMongoError

from app.core.security import role_required
from app.core.security import user_auth_required
from app.database import db
from app.services.websocket import broadcast_alert
from app.services.websocket import broadcast_sensor_data

logger = logging.getLogger(__name__)

bp = Blueprint("sensor_simulator", __name__, url_prefix="/api/simulator")

# Simulasyon durumu
_simulator_state: Dict[str, Any] = {
    "running": False,
    "thread": None,
    "device_id": "sim-device-001",
    "interval_seconds": 5,
    "started_at": None,
    "readings_sent": 0,
    "alerts_sent": 0,
}

_lock = threading.Lock()


def _disabled_in_production(f):
    """Simulator production ortaminda devre disi (403)."""

    @wraps(f)
    def decorated(*args, **kwargs):
        if current_app.config.get("FLASK_ENV") == "production":
            return jsonify({"error": "Simulator production ortaminda devre disi"}), 403
        return f(*args, **kwargs)

    return decorated


def _generate_reading() -> Dict[str, Any]:
    """Gerçekçi bir sensör okuması ürete."""
    soil_moisture = round(random.uniform(30, 90), 1)
    temperature = round(random.uniform(15, 35), 1)
    humidity = round(random.uniform(40, 90), 1)
    ph = round(random.uniform(5.5, 7.5), 2)

    # Bazen anomali değerler ürete (%10 ihtimal)
    if random.random() < 0.1:
        anomaly = random.choice(["moisture", "temperature", "ph"])
        if anomaly == "moisture":
            soil_moisture = round(random.uniform(5, 25), 1)  # Çok kuru
        elif anomaly == "temperature":
            temperature = round(random.uniform(35, 45), 1)  # Aşırı sıcak
        elif anomaly == "ph":
            ph = round(random.uniform(4.0, 5.0), 2)  # Çok asitli

    return {
        "device_id": _simulator_state["device_id"],
        "temperature": temperature,
        "soil_moisture": soil_moisture,
        "humidity": humidity,
        "ph": ph,
        "timestamp": datetime.now(UTC).isoformat(),
    }


def _simulation_loop():
    """Arkaplanda calisan simulasyon dongusu."""
    logger.info("Sensor simulasyonu baslatildi: %s", _simulator_state["device_id"])

    while _simulator_state["running"]:
        reading = _generate_reading()

        # Veritabanina kaydet
        try:
            db.sensor_readings.insert_one(
                {
                    "device_id": reading["device_id"],
                    "payload": {
                        "temperature": reading["temperature"],
                        "soil_moisture": reading["soil_moisture"],
                        "humidity": reading["humidity"],
                        "ph": reading["ph"],
                    },
                    "metadata": {"source": "simulator"},
                    "created_at": datetime.now(UTC),
                }
            )
        except PyMongoError as exc:
            logger.debug("Simulator DB insert failed: %s", exc)

        # WebSocket ile broadcast
        broadcast_sensor_data(
            user_id="simulator",
            device_id=reading["device_id"],
            reading={
                "temperature": reading["temperature"],
                "soil_moisture": reading["soil_moisture"],
                "humidity": reading["humidity"],
                "ph": reading["ph"],
            },
        )

        _simulator_state["readings_sent"] += 1

        # %5 ihtimalle test alarmi tetikle
        if random.random() < 0.05:
            alert_payload = {
                "device_id": reading["device_id"],
                "event_type": random.choice(
                    ["high_temperature", "low_moisture", "ph_anomaly"]
                ),
                "severity": random.choice(["medium", "high"]),
                "message": f"Simülasyon alarmı: {reading['device_id']} cihazından anomali tespit edildi",
                "value": reading.get("temperature", 0),
                "threshold": 30,
                "timestamp": reading["timestamp"],
            }
            try:
                db.critical_events.insert_one(
                    {
                        **alert_payload,
                        "read": False,
                        "created_at": datetime.now(UTC),
                    }
                )
            except PyMongoError as exc:
                logger.debug("Simulator alert insert failed: %s", exc)

            broadcast_alert(reading["device_id"], alert_payload)
            _simulator_state["alerts_sent"] += 1

        time.sleep(_simulator_state["interval_seconds"])

    logger.info("Sensor simulasyonu durduruldu.")


@bp.route("/start", methods=["POST"])
@user_auth_required
@role_required("admin")
@_disabled_in_production
def start_simulator():
    """Simulasyonu baslatir."""
    with _lock:
        if _simulator_state["running"]:
            return (
                jsonify(
                    {
                        "message": "Simulator zaten calisiyor",
                        "state": _simulator_state,
                    }
                ),
                200,
            )

        data = request.get_json(silent=True) or {}
        device_id = data.get("device_id", "sim-device-001")
        interval = data.get("interval_seconds", 5)

        try:
            interval = int(interval)
            interval = max(1, min(interval, 60))
        except (TypeError, ValueError):
            interval = 5

        _simulator_state.update(
            {
                "running": True,
                "device_id": device_id,
                "interval_seconds": interval,
                "started_at": datetime.now(UTC).isoformat(),
                "readings_sent": 0,
                "alerts_sent": 0,
            }
        )

        thread = threading.Thread(target=_simulation_loop, daemon=True)
        _simulator_state["thread"] = thread
        thread.start()

        return (
            jsonify(
                {
                    "message": "Simulator baslatildi",
                    "device_id": device_id,
                    "interval_seconds": interval,
                }
            ),
            201,
        )


@bp.route("/stop", methods=["POST"])
@user_auth_required
@role_required("admin")
@_disabled_in_production
def stop_simulator():
    """Simulasyonu durdurur."""
    with _lock:
        if not _simulator_state["running"]:
            return jsonify({"message": "Simulator zaten durdurulmus"}), 200

        _simulator_state["running"] = False
        thread = _simulator_state.get("thread")
        if thread and thread.is_alive():
            thread.join(timeout=3)

        return (
            jsonify(
                {
                    "message": "Simulator durduruldu",
                    "readings_sent": _simulator_state["readings_sent"],
                    "alerts_sent": _simulator_state["alerts_sent"],
                }
            ),
            200,
        )


@bp.route("/status", methods=["GET"])
@user_auth_required
@role_required("admin")
@_disabled_in_production
def simulator_status():
    """Simulasyon durumunu dondurur."""
    with _lock:
        return (
            jsonify(
                {
                    "running": _simulator_state["running"],
                    "device_id": _simulator_state["device_id"],
                    "interval_seconds": _simulator_state["interval_seconds"],
                    "started_at": _simulator_state["started_at"],
                    "readings_sent": _simulator_state["readings_sent"],
                    "alerts_sent": _simulator_state["alerts_sent"],
                }
            ),
            200,
        )


@bp.route("/trigger-alert", methods=["POST"])
@user_auth_required
@role_required("admin")
@_disabled_in_production
def trigger_alert():
    """El ile bir test alarmi tetikler."""
    data = request.get_json(silent=True) or {}
    device_id = data.get("device_id", "sim-device-001")
    event_type = data.get("event_type", "manual_test")
    severity = data.get("severity", "high")
    message = data.get("message", f"El ile tetiklenen test alarmi: {device_id}")

    alert_payload = {
        "device_id": device_id,
        "event_type": event_type,
        "severity": severity,
        "message": message,
        "timestamp": datetime.now(UTC).isoformat(),
    }

    try:
        db.critical_events.insert_one(
            {**alert_payload, "read": False, "created_at": datetime.now(UTC)}
        )
    except PyMongoError as exc:
        logger.debug("Manual alert insert failed: %s", exc)

    broadcast_alert(device_id, alert_payload)
    _simulator_state["alerts_sent"] += 1

    return jsonify({"message": "Test alarmi tetiklendi", "alert": alert_payload}), 201
