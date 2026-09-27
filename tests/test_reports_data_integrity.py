"""Rapor uçları gerçek şemayı okuyor mu? (9.20 / P0-8)

4 uç da `owner_id: ObjectId(...)` arıyordu; yazıcılar `user_id` (str)
sakladığı için hepsi kalıcı olarak boş / "Çiftlik bulunamadı" dönüyordu.
"""

from datetime import UTC
from datetime import datetime

import pytest


@pytest.fixture()
def seeded(client, mongodb):
    """Raporların okuyacağı gerçek şemayla doldurur (user_id str, farm_id str)."""
    email = f"rapor-{datetime.now().strftime('%H%M%S%f')}@ciftci.com"
    client.post(
        "/api/users/register",
        json={
            "name": "Rapor Çiftçi",
            "email": email,
            "password": "12345678",
            "city": "Konya",
        },
    )
    token = client.post(
        "/api/authentication/login", json={"email": email, "password": "12345678"}
    ).get_json()["token"]
    uid = str(mongodb.users.find_one({"email": email})["_id"])
    now = datetime.now(UTC).replace(tzinfo=None)

    farm_id = str(
        mongodb.farms.insert_one(
            {
                "user_id": uid,
                "name": "Rapor Çiftliği",
                "city": "Konya",
                "district": "Selçuklu",
                "latitude": 37.87,
                "longitude": 32.49,
                "created_at": now,
            }
        ).inserted_id
    )
    mongodb.fields.insert_one(
        {
            "user_id": uid,
            "farm_id": farm_id,
            "farm_name": "Rapor Çiftliği",
            "name": "Kuzey Tarla",
            "area_hectare": 12.5,
            "crop_name": "Buğday",
            "created_at": now,
        }
    )
    mongodb.devices.insert_one(
        {
            "user_id": uid,
            "device_id": "RAPOR-1",
            "device_name": "Kuyu Sensörü",
            "status": "active",
            "farm_id": farm_id,
            "field_id": None,
            "created_at": now,
        }
    )
    mongodb.crops.insert_one(
        {
            "user_id": uid,
            "farm_id": farm_id,
            "farm_name": "Rapor Çiftliği",
            "crop_name": "Buğday",
            "plant_date": "2026-04-01",
            "harvest_date": "2026-08-15",
            "status": "Planlandı",
            "created_at": now,
        }
    )
    mongodb.irrigation.insert_one(
        {
            "user_id": uid,
            "farm_id": farm_id,
            "name": "Vana 1",
            "farm_name": "Rapor Çiftliği",
            "schedule": "06:00",
            "status": "aktif",
            "created_at": now,
        }
    )
    mongodb.sensor_readings.insert_one(
        {
            "timestamp": now,
            "metadata": {"device_id": "RAPOR-1", "user_id": uid},
            "temperature": 24.0,
            "humidity": 45.0,
            "soil_moisture": 51.0,
            "light": 420.0,
        }
    )
    return {"Authorization": f"Bearer {token}", "farm_id": farm_id, "uid": uid}


class TestReportsFindRealData:
    def test_weekly_pdf_generates(self, client, seeded):
        resp = client.get("/api/reports/weekly", headers=seeded)
        assert resp.status_code == 200
        assert resp.mimetype == "application/pdf"
        assert resp.data.startswith(b"%PDF"), "geçerli PDF bekleniyordu"

    def test_monthly_pdf_generates(self, client, seeded):
        resp = client.get("/api/reports/monthly", headers=seeded)
        assert resp.status_code == 200
        assert resp.data.startswith(b"%PDF")

    def test_farm_summary_counts_records(self, client, seeded):
        """Eski kod hep 404 döndü: `owner_id: ObjectId(...)` eşleşmiyordu."""
        resp = client.get(
            f"/api/reports/farm-summary?farm_id={seeded['farm_id']}", headers=seeded
        )
        assert resp.status_code == 200
        body = resp.get_json()
        assert body["farm"]["name"] == "Rapor Çiftliği"
        assert body["summary"]["field_count"] == 1
        assert body["summary"]["device_count"] == 1
        assert body["summary"]["crop_count"] == 1
        assert body["summary"]["active_irrigation_count"] == 1
        assert body["fields"][0]["name"] == "Kuzey Tarla"
        assert body["devices"][0]["name"] == "Kuyu Sensörü"
        assert body["crops"][0]["type"] == "Buğday"

    def test_crop_yield_groups_by_crop_name(self, client, seeded):
        resp = client.get("/api/reports/crop-yield", headers=seeded)
        assert resp.status_code == 200
        assert resp.get_json()["crop_summary"] == [{"_id": "Buğday", "count": 1}]

    def test_invalid_farm_id_is_400_not_500(self, client, seeded):
        """ObjectId('abc') InvalidId fırlatıp 500 döndürüyordu."""
        resp = client.get("/api/reports/farm-summary?farm_id=abc", headers=seeded)
        assert resp.status_code == 400
        assert resp.get_json()["error"] == "Geçersiz farm_id"

    def test_other_users_farm_is_404(self, client, seeded, mongodb):
        """Çiftlik başkasına aitse 404 — sahiplik sızıntısı olmamalı."""
        other_uid = str(
            mongodb.users.insert_one(
                {
                    "name": "Başkası",
                    "email": f"baskasi-{datetime.now().strftime('%H%M%S%f')}@x.com",
                    "password_hash": "x",
                }
            ).inserted_id
        )
        other_farm_id = str(
            mongodb.farms.insert_one(
                {"user_id": other_uid, "name": "Başkasının Çiftliği", "city": "Ankara"}
            ).inserted_id
        )
        resp = client.get(
            f"/api/reports/farm-summary?farm_id={other_farm_id}", headers=seeded
        )
        assert resp.status_code == 404
        assert resp.get_json()["error"] == "Çiftlik bulunamadı"
