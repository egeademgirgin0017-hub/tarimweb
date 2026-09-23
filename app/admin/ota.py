"""Admin: OTA (Over-The-Air) firmware yonetimi."""

import os
from datetime import datetime

from flask import jsonify
from flask import request
from werkzeug.utils import secure_filename

from app.admin import admin_bp
from app.admin.helpers import _require_admin
from app.core.security import user_auth_required
from app.database import db
from app.iot.ota import OTAManager

# Firmware binary'lerin kaydedilecegi klasor (proje kokune gore goreceli).
FIRMWARE_UPLOAD_DIR = os.path.join("data", "firmware")


@admin_bp.route("/ota/firmware", methods=["POST"])
@user_auth_required
def upload_firmware():
    """Firmware binary yukle (multipart: file, version, changelog)."""
    if not _require_admin(request.user_id):
        return jsonify({"error": "Yetkisiz erişim"}), 403

    file = request.files.get("file")
    version = (request.form.get("version") or "").strip()
    if not file or not version:
        return jsonify({"error": "file ve version zorunlu"}), 400

    os.makedirs(FIRMWARE_UPLOAD_DIR, exist_ok=True)
    safe_name = secure_filename(file.filename or "firmware.bin")
    dest = os.path.join(FIRMWARE_UPLOAD_DIR, f"v{version}-{safe_name}")
    file.save(dest)

    firmware = OTAManager.upload_firmware(
        version=version,
        binary_path=dest,
        changelog=request.form.get("changelog", ""),
        device_types=request.form.get("device_types", "esp32-s3").split(","),
    )
    firmware.pop("_id", None)
    firmware["created_at"] = firmware["created_at"].isoformat() + "Z"
    return jsonify({"message": "Firmware yuklendi", "firmware": firmware}), 201


@admin_bp.route("/ota/firmware", methods=["GET"])
@user_auth_required
def list_firmware():
    """Yuklenmis firmware surumlerini listele."""
    if not _require_admin(request.user_id):
        return jsonify({"error": "Yetkisiz erişim"}), 403

    items = []
    for fw in db.firmware.find({}).sort("created_at", -1):
        fw["_id"] = str(fw["_id"])
        if isinstance(fw.get("created_at"), datetime):
            fw["created_at"] = fw["created_at"].isoformat() + "Z"
        items.append(fw)
    return jsonify({"firmware": items}), 200


@admin_bp.route("/ota/devices/<device_id>/start", methods=["POST"])
@user_auth_required
def start_ota_update(device_id):
    """Cihaz icin OTA guncellemesini baslat."""
    if not _require_admin(request.user_id):
        return jsonify({"error": "Yetkisiz erişim"}), 403

    device = db.devices.find_one({"device_id": device_id})
    if not device:
        return jsonify({"error": "Cihaz bulunamadi"}), 404

    data = request.get_json(silent=True) or {}
    version = data.get("version") or (OTAManager.check_update(device_id) or {}).get(
        "version"
    )
    if not version:
        return (
            jsonify({"error": "Guncelleme bulunamadi veya version belirtilmedi"}),
            400,
        )

    result = OTAManager.start_update(device_id, version)
    return (
        jsonify({"message": f"OTA guncellemesi baslatildi (v{version})", **result}),
        202,
    )


@admin_bp.route("/ota/devices/<device_id>/history", methods=["GET"])
@user_auth_required
def ota_history(device_id):
    """Cihazin OTA guncelleme gecmisi."""
    if not _require_admin(request.user_id):
        return jsonify({"error": "Yetkisiz erişim"}), 403

    history = []
    for upd in OTAManager.get_update_history(device_id):
        upd["_id"] = str(upd["_id"])
        for key in ("started_at", "completed_at"):
            if isinstance(upd.get(key), datetime):
                upd[key] = upd[key].isoformat() + "Z"
        history.append(upd)
    return jsonify({"device_id": device_id, "history": history}), 200
