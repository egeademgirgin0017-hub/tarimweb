"""Excel export uçları gerçek şemayı okuyor mu? (9.20 / P0-8)

Önceki testler yalnız PK magic byte'a bakıyordu; tamamen boş sayfa
"başarılı" sayılıyordu. Burada her sayfa için **dolu satır** şartı var.
"""

import io
from datetime import UTC
from datetime import datetime
from datetime import timedelta

import pytest
from openpyxl import load_workbook

from app.excel_export.routes import SHEETS


def _rows(resp):
    """XLSX gövdesini sayfa adı -> satır listesi olarak aç."""
    wb = load_workbook(io.BytesIO(resp.data))
    return {name: list(wb[name].iter_rows(values_only=True)) for name in wb.sheetnames}


def _data_row_from(pages, sheet):
    """Başlık satırı hariç ilk veri satırı — yoksa test düşer."""
    rows = pages[sheet]
    assert len(rows) >= 2, f"{sheet} sayfası boş: yalnız başlık var ({rows})"
    return rows[1]


def _data_row(resp, sheet):
    return _data_row_from(_rows(resp), sheet)


@pytest.fixture()
def seeded(client, mongodb):
    """Gerçek API yazıcılarının ürettiği alanlarla dolu bir kullanıcı kurar.

    Alan adları bilerek üretim yazıcılarından alındı:
      farms.user_id, devices.device_name, crops.crop_name/plant_date
    Eski export kodu `owner_id`/`name`/`planting_date` arıyordu.
    """
    email = f"excel-{datetime.now().strftime('%H%M%S%f')}@ciftci.com"
    client.post(
        "/api/users/register",
        json={
            "name": "Excel Çiftçi",
            "email": email,
            "password": "12345678",
            "city": "Konya",
        },
    )
    token = client.post(
        "/api/authentication/login", json={"email": email, "password": "12345678"}
    ).get_json()["token"]
    uid = str(mongodb.users.find_one({"email": email})["_id"])

    farm_id = mongodb.farms.insert_one(
        {
            "user_id": uid,
            "name": "Sentinel Tarla",
            "city": "Konya",
            "district": "Meram",
            "latitude": 37.87,
            "longitude": 32.49,
            "created_at": datetime.now(UTC).replace(tzinfo=None),
        }
    ).inserted_id
    mongodb.devices.insert_one(
        {
            "user_id": uid,
            "device_id": "SENTINEL-1",
            "device_name": "Kuyu Sensörü",
            "location": "Meram",
            "status": "active",
            "last_seen": datetime.now(UTC).replace(tzinfo=None),
            "farm_id": str(farm_id),
            "created_at": datetime.now(UTC).replace(tzinfo=None),
        }
    )
    mongodb.crops.insert_one(
        {
            "user_id": uid,
            "farm_id": str(farm_id),
            "crop_name": "Buğday",
            "plant_date": "2026-04-01",
            "harvest_date": "2026-08-15",
            "status": "Planlandı",
            "created_at": datetime.now(UTC).replace(tzinfo=None),
        }
    )
    mongodb.irrigation.insert_one(
        {
            "user_id": uid,
            "farm_id": str(farm_id),
            "name": "Vana 1",
            "farm_name": "Sentinel Tarla",
            "schedule": "06:00",
            "status": "kapalı",
            "last_run": None,
            "created_at": datetime.now(UTC).replace(tzinfo=None),
        }
    )
    mongodb.sensor_readings.insert_one(
        {
            "timestamp": datetime.now(UTC).replace(tzinfo=None) - timedelta(hours=1),
            "metadata": {"device_id": "SENTINEL-1", "user_id": uid},
            "temperature": 21.5,
            "humidity": 40.0,
            "soil_moisture": 42.0,
            "light": 300.0,
        }
    )
    return {"Authorization": f"Bearer {token}"}


