"""
IoT API Endpoint'leri

ESP32-S3 cihazları için:
- Heartbeat (otomatik kayıt + yetkilendirme kontrolü)
- Sensör verisi gönderme (yetkili cihazlar)
- Komut alma
- Durum sorgulama
"""

import logging
import os
from datetime import UTC
from datetime import datetime

from flask import Blueprint
from flask import jsonify
from flask import request
from flask import send_file

from app import limiter
from app.core.security import device_auth_required
from app.core.security import role_required
from app.core.security import user_auth_required
from app.database import db
from app.iot.manager import iot_manager
from app.iot.ota import OTAManager
from app.schemas import ApiResponse

logger = logging.getLogger(__name__)

iot_bp = Blueprint("iot", __name__, url_prefix="/api/iot")


def _ensure_device_registered(device_id, device_type="esp32", **extra):
    """Kayıtlı ESP32 cihazını döndürür, kayıtlı değilse 404 için None döner.

    Not: Güvenlik nedeniyle auth'suz otomatik kayıt kapalıdır. Cihazlar önce
    ``POST /api/devices/register`` (kullanıcı) veya admin paneli ile açılır,
    heartbeat sadece mevcut kayıtları günceller.
    """
    device = db.devices.find_one({"device_id": device_id})
    if device:
        return device, False
    return None, False


