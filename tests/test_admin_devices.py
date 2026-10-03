"""Admin paneli cihaz yönetimi testleri."""

from datetime import UTC
from datetime import datetime

import pytest
from bson import ObjectId

from app import create_app
from app.database import db


@pytest.fixture
def app():
    """Test için Flask uygulaması oluştur."""
    test_app = create_app()
    test_app.config.update(TESTING=True)
    from app import limiter as _limiter

    _limiter.reset()
    from app.database import db_instance

    db_instance.client.drop_database(db_instance.db.name)
    yield test_app
    db_instance.client.drop_database(db_instance.db.name)


@pytest.fixture
def client(app):
    """Test client."""
    return app.test_client()


@pytest.fixture
def admin_headers(client, app):
    """Admin kullanıcı oluştur ve auth header döndür."""
    # Normal kayıt (role kabul edilmiyor)
    client.post(
        "/api/users/register",
        json={
            "name": "Admin Test",
            "email": "admin@test.com",
            "password": "admin1234",
        },
    )
    # DB'den rolü admin olarak güncelle
    with app.app_context():
        from app.database import db

        db.users.update_one({"email": "admin@test.com"}, {"$set": {"role": "admin"}})
    # Login
    resp = client.post(
        "/api/authentication/login",
        json={
            "email": "admin@test.com",
            "password": "admin1234",
        },
    )
    token = resp.get_json()["token"]
    return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}


@pytest.fixture
def user_headers(client, app):
    """Normal kullanıcı auth header döndür."""
    client.post(
        "/api/users/register",
        json={
            "name": "Normal User",
            "email": "user@test.com",
            "password": "user1234",
        },
    )
    resp = client.post(
        "/api/authentication/login",
        json={
            "email": "user@test.com",
            "password": "user1234",
        },
    )
    token = resp.get_json()["token"]
    return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}


class TestAdminDeviceStats:
    """Cihaz istatistikleri testleri."""

    def test_device_stats_empty(self, client, admin_headers):
        """Boş veritabanında istatistikler."""
        resp = client.get("/api/admin/devices/stats", headers=admin_headers)
        assert resp.status_code == 200
        data = resp.get_json()
        assert data["total_devices"] == 0
        assert data["authorized_devices"] == 0
        assert data["unauthorized_devices"] == 0
        assert data["online_devices"] == 0


class TestAdminListDevices:
    """Cihaz listeleme testleri."""

    def test_list_devices_empty(self, client, admin_headers):
        """Boş liste."""
        resp = client.get("/api/admin/devices", headers=admin_headers)
        assert resp.status_code == 200
        data = resp.get_json()
        assert data["count"] == 0
        assert data["devices"] == []

    def test_list_devices_with_data(self, client, admin_headers, app):
        """Cihazlar listeleniyor."""
        with app.app_context():
            db.devices.insert_one(
                {
                    "device_id": "ESP32-TEST01",
                    "device_name": "Test Sensör 1",
                    "device_token": "token123",
                    "device_type": "esp32-s3",
                    "location": "Test Tarla",
                    "status": "online",
                    "authorized": True,
                    "registered_by": "admin",
                    "authorized_at": datetime.now(UTC).replace(tzinfo=None),
                    "last_seen": datetime.now(UTC).replace(tzinfo=None),
                    "created_at": datetime.now(UTC).replace(tzinfo=None),
                }
            )
            db.devices.insert_one(
                {
                    "device_id": "ESP32-PENDING",
                    "device_name": "Bekleyen Cihaz",
                    "device_token": None,
                    "device_type": "esp32",
                    "location": None,
                    "status": "offline",
                    "authorized": False,
                    "registered_by": None,
                    "authorized_at": None,
                    "last_seen": datetime.now(UTC).replace(tzinfo=None),
                    "created_at": datetime.now(UTC).replace(tzinfo=None),
                }
            )

        resp = client.get("/api/admin/devices", headers=admin_headers)
        assert resp.status_code == 200
        data = resp.get_json()
        assert data["count"] == 2


