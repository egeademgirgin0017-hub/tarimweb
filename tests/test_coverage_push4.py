"""Kapsam bosluklari: ekim plani (crops) ve veri disa aktarma (export) uclari."""

from datetime import datetime

from bson import ObjectId

from tests.conftest import auth_headers
from tests.conftest import register_and_login


def _create_crop(client, token, **extra):
    payload = {"crop_name": "Domates"}
    payload.update(extra)
    return client.post("/api/crops", json=payload, headers=auth_headers(token))


def _create_farm(client, token, name="Merkez"):
    resp = client.post("/api/farms", json={"name": name}, headers=auth_headers(token))
    return resp.get_json()["farm_id"]


def test_crop_validation_and_not_found_paths(client):
    token = register_and_login(client)
    headers = auth_headers(token)
    missing = str(ObjectId())

    assert _create_crop(client, token, crop_name="").status_code == 400
    assert _create_crop(client, token, farm_id="gecersiz").status_code == 404

    assert client.get("/api/crops/gecersiz", headers=headers).status_code == 404
    assert client.get(f"/api/crops/{missing}", headers=headers).status_code == 404
    assert (
        client.patch("/api/crops/gecersiz", json={}, headers=headers).status_code == 404
    )
    assert (
        client.patch(f"/api/crops/{missing}", json={}, headers=headers).status_code
        == 404
    )
    assert client.delete("/api/crops/gecersiz", headers=headers).status_code == 404
    assert client.delete(f"/api/crops/{missing}", headers=headers).status_code == 404
    assert client.get("/api/crops?farm_id=gecersiz", headers=headers).status_code == 404


def test_crop_create_list_update_roundtrip(client):
    token = register_and_login(client)
    headers = auth_headers(token)
    farm_id = _create_farm(client, token)

    created = _create_crop(client, token, farm_id=farm_id)
    assert created.status_code == 201
    crop_id = created.get_json()["crop_id"]

    listed = client.get(f"/api/crops?farm_id={farm_id}", headers=headers)
    assert listed.get_json()["count"] == 1
    assert client.get(f"/api/crops/{crop_id}", headers=headers).status_code == 200

    resp = client.patch(
        f"/api/crops/{crop_id}",
        json={
            "crop_name": "Biber",
            "plant_date": "2026-05-01",
            "harvest_date": "2026-08-01",
            "status": "Büyüyor",
            "farm_id": None,
        },
        headers=headers,
    )
    body = resp.get_json()
    assert body["crop_name"] == "Biber"
    assert body["farm_id"] is None
    assert body["farm_name"] is None

    resp = client.patch(
        f"/api/crops/{crop_id}", json={"farm_id": farm_id}, headers=headers
    )
    assert resp.get_json()["farm_name"] == "Merkez"

    resp = client.patch(
        f"/api/crops/{crop_id}", json={"farm_id": str(ObjectId())}, headers=headers
    )
    assert resp.status_code == 404

    assert client.delete(f"/api/crops/{crop_id}", headers=headers).status_code == 200


def test_crop_products_and_advice(client, mongodb):
    token = register_and_login(client)
    headers = auth_headers(token)

    products = client.get("/api/crops/products", headers=headers)
    assert products.status_code == 200
    assert products.get_json()["count"] > 0

    assert client.get("/api/crops/advice", headers=headers).status_code == 400
    assert (
        client.get("/api/crops/advice?product=Domates", headers=headers).status_code
        == 200
    )
    bad = client.get(
        "/api/crops/advice?product=Domates&device_id=gecersiz", headers=headers
    )
    assert bad.status_code == 404

    user_id = str(mongodb.users.find_one()["_id"])
    device_oid = mongodb.devices.insert_one(
        {
            "user_id": user_id,
            "device_id": "ESP-1",
            "status": "active",
            "last_soil_moisture": 22.0,
            "last_temperature": 31.0,
        }
    ).inserted_id

    ok = client.get(
        f"/api/crops/advice?product=Domates&device_id={device_oid}", headers=headers
    )
    assert ok.status_code == 200

    mongodb.sensor_readings.insert_one(
        {
            "metadata": {"device_id": str(device_oid), "user_id": user_id},
            "timestamp": datetime(2026, 5, 1),
            "soil_moisture": 18.0,
            "temperature": 33.0,
            "humidity": 40.0,
        }
    )
    with_reading = client.get(
        f"/api/crops/advice?product=Domates&device_id={device_oid}", headers=headers
    )
    assert with_reading.status_code == 200


def test_export_data_all_types(client, mongodb):
    token = register_and_login(client)
    headers = auth_headers(token)
    user_id = str(mongodb.users.find_one()["_id"])

    mongodb.crops.insert_one(
        {
            "user_id": user_id,
            "crop_name": "Domates",
            "plant_date": datetime(2026, 5, 1),
            "harvest_date": datetime(2026, 8, 1),
            "created_at": datetime(2026, 5, 1),
            "status": "Planlandı",
        }
    )
    mongodb.farms.insert_one(
        {"user_id": user_id, "name": "Tarla", "created_at": datetime(2026, 1, 1)}
    )
    mongodb.irrigation.insert_one(
        {
            "user_id": user_id,
            "name": "Vana",
            "status": "ok",
            "last_run": datetime(2026, 1, 1),
            "created_at": datetime(2026, 1, 1),
        }
    )
    mongodb.sensor_readings.insert_one(
        {
            "metadata": {"user_id": user_id, "device_id": "d1"},
            "timestamp": datetime(2026, 1, 1),
            "soil_moisture": 20.0,
            "temperature": 25.0,
        }
    )

    for data_type in ("crops", "farms", "irrigation", "sensors"):
        csv = client.get(
            f"/api/export/data?type={data_type}&format=csv", headers=headers
        )
        assert csv.status_code == 200, data_type
        assert csv.mimetype == "text/csv"

        js = client.get(
            f"/api/export/data?type={data_type}&format=json", headers=headers
        )
        assert js.status_code == 200, data_type
        assert js.mimetype == "application/json"

    assert client.get("/api/export/data?type=bogus", headers=headers).status_code == 400
    assert client.get("/api/export/data?format=xml", headers=headers).status_code == 400
