"""Device management tests (gerçek API endpoint'leriyle)."""

from bson import ObjectId

from tests.conftest import auth_headers
from tests.conftest import register_and_login


def _setup(client):
    """Kayıt + giriş; JWT token döndür."""
    return register_and_login(client)


def _create_farm(client, token, name="Merkez Tarla"):
    resp = client.post(
        "/api/farms",
        json={"name": name, "city": "Konya", "district": "Selçuklu"},
        headers=auth_headers(token),
    )
    assert resp.status_code == 201
    return resp.get_json()["farm_id"]


def _create_device(client, token, farm_id, name="Toprak Nem Sensörü", **extra):
    resp = client.post(
        f"/api/farms/{farm_id}/devices",
        json={"name": name, "device_type": "soil_moisture", **extra},
        headers=auth_headers(token),
    )
    assert resp.status_code == 201
    return resp.get_json()["device_id"]


class TestDeviceCRUD:
    """Test device create, read, update, delete operations."""

    def test_create_device_success(self, client):
        """Test successful device creation."""
        token = _setup(client)
        farm_id = _create_farm(client, token)

        response = client.post(
            f"/api/farms/{farm_id}/devices",
            json={
                "name": "Temperature Sensor",
                "device_type": "temperature_sensor",
                "device_id": "device_001",
            },
            headers=auth_headers(token),
        )
        assert response.status_code in [200, 201]
        # Oluşturma yanıtı bilinçli olarak yalnız kimlik + mesaj döndürür
        # (bkz. DeviceService.create_device -> {"message", "device_id"}).
        # Gövde burada doğrulanmalı: 201 dönen ama kimlik üretmeyen bir
        # yanıt, cihazın sonraki uçlarda kullanılamaz hale gelmesidir.
        created = response.get_json()
        assert created["message"] == "Cihaz oluşturuldu"
        assert created["device_id"], "oluşturulan cihazın kimliği boş"

    def test_create_device_missing_fields(self, client):
        """Test device creation with missing fields."""
        token = _setup(client)
        farm_id = _create_farm(client, token)

        response = client.post(
            f"/api/farms/{farm_id}/devices",
            json={"name": "Temperature Sensor"},
            headers=auth_headers(token),
        )
        assert response.status_code == 400

    def test_get_device(self, client):
        """Test retrieving a device."""
        token = _setup(client)
        farm_id = _create_farm(client, token)
        device_id = _create_device(client, token, farm_id)

        response = client.get(
            f"/api/farms/{farm_id}/devices/{device_id}", headers=auth_headers(token)
        )
        assert response.status_code == 200
        assert response.get_json()["_id"] == device_id

    def test_get_devices_list(self, client):
        """Test getting device list."""
        token = _setup(client)
        farm_id = _create_farm(client, token)
        _create_device(client, token, farm_id)
        _create_device(client, token, farm_id)

        response = client.get(
            f"/api/farms/{farm_id}/devices", headers=auth_headers(token)
        )
        assert response.status_code == 200
        data = response.get_json()
        assert isinstance(data.get("devices"), list)
        assert data["count"] == 2

    def test_update_device(self, client):
        """Test updating a device."""
        token = _setup(client)
        farm_id = _create_farm(client, token)
        device_id = _create_device(client, token, farm_id)

        response = client.put(
            f"/api/farms/{farm_id}/devices/{device_id}",
            json={"name": "Updated Sensor Name", "status": "inactive"},
            headers=auth_headers(token),
        )
        assert response.status_code == 200
        assert response.get_json()["device_name"] == "Updated Sensor Name"

    def test_delete_device(self, client):
        """Test deleting a device."""
        token = _setup(client)
        farm_id = _create_farm(client, token)
        device_id = _create_device(client, token, farm_id)

        response = client.delete(
            f"/api/farms/{farm_id}/devices/{device_id}", headers=auth_headers(token)
        )
        assert response.status_code in [200, 204]
        # Silme cagrisinin dondurdugu govde de dogrulanmali.
        if response.status_code == 200:
            assert response.get_json().get("message")

        response = client.get(
            f"/api/farms/{farm_id}/devices/{device_id}", headers=auth_headers(token)
        )
        assert response.status_code == 404

    def test_get_nonexistent_device(self, client):
        """Test getting non-existent device."""
        token = _setup(client)
        farm_id = _create_farm(client, token)
        fake_id = ObjectId()

        response = client.get(
            f"/api/farms/{farm_id}/devices/{fake_id}", headers=auth_headers(token)
        )
        assert response.status_code == 404

    def test_devices_require_auth(self, client):
        """Token olmadan nested cihaz route'ları 401 dönmeli."""
        token = _setup(client)
        farm_id = _create_farm(client, token)
        device_id = _create_device(client, token, farm_id)

        # Login cookie'si test client'ta kalıcıdır; temizlemeden istek
        # atılırsa cookie üzerinden yetkili geçer.
        client.delete_cookie("token")
        client.delete_cookie("refresh_token")

        assert client.get(f"/api/farms/{farm_id}/devices").status_code == 401
        assert (
            client.get(f"/api/farms/{farm_id}/devices/{device_id}").status_code == 401
        )


