"""
Raporlama Servisi
=================
PDF ve Excel rapor oluşturma.
"""

from datetime import UTC, datetime, timedelta
import io
import json

from bson import ObjectId
from flask import Blueprint, jsonify, make_response, request
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import cm
from reportlab.pdfgen import canvas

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
        since = datetime.now(UTC).replace(tzinfo=None) - timedelta(days=30)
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
            "generated_at": datetime.now(UTC).replace(tzinfo=None).isoformat(),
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
        since = datetime.now(UTC).replace(tzinfo=None) - timedelta(days=days)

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
    since = datetime.now(UTC).replace(tzinfo=None) - timedelta(days=7)
    recent_readings = db.sensor_readings.count_documents(
        {
            "device_id": {"$in": [d["device_id"] for d in db.devices.find({"user_id": user_id})]},
            "timestamp": {"$gte": since},
        }
    )

    summary = {
        "user_id": user_id,
        "generated_at": datetime.now(UTC).replace(tzinfo=None).isoformat(),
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

        since = datetime.now(UTC).replace(tzinfo=None) - timedelta(days=30)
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
        c.drawString(
            2 * cm,
            height - 4.9 * cm,
            f"Olusturulma: {datetime.now(UTC).replace(tzinfo=None).strftime('%Y-%m-%d %H:%M')} UTC",
        )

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


def _draw_bar_chart(c, x, y, width, height, labels, values, color="#4b5c50"):
    """Reportlab canvas uzerine basit bar chart cizer (matplotlib bagimliligi yok)."""
    if not values:
        return
    max_v = max(values) or 1
    n = len(values)
    gap = width * 0.03
    bar_w = (width - gap * (n + 1)) / max(n, 1)
    chart_h = height - 0.9 * cm
    c.setFont("Helvetica", 7)
    for i, (label, value) in enumerate(zip(labels, values)):
        bar_h = (float(value) / max_v) * chart_h
        bx = x + gap + i * (bar_w + gap)
        c.setFillColor(HexColor(color))
        c.rect(bx, y + 0.6 * cm, bar_w, bar_h, stroke=0, fill=1)
        c.setFillColor(HexColor("#182a1f"))
        c.drawCentredString(bx + bar_w / 2, y + 0.6 * cm + bar_h + 4, str(value))
        c.drawCentredString(bx + bar_w / 2, y + 0.25 * cm, str(label)[:12])


def _farm_irrigation_totals(farm_id: str) -> dict:
    """Ciftligin son 30 gun sulama olaylari ve su miktarini toplar."""
    from app.database import db

    since = datetime.now(UTC).replace(tzinfo=None) - timedelta(days=30)
    pipeline = [
        {"$match": {"farm_id": farm_id, "timestamp": {"$gte": since}}},
        {
            "$group": {
                "_id": None,
                "events": {"$sum": 1},
                "liters": {"$sum": {"$ifNull": ["$water_liters", 0]}},
            }
        },
    ]
    rows = list(db.irrigation_events.aggregate(pipeline))
    if rows:
        return {"events": rows[0].get("events", 0), "liters": rows[0].get("liters", 0) or 0}
    return {"events": 0, "liters": 0}


@reports_service_bp.route("/compare/pdf", methods=["GET"])
def compare_farms_pdf():
    """Coklu ciftlik karsilastirma raporu (bar chart'li PDF)."""
    try:
        farm_ids = [f.strip() for f in request.args.get("farms", "").split(",") if f.strip()][:6]
        if len(farm_ids) < 2:
            return jsonify({"error": "En az 2 ciftlik gerekli: ?farms=id1,id2"}), 400

        from app.database import db

        farms = {
            str(f["_id"]): f
            for f in db.farms.find({"_id": {"$in": [ObjectId(i) for i in farm_ids if ObjectId.is_valid(i)]}})
        }

        labels, events_list, liters_list = [], [], []
        for fid in farm_ids:
            farm = farms.get(fid) or db.farms.find_one({"_id": ObjectId(fid)}) if ObjectId.is_valid(fid) else None
            labels.append((farm or {}).get("name", fid[:8]))
            totals = _farm_irrigation_totals(fid)
            events_list.append(totals["events"])
            liters_list.append(totals["liters"])

        buf = io.BytesIO()
        c = canvas.Canvas(buf, pagesize=A4)
        width, height = A4
        c.setFont("Helvetica-Bold", 16)
        c.drawString(2 * cm, height - 3 * cm, "TOPRAK - Ciftlik Karsilastirma Raporu")
        c.setFont("Helvetica", 11)
        c.drawString(2 * cm, height - 4.2 * cm, f"Ciftlik sayisi: {len(farm_ids)} | Donem: Son 30 Gun")
        c.drawString(
            2 * cm,
            height - 4.9 * cm,
            f"Olusturulma: {datetime.now(UTC).replace(tzinfo=None).strftime('%Y-%m-%d %H:%M')} UTC",
        )

        c.setFont("Helvetica-Bold", 12)
        c.drawString(2 * cm, height - 6.4 * cm, "Sulama Olayi Sayisi")
        _draw_bar_chart(
            c, 1.5 * cm, height - 12.4 * cm, width - 3.5 * cm, 5.4 * cm, labels, events_list, color="#4b5c50"
        )

        c.setFont("Helvetica-Bold", 12)
        c.drawString(2 * cm, height - 13.2 * cm, "Kullanilan Su (L)")
        _draw_bar_chart(
            c, 1.5 * cm, height - 19.2 * cm, width - 3.5 * cm, 5.4 * cm, labels, liters_list, color="#5b9bd5"
        )

        c.setFont("Helvetica", 8)
        c.drawString(2 * cm, 1.5 * cm, "TOPRAK Tarim Platformu - otomatik uretilmis rapor")
        c.save()

        response = make_response(buf.getvalue())
        response.headers["Content-Type"] = "application/pdf"
        response.headers["Content-Disposition"] = "attachment; filename=ciftlik_karsilastirma.pdf"
        return response
    except Exception as e:
        return jsonify({"error": str(e)}), 500
