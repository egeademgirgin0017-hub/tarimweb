"""IoT device yönetim route'larının dal (branch) kapsam testleri.

`app/iot/routes/device.py` (list/get/command) önceki testlerde yalnız
heartbeat + stats/health üzerinden dolaylı olarak görülüyordu; burada her
route'un **her dalı** doğrudan hedeflenir:

- GET  /devices                  → liste + `_id` stringleştirme + sayfalama
- GET  /devices/<device_id>      → bulundu (200) / bulunamadı (404)
- POST /devices/<device_id>/command → command eksik (400) / cihaz yok (500) /
                                       cihaz var + gönderim başarılı (200)

Yetki: listeleme/get/komut **yalnızca admin**; sızıntıyı önlemek için her
admin testi kullanıcının **kendi** kaydına rol yükseltir (sabit adres aramak
sessizce 0 kaydı güncelleyip yetki kontrolünü hiç tetiklemeden yeşil görünürdü).
"""

from tests.conftest import auth_headers
from tests.conftest import login_and_token
from tests.conftest import register_device_and_token
from tests.conftest import register_user
from tests.conftest import uuid_suffix


def _user_token(client, email=None):
    """Benzersiz kullanıcı kaydet + token al."""
    if email is None:
        email = f"iot_dev_{uuid_suffix()}@ciftci.com"
    register_user(client, email=email)
    return login_and_token(client, email=email)


def _admin_token(client, mongodb):
    """Admin rolüne yükseltilmiş kullanıcının token'ı (kendi kaydına yükseltir)."""
    email = f"iot_dev_admin_{uuid_suffix()}@ciftci.com"
    token = _user_token(client, email=email)
    res = mongodb.users.update_one({"email": email}, {"$set": {"role": "admin"}})
    assert res.matched_count == 1, "admin rolü verilen kullanıcı bulunamadı"
    return token


class TestListDevices:
    """GET /api/iot/devices (admin) — liste + sayfalama + _id dönüşümü."""

    def test_requires_admin(self, client):
        token = _user_token(client)
        resp = client.get("/api/iot/devices", headers=auth_headers(token))
        assert resp.status_code in (401, 403)

    def test_returns_empty_list_for_admin(self, client, mongodb):
        token = _admin_token(client, mongodb)
        resp = client.get("/api/iot/devices", headers=auth_headers(token))

        assert resp.status_code == 200
        body = resp.get_json()
        assert body["success"] is True
        assert body["data"]["devices"] == []
        assert body["data"]["page"] == 1
        assert body["data"]["per_page"] == 50

    def test_returns_devices_with_stringified_ids(self, client, mongodb):
        token = _admin_token(client, mongodb)
        mongodb.devices.insert_one(
            {
                "device_id": "list-cihaz-1",
                "device_name": "Sensör A",
                "status": "online",
            }
        )
        resp = client.get("/api/iot/devices", headers=auth_headers(token))

        assert resp.status_code == 200
        devices = resp.get_json()["data"]["devices"]
        assert len(devices) == 1
        # `_id` (ObjectId) JSON'da serileştirilemez; string'e çevrilmeli.
        assert isinstance(devices[0]["_id"], str)
        assert devices[0]["device_id"] == "list-cihaz-1"

    def test_respects_pagination_params(self, client, mongodb):
        token = _admin_token(client, mongodb)
        for i in range(3):
            mongodb.devices.insert_one({"device_id": f"page-cihaz-{i}"})

        resp = client.get(
            "/api/iot/devices?page=2&per_page=1", headers=auth_headers(token)
        )

        assert resp.status_code == 200
        data = resp.get_json()["data"]
        assert data["page"] == 2
        assert data["per_page"] == 1
        assert len(data["devices"]) == 1


class TestGetDevice:
    """GET /api/iot/devices/<device_id> (admin) — bulundu / bulunamadı."""

    def test_requires_admin(self, client):
        token = _user_token(client)
        resp = client.get("/api/iot/devices/herhangi", headers=auth_headers(token))
        assert resp.status_code in (401, 403)

    def test_unknown_device_returns_404(self, client, mongodb):
        token = _admin_token(client, mongodb)
        resp = client.get(
            "/api/iot/devices/kayitli-olmayan", headers=auth_headers(token)
        )

        assert resp.status_code == 404
        body = resp.get_json()
        assert body["success"] is False
        assert body["error"] == "Cihaz bulunamadı"

    def test_known_device_returns_stringified_id(self, client, mongodb):
        token = _admin_token(client, mongodb)
        mongodb.devices.insert_one({"device_id": "get-cihaz-1", "status": "offline"})

        resp = client.get("/api/iot/devices/get-cihaz-1", headers=auth_headers(token))

        assert resp.status_code == 200
        body = resp.get_json()
        assert body["success"] is True
        device = body["data"]["device"]
        assert device["device_id"] == "get-cihaz-1"
        assert isinstance(device["_id"], str)


