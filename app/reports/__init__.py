"""PDF Rapor olusturma modulu."""

from io import BytesIO
from datetime import UTC, datetime, timedelta

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import cm, mm
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
    Image,
)
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.enums import TA_CENTER, TA_LEFT

from app.database import db


# Renk paleti
PRIMARY = colors.HexColor("#8dc63f")
PRIMARY_DARK = colors.HexColor("#6fa82a")
DARK = colors.HexColor("#1c3526")
GRAY = colors.HexColor("#7c8c80")
LIGHT_GRAY = colors.HexColor("#f3f1e8")
WHITE = colors.white


def _get_styles():
    styles = getSampleStyleSheet()
    styles.add(
        ParagraphStyle(
            name="ReportTitle",
            fontSize=24,
            textColor=PRIMARY_DARK,
            spaceAfter=6,
            alignment=TA_CENTER,
            fontName="Helvetica-Bold",
        )
    )
    styles.add(
        ParagraphStyle(
            name="ReportSubtitle",
            fontSize=12,
            textColor=GRAY,
            spaceAfter=20,
            alignment=TA_CENTER,
        )
    )
    styles.add(
        ParagraphStyle(
            name="SectionHeader",
            fontSize=14,
            textColor=DARK,
            spaceBefore=16,
            spaceAfter=8,
            fontName="Helvetica-Bold",
        )
    )
    styles.add(
        ParagraphStyle(
            name="ReportBodyText",
            fontSize=10,
            textColor=DARK,
            spaceAfter=4,
        )
    )
    styles.add(
        ParagraphStyle(
            name="StatNumber",
            fontSize=28,
            textColor=PRIMARY,
            fontName="Helvetica-Bold",
        )
    )
    styles.add(
        ParagraphStyle(
            name="StatLabel",
            fontSize=9,
            textColor=GRAY,
        )
    )
    return styles


def _make_table(data, col_widths=None):
    t = Table(data, colWidths=col_widths)
    t.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), PRIMARY),
                ("TEXTCOLOR", (0, 0), (-1, 0), WHITE),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, 0), 10),
                ("FONTSIZE", (0, 1), (-1, -1), 9),
                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("GRID", (0, 0), (-1, -1), 0.5, GRAY),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [WHITE, LIGHT_GRAY]),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    return t


