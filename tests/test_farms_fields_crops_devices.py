"""Tarla, parsel (field), ekim planı (crop) ve cihaz uçlarının testleri."""

from conftest import auth_headers
from conftest import register_and_login

from tests.conftest import login_and_token
from tests.conftest import register_device_and_token
from tests.conftest import register_user


def setup_user(client):
    token = register_and_login(client)
    return token


def create_farm(client, token, name="Merkez Tarla"):
    resp = client.post(
        "/api/farms",
        json={"name": name, "city": "Konya", "district": "Selçuklu"},
        headers=auth_headers(token),
    )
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


def test_farm_update(client):
    """Tarla güncelleme (PATCH) testi."""
    token = setup_user(client)
    farm_id = create_farm(client, token)

    resp = client.patch(
        f"/api/farms/{farm_id}",
        json={"name": "Yeni Tarla", "city": "Ankara"},
        headers=auth_headers(token),
    )
    assert resp.status_code == 200
    assert resp.get_json()["name"] == "Yeni Tarla"
    assert resp.get_json()["city"] == "Ankara"


def test_farm_delete(client):
    """Tarla silme (DELETE) testi."""
    token = setup_user(client)
    farm_id = create_farm(client, token)

    resp = client.delete(f"/api/farms/{farm_id}", headers=auth_headers(token))
    assert resp.status_code == 200

    # Silindikten sonra listele
    resp = client.get("/api/farms", headers=auth_headers(token))
    assert resp.get_json()["count"] == 0


def test_farm_delete_not_found(client):
    """Var olmayan tarla silme testi."""
    token = setup_user(client)
    resp = client.delete(
        "/api/farms/600000000000000000000000", headers=auth_headers(token)
    )
    assert resp.status_code == 404


def test_field_crud(client):
    token = setup_user(client)
    farm_id = create_farm(client, token)

    # Oluştur
    resp = client.post(
        "/api/fields",
        json={
            "farm_id": farm_id,
            "name": "Parsel A",
            "area_hectare": 2.5,
            "crop_name": "Buğday",
        },
        headers=auth_headers(token),
    )
    assert resp.status_code == 201
    field_id = resp.get_json()["field_id"]

    # Liste
    resp = client.get("/api/fields", headers=auth_headers(token))
    assert resp.status_code == 200
    assert resp.get_json()["count"] == 1

    # Güncelle
    resp = client.patch(
        f"/api/fields/{field_id}",
        json={"crop_name": "Mısır"},
        headers=auth_headers(token),
    )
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
    resp = client.post(
        "/api/fields",
        json={"farm_id": "600000000000000000000000", "name": "X"},
        headers=auth_headers(token),
    )
    assert resp.status_code == 404


def test_crop_crud(client):
    token = setup_user(client)
    farm_id = create_farm(client, token)

    resp = client.post(
        "/api/crops",
        json={
            "crop_name": "Ayçiçeği",
            "farm_id": farm_id,
            "plant_date": "2026-04-01",
            "status": "Planlandı",
        },
        headers=auth_headers(token),
    )
    assert resp.status_code == 201
    crop_id = resp.get_json()["crop_id"]

    resp = client.get("/api/crops", headers=auth_headers(token))
    assert resp.status_code == 200
    assert resp.get_json()["count"] == 1
    assert resp.get_json()["crops"][0]["crop_name"] == "Ayçiçeği"


def test_crop_update(client):
    """Ekim planı güncelleme (PATCH) testi."""
    token = setup_user(client)
    farm_id = create_farm(client, token)

    resp = client.post(
        "/api/crops",
        json={"crop_name": "Ayçiçeği", "farm_id": farm_id},
        headers=auth_headers(token),
    )
    crop_id = resp.get_json()["crop_id"]

    resp = client.patch(
        f"/api/crops/{crop_id}",
        json={"status": "Ekildi", "harvest_date": "2026-08-01"},
        headers=auth_headers(token),
    )
    assert resp.status_code == 200
    assert resp.get_json()["status"] == "Ekildi"
    assert resp.get_json()["harvest_date"] == "2026-08-01"


def test_crop_delete(client):
    """Ekim planı silme (DELETE) testi."""
    token = setup_user(client)
    farm_id = create_farm(client, token)

    resp = client.post(
        "/api/crops",
        json={"crop_name": "Ayçiçeği", "farm_id": farm_id},
        headers=auth_headers(token),
    )
    crop_id = resp.get_json()["crop_id"]

    resp = client.delete(f"/api/crops/{crop_id}", headers=auth_headers(token))
    assert resp.status_code == 200

    resp = client.get("/api/crops", headers=auth_headers(token))
    assert resp.get_json()["count"] == 0


def test_crop_requires_name(client):
    token = setup_user(client)
    resp = client.post(
        "/api/crops", json={"farm_id": None}, headers=auth_headers(token)
    )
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


def test_device_get_detail(client):
    """Cihaz detay (GET /api/devices/<id>) testi."""
    token = setup_user(client)
    data = register_device_and_token(client, token)
    device_id = data["device_id"]

    resp = client.get(f"/api/devices/{device_id}", headers=auth_headers(token))
    assert resp.status_code == 200
    assert resp.get_json()["device_name"] == "Test Sensör"


def test_device_update(client):
    """Cihaz güncelleme (PATCH) testi."""
    token = setup_user(client)
    data = register_device_and_token(client, token)
    device_id = data["device_id"]

    resp = client.patch(
        f"/api/devices/{device_id}",
        json={"device_name": "Yeni Sensör", "status": "online"},
        headers=auth_headers(token),
    )
    assert resp.status_code == 200
    assert resp.get_json()["device_name"] == "Yeni Sensör"
    assert resp.get_json()["status"] == "online"


def test_device_delete(client):
    """Cihaz silme (DELETE) testi."""
    token = setup_user(client)
    data = register_device_and_token(client, token)
    device_id = data["device_id"]

    resp = client.delete(f"/api/devices/{device_id}", headers=auth_headers(token))
    assert resp.status_code == 200

    resp = client.get("/api/devices", headers=auth_headers(token))
    assert resp.get_json()["count"] == 0


def test_device_delete_not_found(client):
    """Var olmayan cihaz silme testi."""
    token = setup_user(client)
    resp = client.delete(
        "/api/devices/600000000000000000000000", headers=auth_headers(token)
    )
    assert resp.status_code == 404


def test_device_cannot_modify_other_user(client):
    """Başka kullanıcının cihazını değiştirememe testi."""
    token1 = setup_user(client)
    data = register_device_and_token(client, token1)
    device_id = data["device_id"]

    # İkinci kullanıcı
    register_user(client, email="other@test.com")
    token2 = login_and_token(client, email="other@test.com")

    resp = client.patch(
        f"/api/devices/{device_id}",
        json={"device_name": "Hack"},
        headers=auth_headers(token2),
    )
    assert resp.status_code == 404

    resp = client.delete(f"/api/devices/{device_id}", headers=auth_headers(token2))
    assert resp.status_code == 404
