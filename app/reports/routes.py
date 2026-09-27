"""
TOPRAK - Reports Routes (Optimized)
Rapor oluşturma endpoint'leri.
"""

from datetime import UTC
from datetime import datetime
from datetime import timedelta

from flask import Blueprint
from flask import Response
from flask import g
from flask import jsonify
from flask import request

from app import limiter
from app.core.auth import token_required
from app.database import db
from app.utilities import parse_object_id

reports_bp = Blueprint("reports", __name__, url_prefix="/api/reports")


def _user_farms(user_id):
    """Kullanıcının çiftlikleri.

    `owner_id: ObjectId(...)` arıyordu; yazıcılar `user_id` (str) saklıyor
    (farms/routes.py:57) ve `_id` ObjectId olarak kalır. Bu yüzden 4 rapor
    ucunun tamamı kalıcı olarak boş dönüyordu (9.20/P0-8).
    """
    return list(db.farms.find({"user_id": str(user_id)}))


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
    week_ago = datetime.now(UTC).replace(tzinfo=None) - timedelta(days=7)

    # Sensörler `sensor_readings`e, geniş (wide) satırlar olarak yazılıyor
    # (iot/routes.py:212). `sensor_data` + `sensor_type`/`value` ölü şema.
    sensor_rows = list(
        db.sensor_readings.find(
            {"metadata.user_id": str(user["_id"]), "timestamp": {"$gte": week_ago}}
        )
        .sort("timestamp", -1)
        .limit(500)
    )

    rows = [
        {
            "timestamp": r.get("timestamp"),
            "device_id": (r.get("metadata") or {}).get("device_id", ""),
            "temperature": r.get("temperature", ""),
            "humidity": r.get("humidity", ""),
            "soil_moisture": r.get("soil_moisture", ""),
        }
        for r in sensor_rows
    ]

    pdf = _build_pdf(
        "Haftalik Veri Raporu (TOPRAK)",
        rows,
        ["timestamp", "device_id", "temperature", "humidity", "soil_moisture"],
    )
    return Response(
        pdf,
        mimetype="application/pdf",
        headers={
            "Content-Disposition": f"attachment; filename=weekly_report_{int(datetime.now(UTC).timestamp())}.pdf",
            # Boş tabloyu "başarılı indirme" olmaktan çıkar (9.23 / P0-11).
            "X-Data-Rows": str(len(rows)),
        },
    )


@reports_bp.route("/monthly", methods=["GET"])
@token_required
@limiter.limit("10 per minute")
def monthly_report():
    """Aylik PDF raporu."""
    user = g.current_user
    farms = _user_farms(user["_id"])
    # Tarlalar `fields` koleksiyonunda, farms dokümanının içinde değil.
    # (fields/__init__.py:59 her tarla için ayrı doküman yazar.)
    farm_keys = [str(f["_id"]) for f in farms]
    field_counts: dict = {}
    for doc in db.fields.aggregate(
        [
            {"$match": {"farm_id": {"$in": farm_keys}}},
            {"$group": {"_id": "$farm_id", "count": {"$sum": 1}}},
        ]
    ):
        field_counts[doc["_id"]] = doc["count"]

    rows = [
        {
            "name": f.get("name", ""),
            "city": f.get("city", ""),
            "field_count": field_counts.get(str(f["_id"]), 0),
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
            "Content-Disposition": f"attachment; filename=monthly_report_{int(datetime.now(UTC).timestamp())}.pdf",
            "X-Data-Rows": str(len(rows)),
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

    farm_oid = parse_object_id(farm_id)
    if not farm_oid:
        return jsonify({"error": "Geçersiz farm_id"}), 400

    farm = db.farms.find_one({"_id": farm_oid, "user_id": str(user["_id"])})

    if not farm:
        return jsonify({"error": "Çiftlik bulunamadı"}), 404

    # Tarla/cihaz/ekin `farm_id` alanını STRING saklıyor
    # (fields/__init__.py:59, devices/service.py:255, crops/routes.py:55);
    # eski kod ObjectId ve `field_id` ile arıyordu, hiçbir şey eşleşmiyordu.
    farm_key = str(farm_oid)
    fields = list(db.fields.find({"farm_id": farm_key}))
    devices = list(db.devices.find({"farm_id": farm_key}))
    crops = list(db.crops.find({"farm_id": farm_key}))

    # Sulama: `irrigation` vana kayıtlarında `completed`/`water_volume_liters`
    # tutulmuyor; sayaç ve aktif vana sayısı verilebiliyor.
    irrigation_stats = list(
        db.irrigation.aggregate(
            [
                {"$match": {"farm_id": farm_key}},
                {
                    "$group": {
                        "_id": None,
                        "total_sessions": {"$sum": 1},
                        "active_sessions": {
                            "$sum": {"$cond": [{"$eq": ["$status", "aktif"]}, 1, 0]}
                        },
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
            "active_irrigation_count": (
                irrigation_stats[0]["active_sessions"] if irrigation_stats else 0
            ),
            "total_irrigation_sessions": (
                irrigation_stats[0]["total_sessions"] if irrigation_stats else 0
            ),
        },
        "fields": [
            {"name": f.get("name"), "area": f.get("area_hectare")} for f in fields
        ],
        "devices": [
            {
                "name": d.get("device_name") or d.get("name"),
                "status": d.get("status"),
            }
            for d in devices
        ],
        "crops": [
            {"type": c.get("crop_name"), "status": c.get("status")} for c in crops
        ],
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
        {"$match": {"user_id": str(user["_id"])}},
        {
            "$group": {
                "_id": "$crop_name",
                "count": {"$sum": 1},
            }
        },
        {"$sort": {"count": -1}},
    ]

    results = list(db.crops.aggregate(pipeline))

    return jsonify(
        {
            "crop_summary": results,
            "generated_at": datetime.now(UTC).replace(tzinfo=None).isoformat(),
        }
    )