class TestDeviceHealthCheck:
    """Cihaz sağlık kontrolü (gerçek API akışı)."""

    def test_device_health_check_healthy(self, client):
        token = _setup(client)
        farm_id = _create_farm(client, token)
        device_id = _create_device(client, token, farm_id)
        client.patch(
            f"/api/farms/{farm_id}/devices/{device_id}/status",
            json={"status": "active"},
            headers=auth_headers(token),
        )

        response = client.get(
            f"/api/farms/{farm_id}/devices/{device_id}/health",
            headers=auth_headers(token),
        )
        assert response.status_code == 200
        data = response.get_json()
        assert "status" in data and "health" in data
        assert data["health"] == "healthy"

    def test_device_health_check_inactive(self, client):
        token = _setup(client)
        farm_id = _create_farm(client, token)
        device_id = _create_device(client, token, farm_id)
        client.patch(
            f"/api/farms/{farm_id}/devices/{device_id}/status",
            json={"status": "inactive"},
            headers=auth_headers(token),
        )

        response = client.get(
            f"/api/farms/{farm_id}/devices/{device_id}/health",
            headers=auth_headers(token),
        )
        assert response.status_code == 200
        assert response.get_json()["health"] == "inactive"

    def test_device_battery_level(self, client, mongodb):
        token = _setup(client)
        farm_id = _create_farm(client, token)
        device_id = _create_device(client, token, farm_id)
        mongodb.devices.update_one(
            {"_id": ObjectId(device_id)}, {"$set": {"battery_level": 15}}
        )

        response = client.get(
            f"/api/farms/{farm_id}/devices/{device_id}", headers=auth_headers(token)
        )
        assert response.status_code == 200
        assert response.get_json()["battery_level"] == 15

    def test_device_last_reading_update(self, client):
        token = _setup(client)
        farm_id = _create_farm(client, token)
        device_id = _create_device(client, token, farm_id)

        response = client.post(
            f"/api/farms/{farm_id}/devices/{device_id}/reading",
            json={"value": 25.5, "sensor_type": "temperature"},
            headers=auth_headers(token),
        )
        assert response.status_code in [200, 201]

        response = client.get(
            f"/api/farms/{farm_id}/devices/{device_id}/health",
            headers=auth_headers(token),
        )
        assert response.status_code == 200
        assert response.get_json()["last_reading"] is not None


