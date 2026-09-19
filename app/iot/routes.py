"""
IoT API Endpoint'leri

ESP32-S3 cihazları için:
- Heartbeat (otomatik kayıt + yetkilendirme kontrolü)
- Sensör verisi gönderme (yetkili cihazlar)
- Komut alma
- Durum sorgulama
"""

from datetime import UTC, datetime
import logging
import os

from flask import Blueprint, jsonify, request, send_file

from app import limiter
from app.core.security import device_auth_required, role_required, user_auth_required
from app.database import db
from app.iot.manager import iot_manager
from app.iot.ota import OTAManager
from app.schemas import ApiResponse

logger = logging.getLogger(__name__)

iot_bp = Blueprint("iot", __name__, url_prefix="/api/iot")


def _ensure_device_registered(device_id, device_type="esp32", **extra):
    """ESP32 cihazı db.devices koleksiyonunda yoksa otomatik kaydet (pending).

    Döner: (device_doc, was_new_registration)
    """
    device = db.devices.find_one({"device_id": device_id})
    if device:
        return device, False

    # Otomatik kayıt — admin onayına kadar yetkisiz (authorized=False)
    now = datetime.now(UTC).replace(tzinfo=None)
    doc = {
        "device_id": device_id,
        "device_name": f"ESP32-{device_id[:8]}",
        "device_token_hash": None,  # nosec B105 - token henuz atanmadi (admin atar)
        "user_id": None,  # admin atayana kadar boş
        "farm_id": None,
        "location": extra.get("location"),
        "status": "online",
        "authorized": False,  # admin onayı bekliyor
        "registered_by": None,
        "authorized_at": None,
        "last_seen": now,
        "last_ip": extra.get("ip_address"),
        "firmware_version": extra.get("firmware_version"),
        "created_at": now,
    }
    result = db.devices.insert_one(doc)
    doc["_id"] = result.inserted_id
    logger.info("ESP32 otomatik kaydoldu (yetkisiz): %s", device_id)
    return doc, True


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

    # 1) Cihazı db.devices'da bul veya otomatik kaydet
    device, was_new = _ensure_device_registered(
        device_id,
        device_type=data.get("device_type", "esp32"),
        firmware_version=data.get("firmware_version"),
        ip_address=request.remote_addr,
        location=data.get("location"),
    )

    # 2) Yetki kontrolü — admin onayı gelene kadar veri kabul etme
    if not device.get("authorized", False):
        if was_new:
            return (
                jsonify(
                    ApiResponse(
                        success=False,
                        error="Cihaz kaydoldu ancak admin onayı gerekiyor. " "Lütfen admin panelinden yetkilendirin.",
                        data={"device_id": device_id, "authorized": False},
                    ).__dict__
                ),
                403,
            )
        else:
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
            jsonify(ApiResponse(success=False, error="device_id ve readings gerekli").__dict__),
            400,
        )

    # Token sahipliği + yetki kontrolü: device-token başka bir cihazın
    # adına veri gönderemez (token'sız auto-register yolu burada kapalı).
    device = request.device
    if device.get("device_id") != device_id:
        return (
            jsonify(ApiResponse(success=False, error="device_id, token sahibiyle eşleşmiyor").__dict__),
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

    # Verileri kaydet
    saved = []
    from datetime import datetime as _dt

    for reading in readings:
        record = {
            "device_id": device_id,
            "sensor_type": reading.get("type"),
            "value": reading.get("value"),
            "unit": reading.get("unit", ""),
            "timestamp": reading.get("timestamp", _dt.utcnow()),
            "raw": reading,
        }
        result = db.sensor_data.insert_one(record)
        saved.append(str(result.inserted_id))

    return jsonify(ApiResponse(success=True, data={"saved_count": len(saved), "ids": saved}).__dict__)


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

    return jsonify(ApiResponse(success=True, message=f"Komut kuyruğa eklendi: {command}").__dict__)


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
        return (jsonify(ApiResponse(success=False, error="device_id gerekli").__dict__), 400)

    update = OTAManager.check_update(device_id)
    if update is None:
        return (jsonify(ApiResponse(success=False, error="Cihaz bulunamadi").__dict__), 404)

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
            jsonify(ApiResponse(success=False, error="device_id ve firmware_version gerekli").__dict__),
            400,
        )

    success = bool(data.get("success", False))
    result = OTAManager.complete_update(device_id, version, success, data.get("error", ""))
    return jsonify(ApiResponse(success=True, data=result).__dict__)


@iot_bp.route("/firmware/<firmware_id>/download", methods=["GET"])
@limiter.limit("10 per minute")
@device_auth_required
def firmware_download(firmware_id):
    """Firmware binary indirme (ESP32 bootloader, token zorunlu)."""
    info = OTAManager.get_firmware_binary(firmware_id)
    if not info:
        return (jsonify(ApiResponse(success=False, error="Firmware bulunamadi").__dict__), 404)

    binary_path = info["path"]
    if not os.path.isfile(binary_path):
        logger.error("Firmware dosyasi diskte yok: %s", binary_path)
        return (jsonify(ApiResponse(success=False, error="Firmware dosyasi mevcut degil").__dict__), 404)

    return send_file(
        binary_path,
        mimetype="application/octet-stream",
        as_attachment=False,
        download_name=f"toprak-firmware-{info['version']}.bin",
    )
