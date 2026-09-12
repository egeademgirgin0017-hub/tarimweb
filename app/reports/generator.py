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


@reports_service_bp.route("/farm/<farm_id>/pdf", methods=["GET"])
@user_auth_required
def generate_farm_pdf(farm_id):
    """Çiftlik raporunu PDF olarak indir (reportlab)."""
    try:
        from io import BytesIO

        from reportlab.lib.pagesizes import A4
        from reportlab.lib.units import cm
        from reportlab.pdfgen import canvas as pdf_canvas

        farm = db.farms.find_one({"_id": ObjectId(farm_id)})
        if not farm:
            return jsonify({"error": "Çiftlik bulunamadı"}), 404

        fields_count = db.fields.count_documents({"farm_id": farm_id})
        devices_count = db.devices.count_documents({"farm_id": farm_id})
        crops_count = db.crops.count_documents({"farm_id": farm_id})

        since = datetime.utcnow() - timedelta(days=30)
        device_ids = [d["device_id"] for d in db.devices.find({"farm_id": farm_id})]
        sensor_data = list(
            db.sensor_readings.find({"device_id": {"$in": device_ids}, "timestamp": {"$gte": since}})
            .sort("timestamp", -1)
            .limit(100)
        )
        n = max(len(sensor_data), 1)
        stats = [
            ("Tarla sayısı", str(fields_count)),
            ("Cihaz sayısı", str(devices_count)),
            ("Mahsul sayısı", str(crops_count)),
            ("30 günlük sensör okuması", str(len(sensor_data))),
            ("Ortalama sıcaklık (°C)", f"{sum(d.get('temperature', 0) for d in sensor_data) / n:.1f}"),
            ("Ortalama nem (%)", f"{sum(d.get('humidity', 0) for d in sensor_data) / n:.1f}"),
            ("Ortalama toprak nemi (%)", f"{sum(d.get('soil_moisture', 0) for d in sensor_data) / n:.1f}"),
        ]

        buf = BytesIO()
        c = pdf_canvas.Canvas(buf, pagesize=A4)
        width, height = A4
        c.setFont("Helvetica-Bold", 18)
        c.drawString(2 * cm, height - 3 * cm, "TOPRAK - Ciftlik Raporu")
        c.setFont("Helvetica", 11)
        c.drawString(2 * cm, height - 4.2 * cm, f"Ciftlik: {farm.get('name', 'Bilinmeyen')}")
        c.drawString(2 * cm, height - 4.9 * cm, f"Olusturulma: {datetime.utcnow().strftime('%Y-%m-%d %H:%M')} UTC")

        y = height - 6.2 * cm
        c.setFont("Helvetica-Bold", 12)
        c.drawString(2 * cm, y, "Ozet Istatistikler (Son 30 Gun)")
        c.setFont("Helvetica", 11)
        y -= 0.9 * cm
        for label, value in stats:
            c.drawString(2.2 * cm, y, f"- {label}:")
            c.drawRightString(width - 2.2 * cm, y, value)
            y -= 0.75 * cm

        c.setFont("Helvetica", 8)
        c.drawString(2 * cm, 1.5 * cm, "TOPRAK Tarim Platformu - otomatik uretilmis rapor")
        c.save()

        response = make_response(buf.getvalue())
        response.headers["Content-Type"] = "application/pdf"
        response.headers["Content-Disposition"] = f"attachment; filename=ciftlik_{farm_id}_rapor.pdf"
        return response
    except Exception as e:
        return jsonify({"error": str(e)}), 500