class TestDeviceStatus:
    """Cihaz durum yönetimi (gerçek API akışı)."""

    def test_update_device_status_active(self, client):
        """Cihaz durumunu aktif yap."""
        token = _setup(client)
        farm_id = _create_farm(client, token)
        device_id = _create_device(client, token, farm_id)

        response = client.patch(
            f"/api/farms/{farm_id}/devices/{device_id}/status",
            json={"status": "active"},
            headers=auth_headers(token),
        )
        assert response.status_code == 200
        assert response.get_json()["status"] == "active"

    def test_update_device_status_inactive(self, client):
        """Cihaz durumunu pasif yap."""
        token = _setup(client)
        farm_id = _create_farm(client, token)
        device_id = _create_device(client, token, farm_id)

        response = client.patch(
            f"/api/farms/{farm_id}/devices/{device_id}/status",
            json={"status": "inactive"},
            headers=auth_headers(token),
        )
        assert response.status_code == 200
        assert response.get_json()["status"] == "inactive"

    def test_update_device_status_invalid(self, client):
        """Geçersiz durum 400 dönmeli."""
        token = _setup(client)
        farm_id = _create_farm(client, token)
        device_id = _create_device(client, token, farm_id)

        response = client.patch(
            f"/api/farms/{farm_id}/devices/{device_id}/status",
            json={"status": "invalid_status"},
            headers=auth_headers(token),
        )
        assert response.status_code == 400

    def test_update_device_status_flat_rejects_invalid(self, client):
        """Düz (legacy) durum ucu da geçersiz enum'u 400 ile reddetmeli.

        update_farm_device_status enum'u doğrularken düz karşılığı
        doğrulamıyordu; keyfi değer (örn. "hacked") DB'ye yazılıyordu.
        """
        token = _setup(client)
        farm_id = _create_farm(client, token)
        device_id = _create_device(client, token, farm_id)

        response = client.patch(
            f"/api/devices/{device_id}/status",
            json={"status": "hacked"},
            headers=auth_headers(token),
        )
        assert response.status_code == 400
        assert "Geçersiz status" in response.get_json()["error"]

        # Değer gerçekten yazılmamalı
        follow_up = client.get(
            f"/api/devices/{device_id}/status",
            headers=auth_headers(token),
        )
        assert follow_up.get_json()["status"] != "hacked"

    def test_update_device_status_flat_accepts_valid(self, client):
        """Düz uç geçerli enum değerlerini kabul etmeli."""
        token = _setup(client)
        farm_id = _create_farm(client, token)
        device_id = _create_device(client, token, farm_id)

        response = client.patch(
            f"/api/devices/{device_id}/status",
            json={"status": "maintenance"},
            headers=auth_headers(token),
        )
        assert response.status_code == 200
        assert response.get_json()["status"] == "maintenance"

    def test_update_device_status_rejects_non_string(self, client):
        """status dict/list ise 500 değil 400 dönmeli.

        `value in SET` operatörü unhashable tiplerde TypeError fırlatır;
        bu route'ta yakalanmadığı için istemciye 500 gider.
        """
        token = _setup(client)
        farm_id = _create_farm(client, token)
        device_id = _create_device(client, token, farm_id)

        for bad in ({"nested": 1}, ["active"], 42, None):
            response = client.patch(
                f"/api/devices/{device_id}/status",
                json={"status": bad},
                headers=auth_headers(token),
            )
            assert response.status_code == 400, f"{bad!r} -> {response.status_code}"

        response = client.patch(
            f"/api/farms/{farm_id}/devices/{device_id}/status",
            json={"status": {"nested": 1}},
            headers=auth_headers(token),
        )
        assert response.status_code == 400

    def test_flat_status_update_writes_history(self, client):
        """Düz uç da durum geçmişine kayıt yazmalı.

        update_farm_device_status geçmişe yazıyordu; düz karşılığı yazmıyordu.
        Durum değişimi geçmişini okuyan bir istemci düz uçtan yapılan
        değişikliği hiç göremiyordu.
        """
        token = _setup(client)
        farm_id = _create_farm(client, token)
        device_id = _create_device(client, token, farm_id)

        client.patch(
            f"/api/devices/{device_id}/status",
            json={"status": "offline"},
            headers=auth_headers(token),
        )

        response = client.get(
            f"/api/devices/{device_id}/status-history",
            headers=auth_headers(token),
        )
        assert response.status_code == 200
        body = response.get_json()
        entries = body.get("history", body) if isinstance(body, dict) else body
        assert entries, "düz uçtan yapılan durum değişimi geçmişe yazılmadı"
        assert entries[0]["new_status"] == "offline"

    def test_device_status_history(self, client):
        """Durum değişimi sonrası geçmiş kayıt dönmeli."""
        token = _setup(client)
        farm_id = _create_farm(client, token)
        device_id = _create_device(client, token, farm_id)

        client.patch(
            f"/api/farms/{farm_id}/devices/{device_id}/status",
            json={"status": "active"},
            headers=auth_headers(token),
        )

        response = client.get(
            f"/api/farms/{farm_id}/devices/{device_id}/status-history",
            headers=auth_headers(token),
        )
        assert response.status_code == 200
        data = response.get_json()
        assert data["count"] >= 1
        assert data["history"][0]["new_status"] == "active"


