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

from bson import ObjectId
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


def _owner_query(user):
    """owner_id sorgusu: eski kayitlar ObjectId, yenileri str olabilir."""
    uid = str(user["_id"])
    return {"$in": [ObjectId(uid), uid]}


def _workbook_response(wb, filename):
    output = io.BytesIO()
    wb.save(output)
    output.seek(0)
    return send_file(
        output,
        mimetype=XLSX_MIME,
        as_attachment=True,
        download_name=filename,
    )


def _add_sheet(wb, title, headers, rows):
    ws = wb.create_sheet(title=title)
    ws.append(headers)
    for row in rows:
        ws.append(row)
    return ws


def _sensor_rows(user, days):
    query = {"owner_id": _owner_query(user)}
    if days:
        query["timestamp"] = {
            "$gte": datetime.now(UTC).replace(tzinfo=None) - timedelta(days=int(days))
        }
    rows = db.sensor_data.find(query).sort("timestamp", -1).limit(10000)
    return [
        [
            str(r.get("timestamp", "")),
            str(r.get("device_id", "")),
            r.get("sensor_type", ""),
            r.get("value", ""),
            r.get("unit", ""),
        ]
        for r in rows
    ]


def _farm_rows(user):
    rows = db.farms.find({"owner_id": _owner_query(user)}).sort("created_at", -1)
    return [
        [
            str(r.get("name", "")),
            str(r.get("location", "")),
            r.get("area_hectare", ""),
            str(r.get("created_at", "")),
        ]
        for r in rows
    ]


def _device_rows(user):
    rows = db.devices.find({"owner_id": _owner_query(user)}).sort("created_at", -1)
    return [
        [
            r.get("device_id", r.get("name", "")),
            r.get("name", ""),
            str(r.get("location", "")),
            r.get("status", ""),
            r.get("battery_level", ""),
            r.get("firmware_version", ""),
        ]
        for r in rows
    ]


def _irrigation_rows(user):
    rows = db.irrigation_records.find({"owner_id": _owner_query(user)}).sort(
        "start_time", -1
    )
    return [
        [
            str(r.get("start_time", "")),
            str(r.get("end_time", "")),
            r.get("duration_minutes", ""),
            r.get("water_volume_liters", ""),
            r.get("method", ""),
            r.get("status", ""),
        ]
        for r in rows
    ]


def _crop_rows(user):
    rows = db.crops.find({"owner_id": _owner_query(user)}).sort("created_at", -1)
    return [
        [
            r.get("name", r.get("crop_type", "")),
            str(r.get("field_id", "")),
            str(r.get("planting_date", "")),
            r.get("status", ""),
        ]
        for r in rows
    ]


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
        _add_sheet(
            wb,
            "Sensor",
            ["Timestamp", "Device ID", "Sensor Type", "Value", "Unit"],
            _sensor_rows(user, days),
        )
        return _workbook_response(
            wb, f"sensor_data_{datetime.now(UTC).strftime('%Y%m%d_%H%M%S')}.xlsx"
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
        _add_sheet(
            wb,
            "Farms",
            ["Name", "Location", "Area (ha)", "Created At"],
            _farm_rows(user),
        )
        return _workbook_response(
            wb, f"farms_{datetime.now(UTC).strftime('%Y%m%d_%H%M%S')}.xlsx"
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
        _add_sheet(
            wb,
            "Devices",
            ["Device ID", "Name", "Location", "Status", "Battery", "Firmware"],
            _device_rows(user),
        )
        return _workbook_response(
            wb, f"devices_{datetime.now(UTC).strftime('%Y%m%d_%H%M%S')}.xlsx"
        )
    except ImportError:
        return jsonify({"error": "openpyxl yüklü değil"}), 500


@excel_export_bp.route("/irrigation", methods=["GET"])
@token_required
@limiter.limit("5 per minute")
def export_irrigation_excel():
    """Sulama kayıtlarını Excel olarak dışa aktar."""
    user = g.current_user

    try:
        from openpyxl import Workbook

        wb = Workbook()
        wb.remove(wb.active)
        _add_sheet(
            wb,
            "Irrigation",
            [
                "Start Time",
                "End Time",
                "Duration (min)",
                "Water (L)",
                "Method",
                "Status",
            ],
            _irrigation_rows(user),
        )
        return _workbook_response(
            wb, f"irrigation_{datetime.now(UTC).strftime('%Y%m%d_%H%M%S')}.xlsx"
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
        _add_sheet(
            wb,
            "Sensor",
            ["Timestamp", "Device ID", "Sensor Type", "Value", "Unit"],
            _sensor_rows(user, days),
        )
        _add_sheet(
            wb,
            "Farms",
            ["Name", "Location", "Area (ha)", "Created At"],
            _farm_rows(user),
        )
        _add_sheet(
            wb,
            "Devices",
            ["Device ID", "Name", "Location", "Status", "Battery", "Firmware"],
            _device_rows(user),
        )
        _add_sheet(
            wb,
            "Crops",
            ["Name", "Field ID", "Planting Date", "Status"],
            _crop_rows(user),
        )
        _add_sheet(
            wb,
            "Irrigation",
            [
                "Start Time",
                "End Time",
                "Duration (min)",
                "Water (L)",
                "Method",
                "Status",
            ],
            _irrigation_rows(user),
        )
        return _workbook_response(
            wb, f"toprak_all_{datetime.now(UTC).strftime('%Y%m%d_%H%M%S')}.xlsx"
        )
    except ImportError:
        return jsonify({"error": "openpyxl yüklü değil"}), 500