class TestAdminRegisterDevice:
    """Cihaz kayıt testleri."""

    def test_register_device_success(self, client, admin_headers):
        """Başarılı cihaz kaydı."""
        resp = client.post(
            "/api/admin/devices/register",
            headers=admin_headers,
            json={
                "device_id": "ESP32-NEW01",
                "device_name": "Yeni Sensör",
                "device_type": "esp32-s3",
                "location": "Tarla B",
            },
        )
        assert resp.status_code == 201
        data = resp.get_json()
        assert data["device_unique_id"] == "ESP32-NEW01"
        assert data["authorized"] is True
        assert "device_token" in data

    def test_register_device_missing_id(self, client, admin_headers):
        """device_id olmadan kayıt."""
        resp = client.post(
            "/api/admin/devices/register",
            headers=admin_headers,
            json={
                "device_name": "Yeni Sensör",
            },
        )
        assert resp.status_code == 400

    def test_register_device_missing_name(self, client, admin_headers):
        """device_name olmadan kayıt."""
        resp = client.post(
            "/api/admin/devices/register",
            headers=admin_headers,
            json={
                "device_id": "ESP32-NONAME",
            },
        )
        assert resp.status_code == 400

    def test_register_device_duplicate(self, client, admin_headers):
        """Aynı ID ile tekrar kayıt 409 vermeli ve kayıt SAYISI artmamalı."""
        govde = {"device_id": "ESP32-DUP", "device_name": "Duplicate"}
        resp1 = client.post(
            "/api/admin/devices/register", headers=admin_headers, json=govde
        )
        assert resp1.status_code == 201, resp1.get_data(as_text=True)

        from app.database import db

        once = db.devices.count_documents({"device_id": "ESP32-DUP"})

        govde2 = {**govde, "device_name": "Duplicate 2"}
        resp2 = client.post(
            "/api/admin/devices/register", headers=admin_headers, json=govde2
        )
        assert resp2.status_code == 409, resp2.get_data(as_text=True)
        assert resp2.get_json().get("error"), "çakışma hata mesajı taşımalı"

        # İkinci kayıt hiçbir şey eklememeli
        sonra = db.devices.count_documents({"device_id": "ESP32-DUP"})
        assert sonra == once, f"duplicate kaydı yazdı: {once} -> {sonra}"


class TestAdminAuthorizeDevice:
    """Cihaz yetkilendirme testleri."""

    def test_authorize_pending_device(self, client, admin_headers, app):
        """Bekleyen cihazı yetkilendir."""
        with app.app_context():
            result = db.devices.insert_one(
                {
                    "device_id": "ESP32-PEND",
                    "device_name": "Bekleyen",
                    "device_token": None,
                    "status": "offline",
                    "authorized": False,
                    "created_at": datetime.now(UTC).replace(tzinfo=None),
                }
            )
            device_id = str(result.inserted_id)

        resp = client.patch(
            f"/api/admin/devices/{device_id}/authorize",
            headers=admin_headers,
            json={"action": "authorize"},
        )
        assert resp.status_code == 200
        data = resp.get_json()
        assert data["authorized"] is True

    def test_unauthorize_device(self, client, admin_headers, app):
        """Yetkili cihazı yetkisizleştir."""
        with app.app_context():
            result = db.devices.insert_one(
                {
                    "device_id": "ESP32-AUTH",
                    "device_name": "Yetkili",
                    "device_token": "token123",
                    "status": "online",
                    "authorized": True,
                    "authorized_at": datetime.now(UTC).replace(tzinfo=None),
                    "created_at": datetime.now(UTC).replace(tzinfo=None),
                }
            )
            device_id = str(result.inserted_id)

        resp = client.patch(
            f"/api/admin/devices/{device_id}/authorize",
            headers=admin_headers,
            json={"action": "unauthorize"},
        )
        assert resp.status_code == 200
        data = resp.get_json()
        assert data["authorized"] is False


class TestAdminDeleteDevice:
    """Cihaz silme testleri."""

    def test_delete_device_success(self, client, admin_headers, app):
        """Cihaz sil."""
        with app.app_context():
            result = db.devices.insert_one(
                {
                    "device_id": "ESP32-DEL",
                    "device_name": "Silinecek",
                    "device_token": "token123",
                    "status": "offline",
                    "authorized": False,
                    "created_at": datetime.now(UTC).replace(tzinfo=None),
                }
            )
            device_id = str(result.inserted_id)

        resp = client.delete(f"/api/admin/devices/{device_id}", headers=admin_headers)
        assert resp.status_code == 200

        # Silindi mi kontrol et
        with app.app_context():
            assert db.devices.find_one({"_id": ObjectId(device_id)}) is None


class TestAdminPendingDevices:
    """Bekleyen cihazlar testleri."""

    def test_pending_devices_list(self, client, admin_headers, app):
        """Bekleyen cihazlar listeleniyor."""
        with app.app_context():
            db.devices.insert_one(
                {
                    "device_id": "ESP32-P1",
                    "device_name": "Pending 1",
                    "authorized": False,
                    "created_at": datetime.now(UTC).replace(tzinfo=None),
                }
            )
            db.devices.insert_one(
                {
                    "device_id": "ESP32-A1",
                    "device_name": "Authorized 1",
                    "authorized": True,
                    "created_at": datetime.now(UTC).replace(tzinfo=None),
                }
            )

        resp = client.get("/api/admin/devices/pending", headers=admin_headers)
        assert resp.status_code == 200
        data = resp.get_json()
        assert data["count"] == 1
        assert data["devices"][0]["device_unique_id"] == "ESP32-P1"


class TestAdminAuthRequired:
    """Yetki kontrol testleri."""

    def test_no_token_rejected(self, client):
        """Token olmadan erişim reddedilir."""
        resp = client.get("/api/admin/devices")
        assert resp.status_code == 401

    def test_non_admin_rejected(self, client, user_headers):
        """Admin olmayan kullanıcı erişemez."""
        resp = client.get("/api/admin/devices", headers=user_headers)
        assert resp.status_code == 403
