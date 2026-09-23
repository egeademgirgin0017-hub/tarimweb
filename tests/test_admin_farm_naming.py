"""Admin tarla ekleme + kullanıcının isim vererek sahiplenmesi testleri.

Akış:
1. Admin panelinden tarla eklenir (isim verilebilir veya havuza bırakılır)
   → POST /api/admin/farms
2. Kullanıcı dashboard'da havuzdaki tarlaları görür → GET /api/farms (user_id None olanlar dahil)
3. Kullanıcı isim vererek tarlayı sahiplenir → PATCH /api/farms/<id> {name}
4. Başka kullanıcı sahiplenilmiş tarlaya erişemez
"""

from tests.conftest import auth_headers
from tests.conftest import login_and_token
from tests.conftest import register_user

ADMIN_EMAIL = "admin@test.com"
ADMIN_PASSWORD = "admin1234"


def _admin_token(client):
    register_user(client, email=ADMIN_EMAIL)
    from app.database import db

    db.users.update_one({"email": ADMIN_EMAIL}, {"$set": {"role": "admin"}})
    return login_and_token(client, email=ADMIN_EMAIL, password="12345678")


def _user_token(client, email="ciftci@test.com"):
    register_user(client, email=email)
    return login_and_token(client, email=email, password="12345678")


def test_admin_create_farm_with_name(client):
    """Admin isimli tarla ekler → tarla doğrudan kendine atanmış görünür."""
    admin = _admin_token(client)
    h = auth_headers(admin)

    resp = client.post(
        "/api/admin/farms",
        json={"name": "Kuzey Tarla", "city": "Konya", "district": "Selçuklu"},
        headers=h,
    )
    assert resp.status_code == 201
    body = resp.get_json()
    assert body["farm_id"]
    assert body["name"] == "Kuzey Tarla"

    # Admin farm listesinde görünsün
    lst = client.get("/api/admin/farms", headers=h)
    assert lst.status_code == 200
    farms = lst.get_json()["farms"]
    assert any(f["name"] == "Kuzey Tarla" and f["city"] == "Konya" for f in farms)


def test_admin_create_farm_requires_city(client):
    """İl verilmeden tarla eklenemez."""
    admin = _admin_token(client)
    resp = client.post(
        "/api/admin/farms", json={"name": "X"}, headers=auth_headers(admin)
    )
    assert resp.status_code == 400


def test_admin_create_farm_requires_admin(client):
    """Normal kullanıcı admin farm endpoint'lerine erişemez."""
    user = _user_token(client, email="normal@test.com")
    resp = client.post(
        "/api/admin/farms",
        json={"name": "H", "city": "Konya"},
        headers=auth_headers(user),
    )
    assert resp.status_code == 403
    resp2 = client.get("/api/admin/farms", headers=auth_headers(user))
    assert resp2.status_code == 403


def test_admin_create_farm_in_pool_and_user_claims_by_naming(client):
    """Admin isimsiz tarla ekler (havuz) → kullanıcı isim vererek sahiplenir."""
    admin = _admin_token(client)
    user = _user_token(client, email="ciftci2@test.com")

    # Admin havuza tarla ekler (isim yok)
    resp = client.post(
        "/api/admin/farms",
        json={"city": "Konya", "district": "Karatay"},
        headers=auth_headers(admin),
    )
    assert resp.status_code == 201
    farm_id = resp.get_json()["farm_id"]

    # Kullanıcı tarlayı listede görür (havuzdaki)
    lst = client.get("/api/farms", headers=auth_headers(user))
    assert lst.status_code == 200
    farms = lst.get_json()["farms"]
    mine = [f for f in farms if f["_id"] == farm_id]
    assert len(mine) == 1
    assert mine[0]["owned"] is False

    # Kullanıcı isim vererek sahiplenir
    patch = client.patch(
        f"/api/farms/{farm_id}",
        json={"name": "Benim Tarlam"},
        headers=auth_headers(user),
    )
    assert patch.status_code == 200
    patched = patch.get_json()
    assert patched["name"] == "Benim Tarlam"
    assert patched["owned"] is True

    # Artık sahipli — başka kullanıcı güncelleyemez
    other = _user_token(client, email="diger@test.com")
    patch2 = client.patch(
        f"/api/farms/{farm_id}", json={"name": "Çalma"}, headers=auth_headers(other)
    )
    assert patch2.status_code == 404

    # Admin listesinde sahibi görünsün
    lst2 = client.get("/api/admin/farms", headers=auth_headers(admin))
    farms2 = lst2.get_json()["farms"]
    target = [f for f in farms2 if f["_id"] == farm_id][0]
    assert target["user_id"] is not None
    assert target["owner_name"]