class TestExcelSheetsAreNotEmpty:
    """P0-8 regresyon kilidi: `owner_id`/`sensor_data` ölü şemasına dönülmesin."""

    def test_all_workbook_has_populated_sheets(self, client, seeded):
        resp = client.get("/api/excel/all", headers=seeded)
        assert resp.status_code == 200
        pages = _rows(resp)
        assert len(pages) == 5, f"5 sayfa bekleniyordu: {list(pages)}"
        for sheet, rows in pages.items():
            assert len(rows) >= 2, f"{sheet} boş döndü: {rows}"
        # 9.52: sayfa sayısı ve "dolu" kontrolleri geçse bile içerik
        # çöpü (None/boş satır) olabilirdi. Her sayfada en az bir gerçek
        # değerli hücre bulunduğunu kanıtlıyoruz.
        for sheet, rows in pages.items():
            dolu_hucre = sum(
                1
                for row in rows[1:]
                for hucre in row
                if hucre is not None and str(hucre).strip() != ""
            )
            assert (
                dolu_hucre >= 1
            ), f"{sheet} sayfasında dolu hücre yok — yalnız başlık/None var: {rows[:2]}"

    def test_sensor_sheet_reads_wide_schema(self, client, seeded):
        row = _data_row(client.get("/api/excel/sensors", headers=seeded), "Sensor")
        assert row[1] == "SENTINEL-1"
        assert row[2] == 21.5, "temperature okunmalı"
        assert row[4] == 42.0, "soil_moisture okunmalı"
        assert "Soil Moisture" in SHEETS["sensors"][1]

    def test_farms_sheet_reads_real_fields(self, client, seeded):
        row = _data_row(client.get("/api/excel/farms", headers=seeded), "Farms")
        assert row[0] == "Sentinel Tarla"
        assert row[1] == "Konya"
        assert row[2] == "Meram"

    def test_devices_sheet_reads_device_name(self, client, seeded):
        row = _data_row(client.get("/api/excel/devices", headers=seeded), "Devices")
        assert row[0] == "SENTINEL-1"
        assert row[1] == "Kuyu Sensörü", "device_name okunmalı (name değil)"

    def test_irrigation_sheet_reads_irrigation_collection(self, client, seeded):
        row = _data_row(
            client.get("/api/excel/irrigation", headers=seeded), "Irrigation"
        )
        assert row[0] == "Vana 1"
        assert row[1] == "Sentinel Tarla"
        assert row[2] == "06:00"

    def test_crops_sheet_reads_crop_name(self, client, seeded):
        """Crops yalnız /all içinde bir sayfa."""
        pages = _rows(client.get("/api/excel/all", headers=seeded))
        row = _data_row_from(pages, "Crops")
        assert row[0] == "Buğday"
        assert row[2] == "2026-04-01", "plant_date okunmalı (planting_date değil)"

    def test_headers_match_row_width(self, client, seeded):
        """Başlık sayısı veri satırı genişliğiyle uyuşmalı (yanlış alan eşlemesi yakalar)."""
        pages = _rows(client.get("/api/excel/all", headers=seeded))
        for title, (_, headers) in ((v[0], v) for v in SHEETS.values()):
            rows = pages[title]
            assert len(rows[0]) == len(
                headers
            ), f"{title} başlık/veri genişliği uyuşmuyor"
            if len(rows) > 1:
                assert len(rows[1]) == len(headers), f"{title} satırı başlıktan farklı"

    def test_other_user_sees_nothing(self, client, seeded):
        """Sahiplik filtresi çalışıyor: başkasının verisi sızmamalı."""
        email = f"yabanci-{datetime.now().strftime('%H%M%S%f')}@ciftci.com"
        client.post(
            "/api/users/register",
            json={
                "name": "Yabancı",
                "email": email,
                "password": "12345678",
                "city": "Ankara",
            },
        )
        token = client.post(
            "/api/authentication/login", json={"email": email, "password": "12345678"}
        ).get_json()["token"]

        headers = {"Authorization": f"Bearer {token}"}
        pages = _rows(client.get("/api/excel/all", headers=headers))
        for sheet, rows in pages.items():
            assert len(rows) == 1, f"{sheet} başkasının verisini sızdırdı: {rows}"
