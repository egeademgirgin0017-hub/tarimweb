"""
TOPRAK - Excel Export Routes
Excel formatinda veri disa aktarma.

Endpoint'ler:
  GET /api/excel/sensors?days=7    - Sensör verileri
  GET /api/excel/farms             - Çiftlikler
  GET /api/excel/devices           - Cihazlar
  GET /api/excel/irrigation        - Sulama kayitlari
  GET /api/excel/all?days=7        - Tum veriler (cok sayfali)
  GET /api/excel/sensor-data       - (geriye donuk uyumluluk)
"""

import io
from datetime import UTC
from datetime import datetime
from datetime import timedelta

from flask import Blueprint
from flask import g
from flask import jsonify
from flask import request
from flask import send_file

from app import limiter
from app.core.auth import token_required
from app.database import db

excel_export_bp = Blueprint("excel_export", __name__, url_prefix="/api/excel")

XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _user_query(user):
    """Sahiplik filtresi — TEK ŞEMA.

    Üretim yazıcıları `user_id` (str) alanını kullanıyor:
      farms/routes.py:57, devices/service.py:50, crops/routes.py:55,
      irrigation/service.py:161, fields/__init__.py:59
    Bu modül eskiden `owner_id` arıyordu; hiçbir kayıt o alanı taşımadığı
    için tüm sayfalar yalnızca başlık satırı dönüyordu (9.20/P0-8).
    """
    return {"user_id": str(user["_id"])}


def _workbook_response(wb, filename, data_rows):
    output = io.BytesIO()
    wb.save(output)
    output.seek(0)
    response = send_file(
        output,
        mimetype=XLSX_MIME,
        as_attachment=True,
        download_name=filename,
    )
    # Boş gövde "başarı" gibi görünüyordu: 5 sayfalık dosya başarıyla
    # inmeden çiftçi dosyayı açıp boş olduğunu görüyordu (9.23 / P0-11).
    # Arayüz bu header'ı kullanıcıya "bu aralıkta kayıt yok" der.
    response.headers["X-Data-Rows"] = str(data_rows)
    return response


def _add_sheet(wb, title, headers, rows):
    ws = wb.create_sheet(title=title)
    ws.append(headers)
    for row in rows:
        ws.append(row)
    return ws


def _sensor_rows(user, days):
    """sensor_readings — TEK ŞEMA (iot/routes.py:212, export/__init__.py:37).

    Eski hali `db.sensor_data` + `sensor_type`/`value` arıyordu; o koleksiyon
    ve o alanlar yok. Gerçek kayıtlar geniş (wide) satırlar:
    {timestamp, metadata:{device_id,user_id}, temperature, humidity,
     soil_moisture, light}
    """
    query = {"metadata.user_id": str(user["_id"])}
    if days:
        query["timestamp"] = {
            "$gte": datetime.now(UTC).replace(tzinfo=None) - timedelta(days=int(days))
        }
    rows = db.sensor_readings.find(query).sort("timestamp", -1).limit(10000)
    return [
        [
            str(r.get("timestamp", "")),
            str((r.get("metadata") or {}).get("device_id", "")),
            r.get("temperature", ""),
            r.get("humidity", ""),
            r.get("soil_moisture", ""),
            r.get("light", ""),
        ]
        for r in rows
    ]


def _farm_rows(user):
    """farms — gerçek alanlar: name, city, district, latitude, longitude."""
    rows = db.farms.find(_user_query(user)).sort("created_at", -1)
    return [
        [
            str(r.get("name", "")),
            str(r.get("city") or ""),
            str(r.get("district") or ""),
            r.get("latitude", ""),
            r.get("longitude", ""),
            str(r.get("created_at", "")),
        ]
        for r in rows
    ]


def _device_rows(user):
    """devices — gerçek alanlar: device_id, device_name, location, status.

    `name`/`battery_level`/`firmware_version` alanları üretimde yok
    (devices/service.py:48-58); var olan `device_name` idi.
    """
    rows = db.devices.find(_user_query(user)).sort("created_at", -1)
    return [
        [
            str(r.get("device_id", r.get("_id", ""))),
            str(r.get("device_name", "")),
            str(r.get("location") or ""),
            r.get("status", ""),
            str(r.get("last_seen") or ""),
            str(r.get("farm_id") or ""),
        ]
        for r in rows
    ]


def _irrigation_rows(user):
    """irrigation (vana kayıtları) — gerçek alanlar: name, farm_name,
    schedule, status, last_run.

    Eski hali `irrigation_records` koleksiyonunu ve `start_time`/
    `duration_minutes`/`water_volume_liters` alanlarını arıyordu; üretim
    `irrigation` koleksiyonuna vana yazıyor (irrigation/service.py:161-172)
    ve bu alanlardan hiçbiri kayıtta yok.
    """
    rows = db.irrigation.find(_user_query(user)).sort("created_at", -1)
    return [
        [
            str(r.get("name", "")),
            str(r.get("farm_name") or ""),
            str(r.get("schedule") or ""),
            r.get("status", ""),
            str(r.get("last_run") or ""),
            str(r.get("created_at", "")),
        ]
        for r in rows
    ]


