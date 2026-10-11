"""IoT sensor data endpoints.

Routes:
- POST /heartbeat                         - device heartbeat (auto-register)
- POST /data                              - sensor data upload (device auth)
"""

import logging
from datetime import UTC
from datetime import datetime

from flask import Blueprint
from flask import jsonify
from flask import request

from app import limiter
from app.core.security import device_auth_required
from app.database import db
from app.iot.manager import iot_manager
from app.iot.models import ClockReliability
from app.iot.models import resolve_measurement_time
from app.schemas import ApiResponse

logger = logging.getLogger(__name__)

iot_bp = Blueprint("iot_sensor", __name__, url_prefix="/api/iot")


def _ensure_device_registered(device_id, device_type="esp32", **extra):
    """Return existing device or None (no auto-register for security)."""
    device = db.devices.find_one({"device_id": device_id})
    if device:
        return device, False
    return None, False


@iot_bp.route("/heartbeat", methods=["POST"])
@limiter.limit("60 per minute")
def heartbeat():
    """Device heartbeat - auto-register + authorization check."""
    data = request.get_json()
    if not data:
        return (
            jsonify(ApiResponse(success=False, error="JSON body gerekli").__dict__),
            400,
        )
    device_id = data.get("device_id")
    if not device_id:
        return (
            jsonify(ApiResponse(success=False, error="device_id gerekli").__dict__),
            400,
        )

    # 1) Cihaz kaydli mi? Yoksa hatirlatma mesaji (DB write engeli)
    device, _was_new = _ensure_device_registered(
        device_id,
        device_type=data.get("device_type", "esp32"),
        firmware_version=data.get("firmware_version"),
        ip_address=request.remote_addr,
        location=data.get("location"),
    )
    if device is None:
        return (
            jsonify(
                ApiResponse(
                    success=False,
                    error="Cihaz kayitli degil. Once kullanici/admin panelinden kaydedin.",
                    data={"device_id": device_id, "authorized": False},
                ).__dict__
            ),
            404,
        )

    # 2) Yetki kontrolü - admin onay gelene kadar veri kabul etme
    if not device.get("authorized", False):
        return (
            jsonify(
                ApiResponse(
                    success=False,
                    error="Cihaz yetkisi yok. Admin panelinden yetkilendirin.",
                ).__dict__
            ),
            403,
        )

    # 3) Yetkili heartbeat guncelle
    iot_manager.heartbeat(
        device_id=device_id,
        device_type=data.get("device_type", "esp32"),
        battery_level=data.get("battery_level"),
        firmware_version=data.get("firmware_version"),
        signal_strength=data.get("rssi"),
        ip_address=request.remote_addr,
    )

    # 4) Bekleyen komutlar kontrol et
    commands = iot_manager.get_pending_commands(device_id)

    return jsonify(
        ApiResponse(
            success=True,
            data={
                "commands": commands,
                "device_name": device.get("device_name"),
                "user_id": device.get("user_id"),
            },
        ).__dict__
    )


