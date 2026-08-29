"""Tarla, parsel (field), ekim planı (crop) ve cihaz uçlarının testleri."""
from tests.conftest import register_user, login_and_token, auth_headers, register_device_and_token


def setup_user(client):
    register_user(client)
    token = login_and_token(client)
    return token


def create_farm(client, token, name="Merkez Tarla"):
    resp = client.post("/api/farms", json={"name": name, "city": "Konya", "district": "Selçuklu"}, headers=auth_headers(token))
    assert resp.status_code == 201
    return resp.get_json()["farm_id"]


def test_farm_crud(client):
    token = setup_user(client)
    farm_id = create_farm(client, token)

    # Listele
    resp = client.get("/api/farms", headers=auth_headers(token))
    assert resp.status_code == 200
    assert resp.get_json()["count"] == 1

    # Detay
    resp = client.get(f"/api/farms/{farm_id}", headers=auth_headers(token))
    assert resp.status_code == 200
    assert resp.get_json()["city"] == "Konya"


def test_field_crud(client):
    token = setup_user(client)
    farm_id = create_farm(client, token)

    # Oluştur
    resp = client.post("/api/fields", json={
        "farm_id": farm_id, "name": "Parsel A", "area_hectare": 2.5, "crop_name": "Buğday"
    }, headers=auth_headers(token))
    assert resp.status_code == 201
    field_id = resp.get_json()["field_id"]

    # Liste
    resp = client.get("/api/fields", headers=auth_headers(token))
    assert resp.status_code == 200
    assert resp.get_json()["count"] == 1

    # Güncelle
    resp = client.patch(f"/api/fields/{field_id}", json={"crop_name": "Mısır"}, headers=auth_headers(token))
    assert resp.status_code == 200
    assert resp.get_json()["crop_name"] == "Mısır"

    # Sil
    resp = client.delete(f"/api/fields/{field_id}", headers=auth_headers(token))
    assert resp.status_code == 200
    resp = client.get("/api/fields", headers=auth_headers(token))
    assert resp.get_json()["count"] == 0


def test_field_requires_owned_farm(client):
    token = setup_user(client)

    # Var olmayan tarlaya parsel eklenemez
    resp = client.post("/api/fields", json={"farm_id": "600000000000000000000000", "name": "X"}, headers=auth_headers(token))
    assert resp.status_code == 404


def test_crop_crud(client):
    token = setup_user(client)
    farm_id = create_farm(client, token)

    resp = client.post("/api/crops", json={
        "crop_name": "Ayçiçeği", "farm_id": farm_id, "plant_date": "2026-04-01", "status": "Planlandı"
    }, headers=auth_headers(token))
    assert resp.status_code == 201
    crop_id = resp.get_json()["crop_id"]

    resp = client.get("/api/crops", headers=auth_headers(token))
    assert resp.status_code == 200
    assert resp.get_json()["count"] == 1
    assert resp.get_json()["crops"][0]["crop_name"] == "Ayçiçeği"


def test_crop_requires_name(client):
    token = setup_user(client)
    resp = client.post("/api/crops", json={"farm_id": None}, headers=auth_headers(token))
    assert resp.status_code == 400


def test_device_register_and_list(client):
    token = setup_user(client)
    data = register_device_and_token(client, token)
    assert data["device_id"]
    assert data["device_token"]

    resp = client.get("/api/devices", headers=auth_headers(token))
    assert resp.status_code == 200
    assert resp.get_json()["count"] == 1

    resp = client.get("/api/devices", headers=auth_headers("invalid"))
    assert resp.status_code == 401