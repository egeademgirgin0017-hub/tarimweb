"""Dashboard'da il/ilçe yerine ESP cihazı seçilerek tarla kurulması testleri.

Akış:
1. Admin panelden cihaz il/ilçe bilgisiyle kaydedilir  → POST /api/admin/devices/register
2. Kullanıcı dashboard'da cihazı görür (atanmamış yetkili cihazlar dahil)
   → GET /api/devices
3. Kullanıcı cihazı seçip tarla adı verir            → POST /api/farms {name, device_id}
4. Tarla, cihazın il/ilçe/konum bilgilerini alır, cihaz tarlaya ve kullanıcıya bağlanır
"""

from bson import ObjectId

from tests.conftest import auth_headers
from tests.conftest import login_and_token
from tests.conftest import register_user

ADMIN_EMAIL = "admin@test.com"
ADMIN_PASSWORD = "admin1234"


def _admin_token(client):
    """Admin test kullanıcısı kur ve token döndür (her testte taze)."""
    register_user(client, email=ADMIN_EMAIL)
    # Admin rolünü doğrudan DB'den ata (kayıt normalde user rolü verir)
    from app.database import db

    db.users.update_one({"email": ADMIN_EMAIL}, {"$set": {"role": "admin"}})
    return login_and_token(client, email=ADMIN_EMAIL, password="12345678")


def _user_token(client, email="ciftci@test.com"):
    register_user(client, email=email)
    return login_and_token(client, email=email, password="12345678")


def _register_device(client, token, **kwargs):
    payload = {
        "device_name": "Tarla A Sensörü",
        "device_id": "ESP32-UNIQUE-1234",
        "device_type": "esp32",
        "city": "Konya",
        "district": "Selçuklu",
        **kwargs,
    }
    resp = client.post(
        "/api/admin/devices/register", json=payload, headers=auth_headers(token)
    )
    return resp


def test_admin_registers_device_with_city_district(client):
    """Admin il/ilçe bilgisiyle cihaz kaydedebilmeli."""
    admin_token = _admin_token(client)
    resp = _register_device(client, admin_token)
    assert resp.status_code == 201
    data = resp.get_json()
    assert data["message"] == "Cihaz kaydedildi"

    # Admin cihaz listesinde il/ilçe görünür
    resp = client.get("/api/admin/devices", headers=auth_headers(admin_token))
    assert resp.status_code == 200
    devices = resp.get_json()["devices"]
    assert len(devices) == 1
    assert devices[0]["city"] == "Konya"
    assert devices[0]["district"] == "Selçuklu"
    assert devices[0]["location"] == "Konya, Selçuklu"


def test_user_sees_unassigned_device(client):
    """Kullanıcı, admin'in eklediği henüz atanmamış yetkili cihazı dashboard'da görebilmeli."""
    admin_token = _admin_token(client)
    _register_device(client, admin_token)

    user_token = _user_token(client)
    resp = client.get("/api/devices", headers=auth_headers(user_token))
    assert resp.status_code == 200
    devices = resp.get_json()["devices"]
    assert len(devices) == 1
    assert devices[0]["device_name"] == "Tarla A Sensörü"
    assert devices[0]["city"] == "Konya"


def test_user_creates_farm_with_device(client):
    """Kullanıcı cihazı seçip tarla kurabilir; il/ilçe cihazdan gelir."""
    admin_token = _admin_token(client)
    _register_device(client, admin_token)

    user_token = _user_token(client)

    # Kullanıcının cihaz listesinden ilk cihazın id'sini al
    resp = client.get("/api/devices", headers=auth_headers(user_token))
    device_id = resp.get_json()["devices"][0]["_id"]

    resp = client.post(
        "/api/farms",
        json={"name": "Benim Tarlam", "device_id": device_id},
        headers=auth_headers(user_token),
    )
    assert resp.status_code == 201
    farm_id = resp.get_json()["farm_id"]

    # Tarla detayı: il/ilçe cihazdan kopyalanmış olmalı
    resp = client.get(f"/api/farms/{farm_id}", headers=auth_headers(user_token))
    assert resp.status_code == 200
    farm = resp.get_json()
    assert farm["name"] == "Benim Tarlam"
    assert farm["city"] == "Konya"
    assert farm["district"] == "Selçuklu"
    assert farm["device_id"] == device_id

    # Cihaz artık tarlaya bağlı ve kullanıcıya atanmış olmalı
    resp = client.get("/api/devices", headers=auth_headers(user_token))
    device = resp.get_json()["devices"][0]
    assert device["farm_id"] == farm_id
    assert device["user_id"] is not None


def test_device_already_bound_to_farm_conflict(client):
    """Aynı cihazla ikinci tarla kurulamaz."""
    admin_token = _admin_token(client)
    _register_device(client, admin_token)

    user_token = _user_token(client)
    resp = client.get("/api/devices", headers=auth_headers(user_token))
    device_id = resp.get_json()["devices"][0]["_id"]

    resp = client.post(
        "/api/farms",
        json={"name": "Tarla 1", "device_id": device_id},
        headers=auth_headers(user_token),
    )
    assert resp.status_code == 201

    resp = client.post(
        "/api/farms",
        json={"name": "Tarla 2", "device_id": device_id},
        headers=auth_headers(user_token),
    )
    assert resp.status_code == 409


def test_device_belongs_to_other_user_rejected(client):
    """Başka kullanıcının cihazıyla tarla kurulamaz."""
    admin_token = _admin_token(client)
    user1_token = _user_token(client, email="sahip@test.com")

    resp = _register_device(client, admin_token)
    device_doc_id = resp.get_json()["device_id"]

    # Cihazı kullanıcı 1'e bağla
    from app.database import db

    user1 = db.users.find_one({"email": "sahip@test.com"})
    db.devices.update_one(
        {"_id": ObjectId(device_doc_id)}, {"$set": {"user_id": str(user1["_id"])}}
    )

    # İkinci kullanıcı cihazı göremez ve tarla kuramaz
    user2_token = _user_token(client, email="diger@test.com")
    resp = client.get("/api/devices", headers=auth_headers(user2_token))
    assert len(resp.get_json()["devices"]) == 0

    resp = client.post(
        "/api/farms",
        json={"name": "Yabancı Tarla", "device_id": device_doc_id},
        headers=auth_headers(user2_token),
    )
    assert resp.status_code == 403
