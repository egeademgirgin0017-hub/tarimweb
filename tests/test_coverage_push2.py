"""Kapsam bosluklari: tarla uclarinin hata yollari ve stats ucu."""

from bson import ObjectId

from app.farms.routes import _norm_name
from tests.conftest import auth_headers
from tests.conftest import register_and_login


def _create_farm(client, token, **extra):
    payload = {"name": "Merkez Tarla", "city": "Konya"}
    payload.update(extra)
    return client.post("/api/farms", json=payload, headers=auth_headers(token))


def test_norm_name_empty_returns_empty_string():
    assert _norm_name("") == ""
    assert _norm_name(None) == ""
    assert _norm_name("Selçuklu") == "selcuklu"


def test_farm_create_rejects_bad_coordinates(client):
    token = register_and_login(client)
    resp = _create_farm(client, token, latitude="abc")
    assert resp.status_code == 400
    assert "sayısal" in resp.get_json()["error"]

    resp = _create_farm(client, token, longitude=181)
    assert resp.status_code == 400
    assert "longitude" in resp.get_json()["error"]


def test_farm_create_rejects_unknown_device(client):
    token = register_and_login(client)
    assert _create_farm(client, token, device_id="gecersiz").status_code == 404
    assert _create_farm(client, token, device_id=str(ObjectId())).status_code == 404


def test_farm_create_geocodes_city_and_district(client, mongodb):
    token = register_and_login(client)
    mongodb.sehirler.insert_one(
        {
            "name": "Konya",
            "latitude": 37.87,
            "longitude": 32.48,
            "ilceler": [{"name": "Selçuklu", "latitude": 37.9, "longitude": 32.5}],
        }
    )
    resp = _create_farm(client, token, district="Selcuklu")
    assert resp.status_code == 201
    farm = mongodb.farms.find_one({"_id": ObjectId(resp.get_json()["farm_id"])})
    assert farm["latitude"] == 37.9
    assert farm["longitude"] == 32.5


def test_farm_list_tolerates_bad_page_param(client):
    token = register_and_login(client)
    resp = client.get("/api/farms?page=abc&limit=abc", headers=auth_headers(token))
    assert resp.status_code == 200
    assert resp.get_json()["page"] == 1


def test_farm_detail_and_update_and_delete_error_paths(client):
    token = register_and_login(client)
    headers = auth_headers(token)
    missing = str(ObjectId())

    assert client.get("/api/farms/gecersiz", headers=headers).status_code == 404
    assert client.get(f"/api/farms/{missing}", headers=headers).status_code == 404
    assert (
        client.patch("/api/farms/gecersiz", json={}, headers=headers).status_code == 404
    )
    assert (
        client.patch(f"/api/farms/{missing}", json={}, headers=headers).status_code
        == 404
    )
    assert client.delete("/api/farms/gecersiz", headers=headers).status_code == 404


def test_farm_update_city_district_and_coordinates(client):
    token = register_and_login(client)
    headers = auth_headers(token)
    farm_id = _create_farm(client, token).get_json()["farm_id"]

    resp = client.patch(
        f"/api/farms/{farm_id}",
        json={"district": "Selcuklu", "latitude": "37.5", "longitude": "abc"},
        headers=headers,
    )
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["district"] == "Selcuklu"
    assert body["latitude"] == 37.5
    assert body["longitude"] is None


def test_farm_stats_endpoint(client, mongodb):
    token = register_and_login(client)
    headers = auth_headers(token)
    farm_id = _create_farm(client, token).get_json()["farm_id"]

    mongodb.devices.insert_one(
        {
            "_id": ObjectId(),
            "farm_id": farm_id,
            "user_id": mongodb.farms.find_one({"_id": ObjectId(farm_id)})["user_id"],
            "device_name": "ESP-1",
            "status": "active",
        }
    )

    assert client.get("/api/farms/gecersiz/stats", headers=headers).status_code == 404
    assert (
        client.get(f"/api/farms/{ObjectId()}/stats", headers=headers).status_code == 404
    )

    resp = client.get(f"/api/farms/{farm_id}/stats", headers=headers)
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["farm_id"] == farm_id
    assert body["device_count"] == 1
    assert body["devices"][0]["name"] == "ESP-1"
    assert body["total_readings"] == 0
    assert body["valve_count"] == 0