def generate_weekly_report(user_id):
    """Haftalik PDF rapor olustur."""
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=2 * cm,
        leftMargin=2 * cm,
        topMargin=2 * cm,
        bottomMargin=2 * cm,
    )
    styles = _get_styles()
    elements = []

    now = datetime.now(UTC).replace(tzinfo=None)
    week_ago = now - timedelta(days=7)

    # Baslik
    elements.append(Paragraph("TOPRAK", styles["ReportTitle"]))
    elements.append(
        Paragraph("Akilli Tarim Izleme Platformu", styles["ReportSubtitle"])
    )
    elements.append(
        Paragraph(
            f'Haftalik Rapor - {now.strftime("%d.%m.%Y")}', styles["ReportSubtitle"]
        )
    )
    elements.append(Spacer(1, 20))

    # Kullanici bilgisi
    user = db.users.find_one({"_id": __import__("bson").ObjectId(user_id)})
    if user:
        elements.append(
            Paragraph(f'Kullanici: {user.get("name", "-")}', styles["ReportBodyText"])
        )
        elements.append(
            Paragraph(f'E-posta: {user.get("email", "-")}', styles["ReportBodyText"])
        )
    elements.append(Spacer(1, 12))

    # Ozet istatistikler
    elements.append(Paragraph("Ozet Istatistikler", styles["SectionHeader"]))

    farm_count = db.farms.count_documents({"user_id": user_id})
    device_count = db.devices.count_documents({"user_id": user_id})
    online_devices = db.devices.count_documents(
        {"user_id": user_id, "status": "online"}
    )
    total_readings = db.sensor_readings.count_documents({"metadata.user_id": user_id})
    week_readings = db.sensor_readings.count_documents(
        {"metadata.user_id": user_id, "timestamp": {"$gte": week_ago}}
    )
    unread_notifications = db.notifications.count_documents(
        {"user_id": user_id, "read": False}
    )

    stat_data = [
        [
            Paragraph(str(farm_count), styles["StatNumber"]),
            Paragraph(str(device_count), styles["StatNumber"]),
            Paragraph(str(online_devices), styles["StatNumber"]),
            Paragraph(str(week_readings), styles["StatNumber"]),
        ],
        [
            Paragraph("Toplam Ciftlik", styles["StatLabel"]),
            Paragraph("Toplam Cihaz", styles["StatLabel"]),
            Paragraph("Online Cihaz", styles["StatLabel"]),
            Paragraph("Haftalik Okuma", styles["StatLabel"]),
        ],
    ]
    elements.append(_make_table(stat_data, col_widths=[4 * cm] * 4))
    elements.append(Spacer(1, 16))

    # Son 7 gunun okumalari
    elements.append(Paragraph("Son 7 Gun - Sensor Okumalari", styles["SectionHeader"]))

    recent_readings = list(
        db.sensor_readings.find(
            {"metadata.user_id": user_id, "timestamp": {"$gte": week_ago}}
        )
        .sort("timestamp", -1)
        .limit(50)
    )

    if recent_readings:
        table_data = [
            ["Tarih", "Cihaz", "Sicaklik (°C)", "Nem (%)", "Toprak Nem (%)", "Isik"]
        ]
        for r in recent_readings[:20]:
            ts = r.get("timestamp")
            ts_str = ts.strftime("%d/%m %H:%M") if isinstance(ts, datetime) else "-"
            device_id = r.get("metadata", {}).get("device_id", "-")[:8]
            table_data.append(
                [
                    ts_str,
                    f"{device_id}...",
                    str(r.get("temperature", "-")),
                    str(r.get("humidity", "-")),
                    str(r.get("soil_moisture", "-")),
                    str(r.get("light", "-")),
                ]
            )
        elements.append(
            _make_table(
                table_data,
                col_widths=[3 * cm, 2.5 * cm, 2.5 * cm, 2 * cm, 2.5 * cm, 2 * cm],
            )
        )
    else:
        elements.append(
            Paragraph("Bu hafta kayitli okuma bulunamadi.", styles["ReportBodyText"])
        )

    elements.append(Spacer(1, 16))

    # Cihaz listesi
    elements.append(Paragraph("Cihaz Listesi", styles["SectionHeader"]))
    devices = list(db.devices.find({"user_id": user_id}))
    if devices:
        device_data = [["Cihaz Adi", "Konum", "Durum", "Son Gorulme"]]
        for d in devices:
            last_seen = d.get("last_seen")
            last_str = (
                last_seen.strftime("%d/%m/%Y %H:%M")
                if isinstance(last_seen, datetime)
                else "-"
            )
            device_data.append(
                [
                    d.get("device_name", "-"),
                    d.get("location", "-") or "-",
                    d.get("status", "-"),
                    last_str,
                ]
            )
        elements.append(
            _make_table(device_data, col_widths=[4 * cm, 4 * cm, 3 * cm, 4 * cm])
        )

    elements.append(Spacer(1, 16))

    # Bildirimler
    elements.append(Paragraph("Son Bildirimler", styles["SectionHeader"]))
    notifications = list(
        db.notifications.find({"user_id": user_id}).sort("created_at", -1).limit(10)
    )
    if notifications:
        notif_data = [["Tarih", "Tip", "Baslik", "Mesaj"]]
        for n in notifications:
            ts = n.get("created_at")
            ts_str = ts.strftime("%d/%m %H:%M") if isinstance(ts, datetime) else "-"
            notif_data.append(
                [
                    ts_str,
                    n.get("type", "-"),
                    n.get("title", "-"),
                    n.get("message", "-")[:50],
                ]
            )
        elements.append(
            _make_table(notif_data, col_widths=[2.5 * cm, 3 * cm, 4 * cm, 5 * cm])
        )
    else:
        elements.append(Paragraph("Bildirim bulunamadi.", styles["ReportBodyText"]))

    # Alt bilgi
    elements.append(Spacer(1, 30))
    elements.append(
        Paragraph(
            f'Bu rapot TOPRAK Akilli Tarim Platformu tarafindan otomatik olusturulmustur. - {now.strftime("%d.%m.%Y %H:%M")}',
            ParagraphStyle("Footer", fontSize=8, textColor=GRAY, alignment=TA_CENTER),
        )
    )

    doc.build(elements)
    buffer.seek(0)
    return buffer


def generate_monthly_report(user_id):
    """Aylik PDF rapor olustur."""
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=2 * cm,
        leftMargin=2 * cm,
        topMargin=2 * cm,
        bottomMargin=2 * cm,
    )
    styles = _get_styles()
    elements = []

    now = datetime.now(UTC).replace(tzinfo=None)
    month_ago = now - timedelta(days=30)

    # Baslik
    elements.append(Paragraph("TOPRAK", styles["ReportTitle"]))
    elements.append(
        Paragraph("Akilli Tarim Izleme Platformu", styles["ReportSubtitle"])
    )
    elements.append(
        Paragraph(f'Aylik Rapor - {now.strftime("%B %Y")}', styles["ReportSubtitle"])
    )
    elements.append(Spacer(1, 20))

    # Kullanici bilgisi
    user = db.users.find_one({"_id": __import__("bson").ObjectId(user_id)})
    if user:
        elements.append(
            Paragraph(f'Kullanici: {user.get("name", "-")}', styles["ReportBodyText"])
        )
    elements.append(Spacer(1, 12))

    # Ozet
    elements.append(Paragraph("Aylik Ozet", styles["SectionHeader"]))

    month_readings = list(
        db.sensor_readings.find(
            {"metadata.user_id": user_id, "timestamp": {"$gte": month_ago}}
        ).sort("timestamp", -1)
    )

    if month_readings:
        temps = [
            r.get("temperature")
            for r in month_readings
            if r.get("temperature") is not None
        ]
        humidities = [
            r.get("humidity") for r in month_readings if r.get("humidity") is not None
        ]
        soils = [
            r.get("soil_moisture")
            for r in month_readings
            if r.get("soil_moisture") is not None
        ]

        def safe_stats(values):
            if not values:
                return "-", "-", "-"
            return (
                round(min(values), 1),
                round(max(values), 1),
                round(sum(values) / len(values), 1),
            )

        t_min, t_max, t_avg = safe_stats(temps)
        h_min, h_max, h_avg = safe_stats(humidities)
        s_min, s_max, s_avg = safe_stats(soils)

        stat_data = [
            ["", "Minimum", "Maksimum", "Ortalama"],
            ["Sicaklik (°C)", str(t_min), str(t_max), str(t_avg)],
            ["Nem (%)", str(h_min), str(h_max), str(h_avg)],
            ["Toprak Nem (%)", str(s_min), str(s_max), str(s_avg)],
        ]
        elements.append(
            _make_table(stat_data, col_widths=[4 * cm, 4 * cm, 4 * cm, 4 * cm])
        )
    else:
        elements.append(
            Paragraph("Bu ay kayitli okuma bulunamadi.", styles["ReportBodyText"])
        )

    elements.append(Spacer(1, 16))

    # Cihaz performans
    elements.append(Paragraph("Cihaz Performans Ozeti", styles["SectionHeader"]))
    devices = list(db.devices.find({"user_id": user_id}))
    if devices:
        dev_data = [["Cihaz", "Durum", "Toplam Okuma", "Aylik Okuma"]]
        for d in devices:
            did = str(d["_id"])
            total = db.sensor_readings.count_documents({"metadata.device_id": did})
            monthly = db.sensor_readings.count_documents(
                {"metadata.device_id": did, "timestamp": {"$gte": month_ago}}
            )
            dev_data.append(
                [
                    d.get("device_name", "-"),
                    d.get("status", "-"),
                    str(total),
                    str(monthly),
                ]
            )
        elements.append(
            _make_table(dev_data, col_widths=[4 * cm, 3 * cm, 4 * cm, 4 * cm])
        )

    # Alt bilgi
    elements.append(Spacer(1, 30))
    elements.append(
        Paragraph(
            f'Bu rapot TOPRAK Akilli Tarim Platformu tarafindan otomatik olusturulmustur. - {now.strftime("%d.%m.%Y %H:%M")}',
            ParagraphStyle("Footer", fontSize=8, textColor=GRAY, alignment=TA_CENTER),
        )
    )

    doc.build(elements)
    buffer.seek(0)
    return buffer