@iot_bp.route("/heartbeat", methods=["POST"])
@limiter.limit("60 per minute")
def heartbeat():
    """Cihaz heartbeat — otomatik kayıt + yetkilendirme kontrolü."""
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

    # 1) Cihaz kayıtlı mı? Kayıtsız cihaza satır açma (DB write engeli).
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
                    error="Cihaz kayıtlı değil. Önce kullanıcı/admin panelinden kaydedin.",
                    data={"device_id": device_id, "authorized": False},
                ).__dict__
            ),
            404,
        )

    # 2) Yetki kontrolü — admin onayı gelene kadar veri kabul etme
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

    # 3) Yetkili — heartbeat güncelle
    iot_manager.heartbeat(
        device_id=device_id,
        device_type=data.get("device_type", "esp32"),
        battery_level=data.get("battery_level"),
        firmware_version=data.get("firmware_version"),
        signal_strength=data.get("rssi"),
        ip_address=request.remote_addr,
    )

    # 4) Bekleyen komutları kontrol et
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
    from datetime import datetime as _dt

    allowed_types = {"temperature", "humidity", "soil_moisture", "light"}
    now = datetime.now(UTC).replace(tzinfo=None)
    owner_id = device.get("user_id")
    canonical_id = str(device.get("_id"))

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
                ts = _dt.fromisoformat(ts.replace("Z", ""))
            except ValueError:
                ts = now
        record = {
            "timestamp": ts,
            "metadata": {"device_id": canonical_id, "user_id": owner_id},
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


@iot_bp.route("/devices", methods=["GET"])
@user_auth_required
@role_required("admin")
def list_devices():
    """Cihaz listesi (yalnızca admin)."""
    devices = iot_manager.get_all_devices()
    return jsonify(
        ApiResponse(
            success=True,
            data={"devices": devices, "count": len(devices)},
        ).__dict__
    )


@iot_bp.route("/devices/<device_id>", methods=["GET"])
@user_auth_required
def get_device(device_id):
    """Cihaz detayı"""
    device = iot_manager.get_device(device_id)
    if not device:
        return (
            jsonify(ApiResponse(success=False, error="Cihaz bulunamadı").__dict__),
            404,
        )

    return jsonify(ApiResponse(success=True, data=device).__dict__)


@iot_bp.route("/devices/<device_id>/command", methods=["POST"])
@user_auth_required
@role_required("admin")
def send_command(device_id):
    """Cihazla komut gönder (yalnızca admin)."""
    data = request.get_json()
    command = data.get("command")
    payload = data.get("payload", {})

    if not command:
        return (
            jsonify(ApiResponse(success=False, error="command gerekli").__dict__),
            400,
        )

    success = iot_manager.send_command(device_id, command, payload)

    if not success:
        return (
            jsonify(ApiResponse(success=False, error="Cihaz bulunamadı").__dict__),
            404,
        )

    return jsonify(
        ApiResponse(success=True, message=f"Komut kuyruğa eklendi: {command}").__dict__
    )


@iot_bp.route("/stats", methods=["GET"])
@user_auth_required
@role_required("admin")
def iot_stats():
    """IoT istatistikleri (yalnızca admin)."""
    return jsonify(ApiResponse(success=True, data=iot_manager.get_stats()).__dict__)


@iot_bp.route("/health", methods=["GET"])
@user_auth_required
def iot_health():
    """IoT modülü sağlık durumu"""
    stats = iot_manager.get_stats()
    stale_devices = iot_manager.check_stale_devices()

    return jsonify(
        ApiResponse(
            success=True,
            data={
                "stats": stats,
                "stale_devices": stale_devices,
                "status": "healthy" if stats["online"] > 0 else "degraded",
            },
        ).__dict__
    )


# --- OTA (Over-The-Air) firmware guncellemeleri -----------------------------


@iot_bp.route("/ota/check", methods=["POST"])
@limiter.limit("30 per minute")
@device_auth_required
def ota_check():
    """Cihaz icin yeni firmware var mi kontrol eder."""
    data = request.get_json(silent=True) or {}
    device_id = data.get("device_id")
    if not device_id:
        return (
            jsonify(ApiResponse(success=False, error="device_id gerekli").__dict__),
            400,
        )

    update = OTAManager.check_update(device_id)
    if update is None:
        return (
            jsonify(ApiResponse(success=False, error="Cihaz bulunamadi").__dict__),
            404,
        )

    return jsonify(ApiResponse(success=True, data=update).__dict__)


@iot_bp.route("/ota/report", methods=["POST"])
@limiter.limit("60 per minute")
@device_auth_required
def ota_report():
    """Cihaz OTA sonucunu bildirir (basari/basarisizlik)."""
    data = request.get_json(silent=True) or {}
    device_id = data.get("device_id")
    version = data.get("firmware_version")
    if not device_id or not version:
        return (
            jsonify(
                ApiResponse(
                    success=False, error="device_id ve firmware_version gerekli"
                ).__dict__
            ),
            400,
        )

    success = bool(data.get("success", False))
    result = OTAManager.complete_update(
        device_id, version, success, data.get("error", "")
    )
    return jsonify(ApiResponse(success=True, data=result).__dict__)


@iot_bp.route("/firmware/<firmware_id>/download", methods=["GET"])
@limiter.limit("10 per minute")
@device_auth_required
def firmware_download(firmware_id):
    """Firmware binary indirme (ESP32 bootloader, token zorunlu)."""
    info = OTAManager.get_firmware_binary(firmware_id)
    if not info:
        return (
            jsonify(ApiResponse(success=False, error="Firmware bulunamadi").__dict__),
            404,
        )

    binary_path = info["path"]
    if not os.path.isfile(binary_path):
        logger.error("Firmware dosyasi diskte yok: %s", binary_path)
        return (
            jsonify(
                ApiResponse(
                    success=False, error="Firmware dosyasi mevcut degil"
                ).__dict__
            ),
            404,
        )

    # Bütünlük kontrolü (9.46): dosya diskte var ama içeriği kayıtlı SHA256 ile
    # eşleşmiyorsa (değiştirilmiş/karışmış dosya) dağıtım yapılmamalı.
    # `get_firmware_binary` doğrulamayı yapıp `checksum_matches` döndürür.
    if not info.get("checksum_matches", False):
        logger.error(
            "Firmware butunluk dogrulamasi basarisiz: %s (beklenen=%s, hesaplanan=%s)",
            binary_path,
            info.get("checksum"),
            info.get("checksum_error", "eslesmedi"),
        )
        return (
            jsonify(
                ApiResponse(
                    success=False,
                    error="Firmware butunluk dogrulamasi basarisiz",
                ).__dict__
            ),
            409,
        )

    return send_file(
        binary_path,
        mimetype="application/octet-stream",
        as_attachment=False,
        download_name=f"toprak-firmware-{info['version']}.bin",
    )