@iot_bp.route("/data", methods=["POST"])
@limiter.limit("120 per minute")
@device_auth_required
def sensor_data():
    """Sensör verisi al ve kaydet (yalnızca yetkili, token'lı cihazlar)."""
    data = request.get_json()
    if not data:
        return (
            jsonify(ApiResponse(success=False, error="JSON body gerekli").__dict__),
            400,
        )

    device_id = data.get("device_id")
    readings = data.get("readings", [])

    if not device_id or not readings:
        return (
            jsonify(
                ApiResponse(
                    success=False, error="device_id ve readings gerekli"
                ).__dict__
            ),
            400,
        )

    # Token sahipliği + yetki kontrolü: device-token başka bir cihazın
    # adına veri gönderemez (token'sız auto-register yolu burada kapalı).
    device = request.device
    if device.get("device_id") != device_id:
        return (
            jsonify(
                ApiResponse(
                    success=False, error="device_id, token sahibiyle eşleşmiyor"
                ).__dict__
            ),
            403,
        )

    if not device.get("authorized", False):
        return (
            jsonify(
                ApiResponse(
                    success=False,
                    error="Cihaz yetkisi yok. Admin panelinden yetkilendirin.",
                ).__dict__
            ),
            403,
        )

    # Heartbeat güncelle
    iot_manager.heartbeat(device_id=device_id)

    # Verileri kaydet — TEK ŞEMA: sensor_readings (dashboard/stats/GDPR ile aynı).
    # Girdi: {"type": "temperature"|"humidity"|"soil_moisture"|"light", "value": n}
    # Kayıt: {"temperature":..,"humidity":..,"soil_moisture":..,"light":..,
    #         metadata:{device_id, user_id}, timestamp}
    saved = []

    allowed_types = {"temperature", "humidity", "soil_moisture", "light"}
    now = datetime.now(UTC).replace(tzinfo=None)
    owner_id = device.get("user_id")
    canonical_id = str(device.get("_id"))
    # Senaryo K (§7) — cihaz saati güvenilirliği: payload'da verilmediyse
    # UNKNOWN sayılır; kesin/doğru zaman gibi sunulmaz.
    clock_reliability = data.get("clock_reliability") or ClockReliability.UNKNOWN.value

    for reading in readings:
        if not isinstance(reading, dict):
            continue
        rtype = reading.get("type")
        value = reading.get("value")
        if (
            rtype not in allowed_types
            or not isinstance(value, (int, float))
            or isinstance(value, bool)
        ):
            continue
        ts = reading.get("timestamp") or now
        if isinstance(ts, str):
            try:
                ts = datetime.fromisoformat(ts.replace("Z", ""))
            except ValueError:
                ts = now
        # Senaryo K — yanlış saat: mutlak güveni olmayan cihaz zamanı
        # kesin kabul edilmez; sunucu alım zamanı birincil, cihaz değeri
        # `reported_timestamp` olarak ikincil saklanır (§7).
        ts, clock_trusted, reported_ts = resolve_measurement_time(
            ts, clock_reliability, now
        )
        metadata = {
            "device_id": canonical_id,
            "user_id": owner_id,
            "clock_reliability": clock_reliability,
        }
        if not clock_trusted and reported_ts is not None:
            metadata["reported_timestamp"] = reported_ts
        record = {
            "timestamp": ts,
            "metadata": metadata,
            "temperature": value if rtype == "temperature" else None,
            "humidity": value if rtype == "humidity" else None,
            "soil_moisture": value if rtype == "soil_moisture" else None,
            "light": value if rtype == "light" else None,
        }
        result = db.sensor_readings.insert_one(record)
        saved.append(str(result.inserted_id))

    if not saved:
        return (
            jsonify(
                ApiResponse(
                    success=False,
                    error="Kaydedilebilir ölçüm yok (type: temperature|humidity|soil_moisture|light, value sayısal olmalı)",
                ).__dict__
            ),
            400,
        )

    # Canlı WebSocket verisi + eşik bildirimi (sensors/routes.py akışıyla aynı).
    # Hata olsa bile veri kaydedilmiş olur; yayın/bildirim hatası sadece loglanır.
    try:
        values = {
            "temperature": None,
            "humidity": None,
            "soil_moisture": None,
            "light": None,
        }
        for reading in readings:
            if isinstance(reading, dict) and reading.get("type") in values:
                values[reading["type"]] = reading.get("value")

        from app.services.notifications import evaluate_reading
        from app.services.websocket import broadcast_sensor_data

        broadcast_sensor_data(owner_id, canonical_id, {**values, "timestamp": now})
        evaluate_reading(owner_id, canonical_id, device.get("farm_id"), values)

        # Otomasyon motoruna bağla (9.22 / P0-10). `sensor_data_received`
        # handler'ı daha önce HİÇBİR yol tarafından emit edilmiyordu:
        # handler kümesi {sensor_data_received, irrigation_completed,
        # weather_updated} ile emit kümesi {irrigation_triggered,
        # alert_sent, irrigation_postponed} kesişimi boştu → 12 kuralın
        # hiçbiri üretimde tetiklenmiyordu. Kural koşulları `moisture`
        # beklediği için payload kanonik alanlarla birlikte veriliyor.
        from app.services.automation import EventBus

        EventBus.emit(
            "sensor_data_received",
            {
                "user_id": owner_id,
                "device_id": canonical_id,
                "farm_id": device.get("farm_id"),
                "field_id": device.get("field_id"),
                "moisture": values["soil_moisture"],
                "temperature": values["temperature"],
                "humidity": values["humidity"],
                "light": values["light"],
                "timestamp": now,
            },
        )
    except (ImportError, RuntimeError, TypeError, ValueError, AttributeError) as exc:
        logger.warning("Broadcast/bildirim hatası: %s", exc)

    return jsonify(
        ApiResponse(
            success=True, data={"saved_count": len(saved), "ids": saved}
        ).__dict__
    )
