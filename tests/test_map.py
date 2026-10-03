"""Harita (/api/map) uçlarının testleri."""

from conftest import auth_headers
from conftest import register_and_login

from tests.conftest import login_and_token
from tests.conftest import register_device_and_token
from tests.conftest import register_user


def setup_user_with_farm(client):
    token = register_and_login(client)
    headers = auth_headers(token)

    resp = client.post(
        "/api/farms",
        json={
            "name": "Harita Tarlası",
            "city": "Konya",
            "district": "Selçuklu",
            "latitude": 37.8746,
            "longitude": 32.4932,
        },
        headers=headers,
    )
    assert resp.status_code == 201
    farm_id = resp.get_json()["farm_id"]
    return token, headers, farm_id


def test_map_requires_auth(client):
    resp = client.get("/api/map/data")
    assert resp.status_code == 401


def test_map_data_with_farm_and_device(client):
    token, headers, farm_id = setup_user_with_farm(client)

    # Cihazı tarlaya bağla
    device = register_device_and_token(client, token, farm_id=farm_id)

    resp = client.get("/api/map/data", headers=headers)
    assert resp.status_code == 200
    body = resp.get_json()

    assert body["count"] == 2  # 1 tarla + 1 cihaz
    assert len(body["farms"]) == 1
    farm = body["farms"][0]
    assert farm["latitude"] == 37.8746
    assert farm["longitude"] == 32.4932

    # Cihaz koordinatsız ama tarlaya bağlı -> tarla koordinatlarını miras almalı
    assert len(body["devices"]) == 1
    assert body["devices"][0]["latitude"] == 37.8746


def test_map_farm_detail(client):
    token, headers, farm_id = setup_user_with_farm(client)
    register_device_and_token(client, token, farm_id=farm_id)

    resp = client.get(f"/api/map/farms/{farm_id}", headers=headers)
    assert resp.status_code == 200
    body = resp.get_json()

    assert body["farm"]["name"] == "Harita Tarlası"
    assert body["farm"]["city"] == "Konya"
    assert len(body["devices"]) == 1


def test_map_farm_detail_not_found(client):
    token, headers, _ = setup_user_with_farm(client)

    # Geçersiz ID
    resp = client.get("/api/map/farms/gecersiz-id", headers=headers)
    assert resp.status_code == 404

    # Var olmayan ObjectId
    resp = client.get("/api/map/farms/600000000000000000000000", headers=headers)
    assert resp.status_code == 404


def test_map_farm_detail_other_user_rejected(client):
    """Başka kullanıcının tarlasına harita detayı üzerinden erişilememeli."""
    token_a, _, farm_id = setup_user_with_farm(client)

    register_user(client, email="komsu@ciftci.com")
    token_b = login_and_token(client, email="komsu@ciftci.com")

    resp = client.get(f"/api/map/farms/{farm_id}", headers=auth_headers(token_b))
    assert resp.status_code == 404
