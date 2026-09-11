"""
Raporlama Servisi
=================
PDF ve Excel rapor oluşturma.
"""

from datetime import datetime, timedelta
import json

from bson import ObjectId
from flask import Blueprint, jsonify, make_response, request

from app.core.security import user_auth_required
from app.database import db

reports_service_bp = Blueprint("reports_service", __name__, url_prefix="/api/reports")


@reports_service_bp.route("/farm/<farm_id>", methods=["GET"])
@user_auth_required
def generate_farm_report(farm_id):
    """Çiftlik raporu oluştur."""
    try:
        farm = db.farms.find_one({"_id": ObjectId(farm_id)})
        if not farm:
            return jsonify({"error": "Çiftlik bulunamadı"}), 404

        # Çiftlik istatistikleri
        fields_count = db.fields.count_documents({"farm_id": farm_id})
        devices_count = db.devices.count_documents({"farm_id": farm_id})
        crops_count = db.crops.count_documents({"farm_id": farm_id})

        # Son 30 günlük sensör verileri
        since = datetime.utcnow() - timedelta(days=30)
        sensor_data = list(
            db.sensor_readings.find(
                {
                    "device_id": {"$in": [d["device_id"] for d in db.devices.find({"farm_id": farm_id})]},
                    "timestamp": {"$gte": since},
                }
            )
            .sort("timestamp", -1)
            .limit(100)
        )

        report = {
            "farm_name": farm.get("name", "Bilinmeyen"),
            "generated_at": datetime.utcnow().isoformat(),
            "statistics": {
                "fields_count": fields_count,
                "devices_count": devices_count,
                "crops_count": crops_count,
                "sensor_readings": len(sensor_data),
            },
            "sensor_summary": {
                "avg_temperature": sum(d.get("temperature", 0) for d in sensor_data) / max(len(sensor_data), 1),
                "avg_humidity": sum(d.get("humidity", 0) for d in sensor_data) / max(len(sensor_data), 1),
                "avg_soil_moisture": sum(d.get("soil_moisture", 0) for d in sensor_data) / max(len(sensor_data), 1),
            },
        }

        return jsonify(report), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@reports_service_bp.route("/device/<device_id>/export", methods=["GET"])
@user_auth_required
def export_device_data(device_id):
    """Cihaz verilerini CSV olarak dışa aktar."""
    try:
        days = min(int(request.args.get("days", 30)), 365)
        since = datetime.utcnow() - timedelta(days=days)

        readings = list(
            db.sensor_readings.find({"device_id": device_id, "timestamp": {"$gte": since}}).sort("timestamp", -1)
        )

        # CSV oluştur
        csv_lines = ["timestamp,soil_moisture,temperature,humidity,light,battery"]
        for r in readings:
            ts = r.get("timestamp", "")
            if isinstance(ts, datetime):
                ts = ts.isoformat()
            csv_lines.append(
                f"{ts},{r.get('soil_moisture','')},{r.get('temperature','')},{r.get('humidity','')},{r.get('light','')},{r.get('battery','')}"
            )

        csv_content = "\n".join(csv_lines)

        response = make_response(csv_content)
        response.headers["Content-Type"] = "text/csv"
        response.headers["Content-Disposition"] = f"attachment; filename=device_{device_id}_export.csv"

        return response
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@reports_service_bp.route("/summary", methods=["GET"])
@user_auth_required
def get_user_summary():
    """Kullanıcı özet raporu."""
    user_id = request.user_id

    farms_count = db.farms.count_documents({"user_id": user_id})
    fields_count = db.fields.count_documents({"user_id": user_id})
    devices_count = db.devices.count_documents({"user_id": user_id})
    crops_count = db.crops.count_documents({"user_id": user_id})

    # Son 7 günlük aktivite
    since = datetime.utcnow() - timedelta(days=7)
    recent_readings = db.sensor_readings.count_documents(
        {
            "device_id": {"$in": [d["device_id"] for d in db.devices.find({"user_id": user_id})]},
            "timestamp": {"$gte": since},
        }
    )

    summary = {
        "user_id": user_id,
        "generated_at": datetime.utcnow().isoformat(),
        "totals": {
            "farms": farms_count,
            "fields": fields_count,
            "devices": devices_count,
            "crops": crops_count,
        },
        "recent_activity": {
            "sensor_readings_7d": recent_readings,
        },
    }

    return jsonify(summary), 200