def test_pool_farm_naming_requires_name(client):
    """Havuzdaki tarlaya boş isim verilemez."""
    admin = _admin_token(client)
    user = _user_token(client, email="ciftci3@test.com")

    resp = client.post(
        "/api/admin/farms", json={"city": "Konya"}, headers=auth_headers(admin)
    )
    farm_id = resp.get_json()["farm_id"]

    patch = client.patch(f"/api/farms/{farm_id}", json={}, headers=auth_headers(user))
    assert patch.status_code == 400

    patch2 = client.patch(
        f"/api/farms/{farm_id}", json={"name": "   "}, headers=auth_headers(user)
    )
    assert patch2.status_code == 400


def test_admin_farm_with_device_binds_device(client):
    """Admin cihazlı tarla ekler → cihaz tarlaya bağlanır."""
    admin = _admin_token(client)
    h = auth_headers(admin)

    # Cihaz kaydet
    dev = client.post(
        "/api/admin/devices/register",
        json={
            "device_id": "ESP-FARM-TEST-1",
            "device_name": "Test Sensör",
            "city": "Konya",
            "district": "Meram",
        },
        headers=h,
    )
    assert dev.status_code == 201
    device_db_id = dev.get_json()["device_id"]

    # Cihazlı tarla ekle
    resp = client.post(
        "/api/admin/farms",
        json={
            "name": "Cihazlı Tarla",
            "city": "Konya",
            "device_id": device_db_id,
        },
        headers=h,
    )
    assert resp.status_code == 201
    farm_id = resp.get_json()["farm_id"]

    # Tarla cihazın ilçesini aldı
    lst = client.get("/api/admin/farms", headers=h)
    target = [f for f in lst.get_json()["farms"] if f["_id"] == farm_id][0]
    assert target["device_name"] == "Test Sensör"

    # Cihaz tekrar başka tarlaya bağlanamaz
    resp2 = client.post(
        "/api/admin/farms",
        json={
            "name": "İkinci Tarla",
            "city": "Konya",
            "device_id": device_db_id,
        },
        headers=h,
    )
    assert resp2.status_code == 409


def test_admin_delete_farm_unbinds_device(client):
    """Admin tarlayı silince bağlı cihazın bağlantısı kaldırılır."""
    admin = _admin_token(client)
    h = auth_headers(admin)

    dev = client.post(
        "/api/admin/devices/register",
        json={
            "device_id": "ESP-DEL-1",
            "device_name": "Del Sensör",
            "city": "Konya",
        },
        headers=h,
    )
    device_db_id = dev.get_json()["device_id"]

    resp = client.post(
        "/api/admin/farms",
        json={
            "name": "Silinecek",
            "city": "Konya",
            "device_id": device_db_id,
        },
        headers=h,
    )
    farm_id = resp.get_json()["farm_id"]

    d = client.delete(f"/api/admin/farms/{farm_id}", headers=h)
    assert d.status_code == 200

    # Cihaz tekrar bağlanabilir olmalı (farm_id boşaldı)
    resp2 = client.post(
        "/api/admin/farms",
        json={
            "name": "Yeni Tarla",
            "city": "Konya",
            "device_id": device_db_id,
        },
        headers=h,
    )
    assert resp2.status_code == 201


def test_admin_delete_farm_requires_admin(client):
    """Normal kullanıcı tarla silemez (admin endpoint)."""
    user = _user_token(client, email="ciftci4@test.com")
    resp = client.delete(
        "/api/admin/farms/600000000000000000000000", headers=auth_headers(user)
    )
    assert resp.status_code == 403
