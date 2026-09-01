"""Excel Export endpoint'leri."""
from flask import Blueprint, send_file, request
from app.core.security import user_auth_required
from app.excel_export import (
    export_sensors_to_excel,
    export_farms_to_excel,
    export_devices_to_excel,
    export_crops_to_excel,
    export_irrigation_to_excel,
    export_all_to_excel,
)

excel_bp = Blueprint("excel", __name__, url_prefix="/api/excel")


@excel_bp.route("/sensors", methods=["GET"])
@user_auth_required
def sensors_excel():
    """Sensor verilerini Excel'e aktar."""
    days = request.args.get("days", 30, type=int)
    buffer = export_sensors_to_excel(request.user_id, days)
    return send_file(
        buffer,
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        as_attachment=True,
        download_name="toprak_sensor_verileri.xlsx",
    )


@excel_bp.route("/farms", methods=["GET"])
@user_auth_required
def farms_excel():
    """Ciftlik verilerini Excel'e aktar."""
    buffer = export_farms_to_excel(request.user_id)
    return send_file(
        buffer,
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        as_attachment=True,
        download_name="toprak_ciftlikler.xlsx",
    )


@excel_bp.route("/devices", methods=["GET"])
@user_auth_required
def devices_excel():
    """Cihaz verilerini Excel'e aktar."""
    buffer = export_devices_to_excel(request.user_id)
    return send_file(
        buffer,
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        as_attachment=True,
        download_name="toprak_cihazlar.xlsx",
    )


@excel_bp.route("/crops", methods=["GET"])
@user_auth_required
def crops_excel():
    """Ekim planlarini Excel'e aktar."""
    buffer = export_crops_to_excel(request.user_id)
    return send_file(
        buffer,
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        as_attachment=True,
        download_name="toprak_ekim_planlari.xlsx",
    )


@excel_bp.route("/irrigation", methods=["GET"])
@user_auth_required
def irrigation_excel():
    """Sulama vanalarini Excel'e aktar."""
    buffer = export_irrigation_to_excel(request.user_id)
    return send_file(
        buffer,
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        as_attachment=True,
        download_name="toprak_sulama_vanalari.xlsx",
    )


@excel_bp.route("/all", methods=["GET"])
@user_auth_required
def all_excel():
    """Tum verileri tek Excel dosyasina aktar."""
    days = request.args.get("days", 30, type=int)
    buffer = export_all_to_excel(request.user_id, days)
    return send_file(
        buffer,
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        as_attachment=True,
        download_name="toprak_tum_veriler.xlsx",
    )