def _crop_rows(user):
    """crops — gerçek alanlar: crop_name, farm_id, plant_date, harvest_date.

    Eski hali `name`/`field_id`/`planting_date` arıyordu; crops/routes.py:55
    `crop_name`/`farm_id`, satır 39 `plant_date` yazıyor.
    """
    rows = db.crops.find(_user_query(user)).sort("created_at", -1)
    return [
        [
            str(r.get("crop_name", "")),
            str(r.get("farm_id") or ""),
            str(r.get("plant_date") or ""),
            str(r.get("harvest_date") or ""),
            r.get("status", ""),
        ]
        for r in rows
    ]


SHEETS = {
    "sensors": (
        "Sensor",
        [
            "Timestamp",
            "Device ID",
            "Temperature",
            "Humidity",
            "Soil Moisture",
            "Light",
        ],
    ),
    "farms": (
        "Farms",
        ["Name", "City", "District", "Latitude", "Longitude", "Created At"],
    ),
    "devices": (
        "Devices",
        ["Device ID", "Name", "Location", "Status", "Last Seen", "Farm ID"],
    ),
    "crops": (
        "Crops",
        ["Crop Name", "Farm ID", "Plant Date", "Harvest Date", "Status"],
    ),
    "irrigation": (
        "Irrigation",
        ["Name", "Farm", "Schedule", "Status", "Last Run", "Created At"],
    ),
}


def _add_named_sheet(wb, kind, rows):
    """Sayfayı `SHEETS` tanımıyla kur — tek uç, tek şema.

    6 Excel ucu (5 tekil + /all) aynı veriyi döküyordu; başlıklar 6 yerde
    ayrı ayrı yazılıydı ve alan adları `owner_id`/`sensor_data` çağından
    gelen ölü şemayla uyumsuzdu (9.20/P0-8).
    """
    title, headers = SHEETS[kind]
    return _add_sheet(wb, title, headers, rows)


@excel_export_bp.route("/sensors", methods=["GET"])
@token_required
@limiter.limit("5 per minute")
def export_sensors_excel():
    """Sensör verilerini Excel olarak dışa aktar."""
    user = g.current_user
    days = request.args.get("days")

    try:
        from openpyxl import Workbook

        wb = Workbook()
        wb.remove(wb.active)
        rows = _sensor_rows(user, days)
        _add_named_sheet(wb, "sensors", rows)
        return _workbook_response(
            wb,
            f"sensor_data_{datetime.now(UTC).strftime('%Y%m%d_%H%M%S')}.xlsx",
            len(rows),
        )
    except ImportError:
        return jsonify({"error": "openpyxl yüklü değil"}), 500


@excel_export_bp.route("/farms", methods=["GET"])
@token_required
@limiter.limit("5 per minute")
def export_farms_excel():
    """Çiftlikleri Excel olarak dışa aktar."""
    user = g.current_user

    try:
        from openpyxl import Workbook

        wb = Workbook()
        wb.remove(wb.active)
        rows = _farm_rows(user)
        _add_named_sheet(wb, "farms", rows)
        return _workbook_response(
            wb,
            f"farms_{datetime.now(UTC).strftime('%Y%m%d_%H%M%S')}.xlsx",
            len(rows),
        )
    except ImportError:
        return jsonify({"error": "openpyxl yüklü değil"}), 500


@excel_export_bp.route("/devices", methods=["GET"])
@token_required
@limiter.limit("5 per minute")
def export_devices_excel():
    """Cihazları Excel olarak dışa aktar."""
    user = g.current_user

    try:
        from openpyxl import Workbook

        wb = Workbook()
        wb.remove(wb.active)
        rows = _device_rows(user)
        _add_named_sheet(wb, "devices", rows)
        return _workbook_response(
            wb,
            f"devices_{datetime.now(UTC).strftime('%Y%m%d_%H%M%S')}.xlsx",
            len(rows),
        )
    except ImportError:
        return jsonify({"error": "openpyxl yüklü değil"}), 500


@excel_export_bp.route("/irrigation", methods=["GET"])
@token_required
@limiter.limit("5 per minute")
def export_irrigation_excel():
    """Sulama vanalarını Excel olarak dışa aktar."""
    user = g.current_user

    try:
        from openpyxl import Workbook

        wb = Workbook()
        wb.remove(wb.active)
        rows = _irrigation_rows(user)
        _add_named_sheet(wb, "irrigation", rows)
        return _workbook_response(
            wb,
            f"irrigation_{datetime.now(UTC).strftime('%Y%m%d_%H%M%S')}.xlsx",
            len(rows),
        )
    except ImportError:
        return jsonify({"error": "openpyxl yüklü değil"}), 500


@excel_export_bp.route("/all", methods=["GET"])
@token_required
@limiter.limit("5 per minute")
def export_all_excel():
    """Tüm verileri cok sayfali Excel olarak dışa aktar."""
    user = g.current_user
    days = request.args.get("days")

    try:
        from openpyxl import Workbook

        wb = Workbook()
        wb.remove(wb.active)
        total = 0
        for kind, rows in (
            ("sensors", _sensor_rows(user, days)),
            ("farms", _farm_rows(user)),
            ("devices", _device_rows(user)),
            ("crops", _crop_rows(user)),
            ("irrigation", _irrigation_rows(user)),
        ):
            _add_named_sheet(wb, kind, rows)
            total += len(rows)
        return _workbook_response(
            wb,
            f"toprak_all_{datetime.now(UTC).strftime('%Y%m%d_%H%M%S')}.xlsx",
            total,
        )
    except ImportError:
        return jsonify({"error": "openpyxl yüklü değil"}), 500
