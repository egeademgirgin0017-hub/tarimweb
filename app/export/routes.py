"""
TOPRAK - Export Routes (Optimized)
Veri dışa aktarma endpoint'leri (CSV/JSON).
"""

import csv
import io
from flask import Blueprint, request, jsonify, g, Response
from bson import ObjectId
from datetime import datetime, UTC
from app.database import db
from app.core.auth import token_required
from app import limiter

export_bp = Blueprint("export", __name__, url_prefix="/api/export")


@export_bp.route("/sensor-data/csv", methods=["GET"])
@token_required
@limiter.limit("10 per minute")
def export_sensor_data_csv():
    """Sensör verilerini CSV olarak dışa aktar."""
    user = g.current_user

    field_id = request.args.get("field_id")
    start_date = request.args.get("start_date")
    end_date = request.args.get("end_date")

    query = {"owner_id": ObjectId(user["_id"])}
    if field_id:
        query["field_id"] = ObjectId(field_id)
    if start_date or end_date:
        query["timestamp"] = {}
        if start_date:
            query["timestamp"]["$gte"] = datetime.fromisoformat(start_date)
        if end_date:
            query["timestamp"]["$lte"] = datetime.fromisoformat(end_date)

    data = list(db.sensor_data.find(query).sort("timestamp", -1).limit(10000))

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["timestamp", "device_id", "sensor_type", "value", "unit"])

    for d in data:
        writer.writerow(
            [
                d.get("timestamp", ""),
                str(d.get("device_id", "")),
                d.get("sensor_type", ""),
                d.get("value", ""),
                d.get("unit", ""),
            ]
        )

    output.seek(0)

    return Response(
        output.getvalue(),
        mimetype="text/csv",
        headers={
            "Content-Disposition": f"attachment; filename=sensor_data_{datetime.now(UTC).strftime('%Y%m%d_%H%M%S')}.csv"
        },
    )


@export_bp.route("/sensor-data/json", methods=["GET"])
@token_required
@limiter.limit("10 per minute")
def export_sensor_data_json():
    """Sensör verilerini JSON olarak dışa aktar."""
    user = g.current_user

    field_id = request.args.get("field_id")
    limit = min(request.args.get("limit", 1000, type=int), 10000)

    query = {"owner_id": ObjectId(user["_id"])}
    if field_id:
        query["field_id"] = ObjectId(field_id)

    data = list(db.sensor_data.find(query).sort("timestamp", -1).limit(limit))

    for d in data:
        d["_id"] = str(d["_id"])

    return jsonify(
        {
            "data": data,
            "count": len(data),
            "exported_at": datetime.now(UTC).replace(tzinfo=None).isoformat(),
        }
    )


@export_bp.route("/irrigation/csv", methods=["GET"])
@token_required
@limiter.limit("10 per minute")
def export_irrigation_csv():
    """Sulama kayıtlarını CSV olarak dışa aktar."""
    user = g.current_user

    data = list(
        db.irrigation_records.find({"owner_id": ObjectId(user["_id"])}).sort(
            "start_time", -1
        )
    )

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(
        [
            "start_time",
            "end_time",
            "duration_minutes",
            "water_volume_liters",
            "method",
            "status",
        ]
    )

    for d in data:
        writer.writerow(
            [
                d.get("start_time", ""),
                d.get("end_time", ""),
                d.get("duration_minutes", ""),
                d.get("water_volume_liters", ""),
                d.get("method", ""),
                d.get("status", ""),
            ]
        )

    output.seek(0)

    return Response(
        output.getvalue(),
        mimetype="text/csv",
        headers={
            "Content-Disposition": f"attachment; filename=irrigation_{datetime.now(UTC).strftime('%Y%m%d_%H%M%S')}.csv"
        },
    )


@export_bp.route("/data", methods=["GET"])
@token_required
@limiter.limit("10 per minute")
def export_data():
    """Genel veri disa aktarma (format=json|csv, type=sensor|irrigation)."""
    fmt = request.args.get("format", "json").lower()
    data_type = request.args.get("type", "sensor").lower()
    limit = min(request.args.get("limit", 1000, type=int), 10000)

    user = g.current_user

    # Tanimli veri tipleri ve sorgu stratejileri
    if data_type == "irrigation":
        query = {"owner_id": ObjectId(user["_id"])}
        rows = list(
            db.irrigation_records.find(query).sort("start_time", -1).limit(limit)
        )
    elif data_type == "farms":
        query = {"owner_id": ObjectId(user["_id"])}
        rows = list(db.farms.find(query).sort("created_at", -1).limit(limit))
    elif data_type in ("sensors", "sensor"):
        # sensor_readings dokumanlari metadata.user_id ile etiketlenir
        query = {"metadata.user_id": str(user["_id"])}
        rows = list(db.sensor_readings.find(query).sort("timestamp", -1).limit(limit))
    else:
        return (
            jsonify(
                {
                    "error": f"Geçersiz type: {data_type}. Kullanılabilir: sensors, farms, irrigation"
                }
            ),
            400,
        )

    for r in rows:
        r["_id"] = str(r["_id"])
        # metadata icindeki ObjectId/datetime alanlari serilestirilebilir yap
        meta = r.get("metadata")
        if isinstance(meta, dict):
            for k, v in meta.items():
                if not isinstance(v, (str, int, float, bool, list, dict, type(None))):
                    meta[k] = str(v)

    if fmt == "csv":
        output = io.StringIO()
        writer = csv.writer(output)
        if rows:
            keys = [k for k in rows[0].keys() if k != "_id"]
            writer.writerow(keys)
            for r in rows:
                writer.writerow([str(r.get(k, "")) for k in keys])
        else:
            writer.writerow(["info"])
            writer.writerow(["no data"])
        output.seek(0)
        return Response(
            output.getvalue(),
            mimetype="text/csv",
            headers={
                "Content-Disposition": f"attachment; filename=export_{data_type}_{datetime.now(UTC).strftime('%Y%m%d_%H%M%S')}.csv"
            },
        )

    if fmt == "json":
        # JSON export duz liste dondurur
        return jsonify(rows)

    return jsonify({"error": f"Geçersiz format: {fmt}. Kullanılabilir: json, csv"}), 400