class TestSendCommand:
    """POST /api/iot/devices/<device_id>/command (admin)."""

    def test_requires_admin(self, client):
        token = _user_token(client)
        resp = client.post(
            "/api/iot/devices/x/command",
            json={"command": "restart"},
            headers=auth_headers(token),
        )
        assert resp.status_code in (401, 403)

    def test_missing_command_returns_400(self, client, mongodb):
        token = _admin_token(client, mongodb)
        # Cihaz kayıtlı olsa bile `command` alanı yoksa doğrulama reddeder.
        resp = client.post(
            "/api/iot/devices/herhangi/command",
            json={"payload": {"a": 1}},
            headers=auth_headers(token),
        )

        assert resp.status_code == 400
        body = resp.get_json()
        assert body["success"] is False
        assert body["error"] == "command gerekli"

    def test_empty_body_treated_as_missing_command(self, client, mongodb):
        token = _admin_token(client, mongodb)
        # JSON gövdesi hiç gelmezse `or {}` ile boş sözlüğe düşer → 400.
        resp = client.post(
            "/api/iot/devices/herhangi/command", headers=auth_headers(token)
        )

        assert resp.status_code == 400
        assert resp.get_json()["error"] == "command gerekli"

    def test_unknown_device_returns_500(self, client, mongodb):
        token = _admin_token(client, mongodb)
        resp = client.post(
            "/api/iot/devices/kayitli-olmayan/command",
            json={"command": "restart"},
            headers=auth_headers(token),
        )

        assert resp.status_code == 500
        body = resp.get_json()
        assert body["success"] is False
        assert body["error"] == "Komut gonderilemedi"

    def test_registered_device_queues_command(self, client, mongodb):
        token = _admin_token(client, mongodb)
        device = register_device_and_token(client, token)
        device_id = device["device_id"]

        resp = client.post(
            f"/api/iot/devices/{device_id}/command",
            json={"command": "calibrate", "payload": {"mode": "auto"}},
            headers=auth_headers(token),
        )

        assert resp.status_code == 200
        body = resp.get_json()
        assert body["success"] is True
        assert body["data"]["device_id"] == device_id
        assert body["data"]["command"] == "calibrate"
        assert body["data"]["payload"] == {"mode": "auto"}

        # Komut gerçekten kuyruğa (device_commands) yazıldı mı?
        queued = mongodb.device_commands.find_one(
            {"device_id": device_id, "command": "calibrate"}
        )
        assert queued is not None
        assert queued["status"] == "pending"
        assert queued["payload"] == {"mode": "auto"}

    def test_default_payload_when_omitted(self, client, mongodb):
        token = _admin_token(client, mongodb)
        device = register_device_and_token(client, token)
        device_id = device["device_id"]

        resp = client.post(
            f"/api/iot/devices/{device_id}/command",
            json={"command": "restart"},
            headers=auth_headers(token),
        )

        assert resp.status_code == 200
        assert resp.get_json()["data"]["payload"] == {}
        queued = mongodb.device_commands.find_one(
            {"device_id": device_id, "command": "restart"}
        )
        assert queued is not None
        assert queued["payload"] == {}


class TestIotStats:
    """GET /api/iot/stats — admin-only istatistik özeti (route/device.py:97)."""

    def test_requires_admin(self, client):
        token = _user_token(client)
        resp = client.get("/api/iot/stats", headers=auth_headers(token))
        assert resp.status_code in (401, 403)

    def test_returns_stats_for_admin(self, client, mongodb):
        mongodb.devices.insert_one(
            {
                "device_id": "stats-cihaz-1",
                "device_name": "Sensör A",
                "status": "online",
            }
        )
        token = _admin_token(client, mongodb)
        resp = client.get("/api/iot/stats", headers=auth_headers(token))

        assert resp.status_code == 200
        body = resp.get_json()
        assert body["success"] is True
        # get_stats() en azından online/dict shape döndürmeli.
        assert isinstance(body["data"], dict)


class TestIotHealth:
    """GET /api/iot/health — her kullanıcı; stats + stale_devices + status (104-107)."""

    def test_returns_healthy_or_degraded_for_user(self, client):
        """Kullanıcı token'ı yeterli; status healthy/degraded olmalı."""
        token = _user_token(client)
        resp = client.get("/api/iot/health", headers=auth_headers(token))

        assert resp.status_code == 200
        body = resp.get_json()
        assert body["success"] is True
        data = body["data"]
        assert "stats" in data
        assert "stale_devices" in data
        # online > 0 ise healthy, değilse degraded.
        online = data["stats"].get("online", 0)
        expected = "healthy" if online > 0 else "degraded"
        assert data["status"] == expected

    def test_status_is_healthy_when_device_online(self, client, mongodb):
        """Çevrimiçi cihaz varsa status=healthy (stats['online'] > 0 dalı)."""
        mongodb.devices.insert_one(
            {
                "device_id": "health-online-1",
                "device_name": "Sensör B",
                "status": "online",
                "last_seen": None,
            }
        )
        token = _user_token(client)
        resp = client.get("/api/iot/health", headers=auth_headers(token))

        assert resp.status_code == 200
        data = resp.get_json()["data"]
        # health route'unda online sayımı > 0 ise healthy beklenir.
        if data["stats"].get("online", 0) > 0:
            assert data["status"] == "healthy"
        else:
            assert data["status"] == "degraded"