class TestDeviceLocations:
    """Cihaz konum özellikleri (gerçek API akışı)."""

    def test_device_location_update(self, client):
        """Cihaz konumu güncellenebilmeli."""
        token = _setup(client)
        farm_id = _create_farm(client, token)
        device_id = _create_device(client, token, farm_id)

        response = client.patch(
            f"/api/farms/{farm_id}/devices/{device_id}/location",
            json={"latitude": 39.95, "longitude": 32.86},
            headers=auth_headers(token),
        )
        assert response.status_code == 200
        data = response.get_json()
        assert data["latitude"] == 39.95
        assert data["longitude"] == 32.86

    def test_device_location_invalid(self, client):
        """Geçersiz koordinat 400 dönmeli."""
        token = _setup(client)
        farm_id = _create_farm(client, token)
        device_id = _create_device(client, token, farm_id)

        response = client.patch(
            f"/api/farms/{farm_id}/devices/{device_id}/location",
            json={"latitude": 999, "longitude": 999},
            headers=auth_headers(token),
        )
        assert response.status_code == 400

    def test_devices_by_location(self, client):
        """Konuma göre yakındaki cihazlar listelenebilmeli."""
        token = _setup(client)
        farm_id = _create_farm(client, token)
        device_id = _create_device(client, token, farm_id)
        client.patch(
            f"/api/farms/{farm_id}/devices/{device_id}/location",
            json={"latitude": 39.9, "longitude": 32.8},
            headers=auth_headers(token),
        )

        response = client.get(
            f"/api/farms/{farm_id}/devices/nearby"
            "?latitude=39.9&longitude=32.8&radius_km=5",
            headers=auth_headers(token),
        )
        assert response.status_code == 200
        data = response.get_json()
        assert data["count"] == 1
        assert data["devices"][0]["_id"] == device_id


class TestDeviceAssignment:
    """Cihaz-tarla ilişkisi (cihazlar farm altında oluşturulur)."""

    def test_assign_device_to_farm(self, client):
        """Cihaz farm altında oluşturulunca ilişki kurulmalı."""
        token = _setup(client)
        farm_id = _create_farm(client, token)
        device_id = _create_device(client, token, farm_id)

        response = client.get(
            f"/api/farms/{farm_id}/devices/{device_id}", headers=auth_headers(token)
        )
        assert response.status_code == 200
        assert response.get_json()["farm_id"] == farm_id

    def test_reassign_device_to_different_farm(self, client):
        """Cihaz farklı farm'a taşındığında yeni farm'da görünmeli."""
        token = _setup(client)
        farm1_id = _create_farm(client, token, name="Tarla 1")
        farm2_id = _create_farm(client, token, name="Tarla 2")
        device_id = _create_device(client, token, farm1_id)

        # Cihazı farm2'ye taşı: sil + yeniden oluştur (transfer semantiği)
        assert (
            client.delete(
                f"/api/farms/{farm1_id}/devices/{device_id}",
                headers=auth_headers(token),
            ).status_code
            == 200
        )
        device2_id = _create_device(client, token, farm2_id)
        response = client.get(
            f"/api/farms/{farm2_id}/devices/{device2_id}", headers=auth_headers(token)
        )
        assert response.status_code == 200
        assert response.get_json()["farm_id"] == farm2_id

    def test_unassign_device(self, client):
        """Cihaz silindiğinde farm'dan kaybolmalı."""
        token = _setup(client)
        farm_id = _create_farm(client, token)
        device_id = _create_device(client, token, farm_id)

        response = client.delete(
            f"/api/farms/{farm_id}/devices/{device_id}", headers=auth_headers(token)
        )
        assert response.status_code == 200

        response = client.get(
            f"/api/farms/{farm_id}/devices", headers=auth_headers(token)
        )
        assert response.status_code == 200
        assert response.get_json()["count"] == 0
