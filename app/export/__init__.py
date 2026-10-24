"""Veri dışa aktarma modülü."""

import csv
import io
import json
from datetime import UTC
from datetime import datetime

from bson import ObjectId
from bson.errors import InvalidId
from flask import Blueprint
from flask import Response
from flask import jsonify
from flask import request

from app.core.security import user_auth_required
from app.database import db

export_bp = Blueprint("export", __name__, url_prefix="/api/export")


@export_bp.route("/data", methods=["GET"])
@user_auth_required
def export_data():
    """Veriyi CSV veya JSON formatında dışa aktar."""
    fmt = request.args.get("format", "json").lower()
    data_type = request.args.get("type", "sensors").lower()

    if fmt not in ("csv", "json"):
        return jsonify({"error": "Gecersiz format. csv veya json kullanin"}), 400

    user_id = request.user_id
    output = io.StringIO()

    if data_type == "sensors":
        readings = list(
            db.sensor_readings.find({"metadata.user_id": user_id}).sort("timestamp", -1)
        )
        if fmt == "csv":
            writer = csv.writer(output)
            writer.writerow(
                [
                    "timestamp",
                    "device_id",
                    "soil_moisture",
                    "temperature",
                    "humidity",
                    "light",
                ]
            )
            for r in readings:
                md = r.get("metadata", {})
                writer.writerow(
                    [
                        (
                            r.get("timestamp", "").isoformat()
                            if isinstance(r.get("timestamp"), datetime)
                            else ""
                        ),
                        md.get("device_id", ""),
                        r.get("soil_moisture", ""),
                        r.get("temperature", ""),
                        r.get("humidity", ""),
                        r.get("light", ""),
                    ]
                )
        else:
            for r in readings:
                r["_id"] = str(r["_id"])
                if isinstance(r.get("timestamp"), datetime):
                    r["timestamp"] = r["timestamp"].isoformat() + "Z"
            output.write(json.dumps(readings, ensure_ascii=False, default=str))

    elif data_type == "farms":
        farms = list(db.farms.find({"user_id": user_id}))
        for f in farms:
            f["_id"] = str(f["_id"])
            if isinstance(f.get("created_at"), datetime):
                f["created_at"] = f["created_at"].isoformat() + "Z"
        if fmt == "csv":
            writer = csv.writer(output)
            writer.writerow(["id", "name", "city", "district", "created_at"])
            for f in farms:
                writer.writerow(
                    [
                        f["_id"],
                        f.get("name", ""),
                        f.get("city", ""),
                        f.get("district", ""),
                        f.get("created_at", ""),
                    ]
                )
        else:
            output.write(json.dumps(farms, ensure_ascii=False, default=str))

    elif data_type == "crops":
        crops = list(db.crops.find({"user_id": user_id}))
        for c in crops:
            c["_id"] = str(c["_id"])
            # Yazıcı alan adı `plant_date` (crops/routes.py:39); CSV başlığı
            # `planting_date` idi ve sütun sessizce boş geliyordu (9.20/P0-8).
            for key in ("plant_date", "harvest_date", "created_at"):
                if isinstance(c.get(key), datetime):
                    c[key] = c[key].isoformat() + "Z"
            c["planting_date"] = c.get("plant_date")
            c["harvest_date"] = c.get("harvest_date")
        if fmt == "csv":
            writer = csv.writer(output)
            writer.writerow(
                [
                    "id",
                    "crop_name",
                    "farm_id",
                    "status",
                    "planting_date",
                    "harvest_date",
                ]
            )
            for c in crops:
                writer.writerow(
                    [
                        c["_id"],
                        c.get("crop_name", ""),
                        c.get("farm_id", ""),
                        c.get("status", ""),
                        c.get("planting_date", ""),
                        c.get("harvest_date", ""),
                    ]
                )
        else:
            output.write(json.dumps(crops, ensure_ascii=False, default=str))

    elif data_type == "irrigation":
        valves = list(db.irrigation.find({"user_id": user_id}))
        for v in valves:
            v["_id"] = str(v["_id"])
            for key in ("last_run", "created_at"):
                if isinstance(v.get(key), datetime):
                    v[key] = v[key].isoformat() + "Z"
        if fmt == "csv":
            writer = csv.writer(output)
            writer.writerow(["id", "name", "farm_id", "status", "schedule", "last_run"])
            for v in valves:
                writer.writerow(
                    [
                        v["_id"],
                        v.get("name", ""),
                        v.get("farm_id", ""),
                        v.get("status", ""),
                        v.get("schedule", ""),
                        v.get("last_run", ""),
                    ]
                )
        else:
            output.write(json.dumps(valves, ensure_ascii=False, default=str))

    else:
        return (
            jsonify(
                {
                    "error": "Gecersiz type. sensors, farms, crops veya irrigation kullanin"
                }
            ),
            400,
        )

    # ObjectId gecerlilik kontrolu (ObjectId/InvalidId kullanimi)
    try:
        ObjectId(user_id)
    except InvalidId:
        return jsonify({"error": "Gecersiz kullanici kimligi"}), 400

    output.seek(0)
    timestamp = datetime.now(UTC).strftime("%Y%m%d_%H%M%S")
    filename = f"tarim_platformu_{data_type}_{timestamp}.{fmt}"
    mimetype = "text/csv" if fmt == "csv" else "application/json"

    return Response(
        output.getvalue(),
        mimetype=mimetype,
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )
