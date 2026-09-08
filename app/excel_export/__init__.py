"""Excel Export modulu."""

from io import BytesIO
from datetime import UTC, datetime, timedelta

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter

from app.database import db


# Stil tanımları
HEADER_FONT = Font(bold=True, color="FFFFFF", size=11)
HEADER_FILL = PatternFill(start_color="8dc63f", end_color="8dc63f", fill_type="solid")
HEADER_ALIGNMENT = Alignment(horizontal="center", vertical="center")
BORDER = Border(
    left=Side(style="thin"),
    right=Side(style="thin"),
    top=Side(style="thin"),
    bottom=Side(style="thin"),
)


def _style_header(ws, row=1, max_col=6):
    for col in range(1, max_col + 1):
        cell = ws.cell(row=row, column=col)
        cell.font = HEADER_FONT
        cell.fill = HEADER_FILL
        cell.alignment = HEADER_ALIGNMENT
        cell.border = BORDER


def _auto_width(ws):
    for column in ws.columns:
        max_length = 0
        column_letter = get_column_letter(column[0].column)
        for cell in column:
            try:
                if len(str(cell.value)) > max_length:
                    max_length = len(str(cell.value))
            except:
                pass
        adjusted_width = min(max_length + 2, 50)
        ws.column_dimensions[column_letter].width = adjusted_width


def export_sensors_to_excel(user_id, days=30):
    """Sensor verilerini Excel'e aktar."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Sensor Verileri"

    # Baslik
    headers = [
        "Tarih",
        "Cihaz ID",
        "Sicaklik (°C)",
        "Nem (%)",
        "Toprak Nem (%)",
        "Isik",
    ]
    for col, header in enumerate(headers, 1):
        ws.cell(row=1, column=col, value=header)
    _style_header(ws, 1, len(headers))

    # Veriler
    since = datetime.now(UTC).replace(tzinfo=None) - timedelta(days=days)
    readings = list(
        db.sensor_readings.find(
            {"metadata.user_id": user_id, "timestamp": {"$gte": since}}
        ).sort("timestamp", -1)
    )

    for row, r in enumerate(readings, 2):
        ts = r.get("timestamp")
        ws.cell(
            row=row,
            column=1,
            value=ts.strftime("%d/%m/%Y %H:%M") if isinstance(ts, datetime) else "-",
        )
        ws.cell(
            row=row, column=2, value=r.get("metadata", {}).get("device_id", "-")[:12]
        )
        ws.cell(row=row, column=3, value=r.get("temperature"))
        ws.cell(row=row, column=4, value=r.get("humidity"))
        ws.cell(row=row, column=5, value=r.get("soil_moisture"))
        ws.cell(row=row, column=6, value=r.get("light"))

    _auto_width(ws)

    buffer = BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    return buffer


def export_farms_to_excel(user_id):
    """Ciftlik verilerini Excel'e aktar."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Ciftlikler"

    headers = ["Ciftlik Adi", "Sehir", "Ilce", "Enlem", "Boylam", "Olusturulma Tarihi"]
    for col, header in enumerate(headers, 1):
        ws.cell(row=1, column=col, value=header)
    _style_header(ws, 1, len(headers))

    farms = list(db.farms.find({"user_id": user_id}).sort("created_at", -1))

    for row, f in enumerate(farms, 2):
        ts = f.get("created_at")
        ws.cell(row=row, column=1, value=f.get("name", "-"))
        ws.cell(row=row, column=2, value=f.get("city", "-"))
        ws.cell(row=row, column=3, value=f.get("district", "-"))
        ws.cell(row=row, column=4, value=f.get("latitude"))
        ws.cell(row=row, column=5, value=f.get("longitude"))
        ws.cell(
            row=row,
            column=6,
            value=ts.strftime("%d/%m/%Y") if isinstance(ts, datetime) else "-",
        )

    _auto_width(ws)

    buffer = BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    return buffer


def export_devices_to_excel(user_id):
    """Cihaz verilerini Excel'e aktar."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Cihazlar"

    headers = ["Cihaz Adi", "Konum", "Durum", "Son Gorulme", "Olusturulma Tarihi"]
    for col, header in enumerate(headers, 1):
        ws.cell(row=1, column=col, value=header)
    _style_header(ws, 1, len(headers))

    devices = list(db.devices.find({"user_id": user_id}).sort("created_at", -1))

    for row, d in enumerate(devices, 2):
        last_seen = d.get("last_seen")
        created_at = d.get("created_at")
        ws.cell(row=row, column=1, value=d.get("device_name", "-"))
        ws.cell(row=row, column=2, value=d.get("location", "-") or "-")
        ws.cell(row=row, column=3, value=d.get("status", "-"))
        ws.cell(
            row=row,
            column=4,
            value=(
                last_seen.strftime("%d/%m/%Y %H:%M")
                if isinstance(last_seen, datetime)
                else "-"
            ),
        )
        ws.cell(
            row=row,
            column=5,
            value=(
                created_at.strftime("%d/%m/%Y")
                if isinstance(created_at, datetime)
                else "-"
            ),
        )

    _auto_width(ws)

    buffer = BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    return buffer


def export_crops_to_excel(user_id):
    """Ekim planlarini Excel'e aktar."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Ekim Planlari"

    headers = ["Urun Adi", "Ciftlik", "Ekim Tarihi", "Hasat Tarihi", "Durum"]
    for col, header in enumerate(headers, 1):
        ws.cell(row=1, column=col, value=header)
    _style_header(ws, 1, len(headers))

    crops = list(db.crops.find({"user_id": user_id}).sort("created_at", -1))

    for row, c in enumerate(crops, 2):
        ws.cell(row=row, column=1, value=c.get("crop_name", "-"))
        ws.cell(row=row, column=2, value=c.get("farm_name", "-") or "-")
        ws.cell(row=row, column=3, value=c.get("plant_date", "-") or "-")
        ws.cell(row=row, column=4, value=c.get("harvest_date", "-") or "-")
        ws.cell(row=row, column=5, value=c.get("status", "-"))

    _auto_width(ws)

    buffer = BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    return buffer


def export_irrigation_to_excel(user_id):
    """Sulama vanalarini Excel'e aktar."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Sulama Vanalari"

    headers = ["Vana Adi", "Ciftlik", "Durum", "Zamanlama", "Son Calisma"]
    for col, header in enumerate(headers, 1):
        ws.cell(row=1, column=col, value=header)
    _style_header(ws, 1, len(headers))

    valves = list(db.irrigation.find({"user_id": user_id}).sort("created_at", -1))

    for row, v in enumerate(valves, 2):
        last_run = v.get("last_run")
        ws.cell(row=row, column=1, value=v.get("name", "-"))
        ws.cell(row=row, column=2, value=v.get("farm_name", "-") or "-")
        ws.cell(row=row, column=3, value=v.get("status", "-"))
        ws.cell(row=row, column=4, value=v.get("schedule", "-") or "-")
        ws.cell(
            row=row,
            column=5,
            value=(
                last_run.strftime("%d/%m/%Y %H:%M")
                if isinstance(last_run, datetime)
                else "-"
            ),
        )

    _auto_width(ws)

    buffer = BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    return buffer


def export_all_to_excel(user_id, days=30):
    """Tum verileri tek Excel dosyasina aktar (cek sayfalar)."""
    wb = Workbook()

    # Sayfa 1: Sensor Verileri
    ws1 = wb.active
    ws1.title = "Sensor Verileri"
    headers = [
        "Tarih",
        "Cihaz ID",
        "Sicaklik (°C)",
        "Nem (%)",
        "Toprak Nem (%)",
        "Isik",
    ]
    for col, header in enumerate(headers, 1):
        ws1.cell(row=1, column=col, value=header)
    _style_header(ws1, 1, len(headers))

    since = datetime.now(UTC).replace(tzinfo=None) - timedelta(days=days)
    readings = list(
        db.sensor_readings.find(
            {"metadata.user_id": user_id, "timestamp": {"$gte": since}}
        )
        .sort("timestamp", -1)
        .limit(1000)
    )

    for row, r in enumerate(readings, 2):
        ts = r.get("timestamp")
        ws1.cell(
            row=row,
            column=1,
            value=ts.strftime("%d/%m/%Y %H:%M") if isinstance(ts, datetime) else "-",
        )
        ws1.cell(
            row=row, column=2, value=r.get("metadata", {}).get("device_id", "-")[:12]
        )
        ws1.cell(row=row, column=3, value=r.get("temperature"))
        ws1.cell(row=row, column=4, value=r.get("humidity"))
        ws1.cell(row=row, column=5, value=r.get("soil_moisture"))
        ws1.cell(row=row, column=6, value=r.get("light"))
    _auto_width(ws1)

    # Sayfa 2: Cihazlar
    ws2 = wb.create_sheet("Cihazlar")
    headers = ["Cihaz Adi", "Konum", "Durum", "Son Gorulme"]
    for col, header in enumerate(headers, 1):
        ws2.cell(row=1, column=col, value=header)
    _style_header(ws2, 1, len(headers))

    devices = list(db.devices.find({"user_id": user_id}))
    for row, d in enumerate(devices, 2):
        last_seen = d.get("last_seen")
        ws2.cell(row=row, column=1, value=d.get("device_name", "-"))
        ws2.cell(row=row, column=2, value=d.get("location", "-") or "-")
        ws2.cell(row=row, column=3, value=d.get("status", "-"))
        ws2.cell(
            row=row,
            column=4,
            value=(
                last_seen.strftime("%d/%m/%Y %H:%M")
                if isinstance(last_seen, datetime)
                else "-"
            ),
        )
    _auto_width(ws2)

    # Sayfa 3: Ciftlikler
    ws3 = wb.create_sheet("Ciftlikler")
    headers = ["Ciftlik Adi", "Sehir", "Ilce"]
    for col, header in enumerate(headers, 1):
        ws3.cell(row=1, column=col, value=header)
    _style_header(ws3, 1, len(headers))

    farms = list(db.farms.find({"user_id": user_id}))
    for row, f in enumerate(farms, 2):
        ws3.cell(row=row, column=1, value=f.get("name", "-"))
        ws3.cell(row=row, column=2, value=f.get("city", "-"))
        ws3.cell(row=row, column=3, value=f.get("district", "-"))
    _auto_width(ws3)

    # Sayfa 4: Ekim Planlari
    ws4 = wb.create_sheet("Ekim Planlari")
    headers = ["Urun Adi", "Ciftlik", "Durum"]
    for col, header in enumerate(headers, 1):
        ws4.cell(row=1, column=col, value=header)
    _style_header(ws4, 1, len(headers))

    crops = list(db.crops.find({"user_id": user_id}))
    for row, c in enumerate(crops, 2):
        ws4.cell(row=row, column=1, value=c.get("crop_name", "-"))
        ws4.cell(row=row, column=2, value=c.get("farm_name", "-") or "-")
        ws4.cell(row=row, column=3, value=c.get("status", "-"))
    _auto_width(ws4)

    # Sayfa 5: Sulama
    ws5 = wb.create_sheet("Sulama Vanalari")
    headers = ["Vana Adi", "Durum", "Zamanlama"]
    for col, header in enumerate(headers, 1):
        ws5.cell(row=1, column=col, value=header)
    _style_header(ws5, 1, len(headers))

    valves = list(db.irrigation.find({"user_id": user_id}))
    for row, v in enumerate(valves, 2):
        ws5.cell(row=row, column=1, value=v.get("name", "-"))
        ws5.cell(row=row, column=2, value=v.get("status", "-"))
        ws5.cell(row=row, column=3, value=v.get("schedule", "-") or "-")
    _auto_width(ws5)

    buffer = BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    return buffer
