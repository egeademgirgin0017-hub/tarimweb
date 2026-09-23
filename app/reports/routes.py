"""
TOPRAK - Reports Routes (Optimized)
Rapor oluşturma endpoint'leri.
"""

from datetime import UTC
from datetime import datetime
from datetime import timedelta

from bson import ObjectId
from flask import Blueprint
from flask import Response
from flask import g
from flask import jsonify
from flask import request

from app import limiter
from app.core.auth import token_required
from app.database import db

reports_bp = Blueprint("reports", __name__, url_prefix="/api/reports")


def _user_farms(user_id):
    return list(db.farms.find({"owner_id": ObjectId(user_id)}))


def _build_pdf(title, rows, headers):
    from io import BytesIO

    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import Paragraph
    from reportlab.platypus import SimpleDocTemplate
    from reportlab.platypus import Spacer
    from reportlab.platypus import Table
    from reportlab.platypus import TableStyle

    buf = BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=A4, rightMargin=15, leftMargin=15, topMargin=15, bottomMargin=15
    )
    styles = getSampleStyleSheet()
    story = [Paragraph(title, styles["Title"]), Spacer(1, 8)]

    if rows:
        data = [headers] + [[str(r.get(h, "")) for h in headers] for r in rows]
    else:
        data = [["Bilgi"], ["Veri bulunamadi"]]

    table = Table(data, repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1c3526")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.whitesmoke),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.lightgrey),
                (
                    "ROWBACKGROUNDS",
                    (0, 1),
                    (-1, -1),
                    [colors.whitesmoke, colors.HexColor("#f3f1e8")],
                ),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]
        )
    )
    story.append(table)

    doc.build(story)
    pdf = buf.getvalue()
    buf.close()
    return pdf


@reports_bp.route("/weekly", methods=["GET"])
@token_required
@limiter.limit("10 per minute")
def weekly_report():
    """Haftalik PDF raporu."""
    user = g.current_user
    uid = ObjectId(user["_id"])
    week_ago = datetime.now(UTC).replace(tzinfo=None) - timedelta(days=7)

    sensor_rows = list(
        db.sensor_data.find({"owner_id": uid, "timestamp": {"$gte": week_ago}})
        .sort("timestamp", -1)
        .limit(500)
    )

    rows = [
        {
            "timestamp": r.get("timestamp"),
            "sensor_type": r.get("sensor_type", ""),
            "value": r.get("value", ""),
        }
        for r in sensor_rows
    ]

    pdf = _build_pdf(
        "Haftalik Veri Raporu (TOPRAK)", rows, ["timestamp", "sensor_type", "value"]
    )
    return Response(
        pdf,
        mimetype="application/pdf",
        headers={
            "Content-Disposition": f"attachment; filename=weekly_report_{int(datetime.now(UTC).timestamp())}.pdf"
        },
    )


@reports_bp.route("/monthly", methods=["GET"])
@token_required
@limiter.limit("10 per minute")
def monthly_report():
    """Aylik PDF raporu."""
    user = g.current_user
    farms = _user_farms(user["_id"])
    rows = [
        {
            "name": f.get("name", ""),
            "city": f.get("city", ""),
            "field_count": len(f.get("fields", [])),
        }
        for f in farms
    ]

    pdf = _build_pdf(
        "Aylik Çiftlik Raporu (TOPRAK)", rows, ["name", "city", "field_count"]
    )
    return Response(
        pdf,
        mimetype="application/pdf",
        headers={
            "Content-Disposition": f"attachment; filename=monthly_report_{int(datetime.now(UTC).timestamp())}.pdf"
        },
    )


@reports_bp.route("/farm-summary", methods=["GET"])
@token_required
@limiter.limit("10 per minute")
def get_farm_summary_report():
    """Çiftlik özet raporu."""
    user = g.current_user
    farm_id = request.args.get("farm_id")

    if not farm_id:
        return jsonify({"error": "farm_id gerekli"}), 400

    farm = db.farms.find_one(
        {"_id": ObjectId(farm_id), "owner_id": ObjectId(user["_id"])}
    )

    if not farm:
        return jsonify({"error": "Çiftlik bulunamadı"}), 404

    fields = list(db.fields.find({"farm_id": ObjectId(farm_id)}))
    field_ids = [f["_id"] for f in fields]

    devices = list(db.devices.find({"field_id": {"$in": field_ids}}))
    crops = list(db.crops.find({"field_id": {"$in": field_ids}}))

    # Sulama istatistikleri
    irrigation_stats = list(
        db.irrigation_records.aggregate(
            [
                {"$match": {"farm_id": ObjectId(farm_id), "status": "completed"}},
                {
                    "$group": {
                        "_id": None,
                        "total_water": {"$sum": "$water_volume_liters"},
                        "total_sessions": {"$sum": 1},
                    }
                },
            ]
        )
    )

    report = {
        "farm": {
            "name": farm.get("name"),
            "area_hectare": farm.get("area_hectare"),
        },
        "summary": {
            "field_count": len(fields),
            "device_count": len(devices),
            "crop_count": len(crops),
            "total_water_liters": (
                irrigation_stats[0]["total_water"] if irrigation_stats else 0
            ),
            "total_irrigation_sessions": (
                irrigation_stats[0]["total_sessions"] if irrigation_stats else 0
            ),
        },
        "fields": [
            {"name": f.get("name"), "area": f.get("area_hectare")} for f in fields
        ],
        "devices": [
            {"name": d.get("name"), "status": d.get("status")} for d in devices
        ],
        "crops": [{"type": c.get("type"), "status": c.get("status")} for c in crops],
        "generated_at": datetime.now(UTC).replace(tzinfo=None).isoformat(),
    }

    return jsonify(report)


@reports_bp.route("/crop-yield", methods=["GET"])
@token_required
@limiter.limit("10 per minute")
def get_crop_yield_report():
    """Ekin verim raporu."""
    user = g.current_user

    pipeline = [
        {"$match": {"owner_id": ObjectId(user["_id"])}},
        {
            "$group": {
                "_id": "$type",
                "count": {"$sum": 1},
                "total_area": {"$sum": "$area_hectare"},
            }
        },
    ]

    results = list(db.crops.aggregate(pipeline))

    return jsonify(
        {
            "crop_summary": results,
            "generated_at": datetime.now(UTC).replace(tzinfo=None).isoformat(),
        }
    )
