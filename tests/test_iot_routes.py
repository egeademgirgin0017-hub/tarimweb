"""IoT route testleri — heartbeat + stats/health sözleşmeleri.

Heartbeat auth istemez; cihazın sistemde **kayıtlı** (`device_id`) ve admin
onaylı (`authorized: True`) olması gerekir. Stats yalnızca admin, health ise
giriş yapmış kullanıcı gerektirir.
"""

from tests.conftest import auth_headers
from tests.conftest import login_and_token
from tests.conftest import register_device_and_token
from tests.conftest import register_user
from tests.conftest import uuid_suffix


def _user_token(client, email=None):
    """Benzersiz kullanıcı kaydet + token al.

    Sabit e-posta ikinci testte duplicate key (E11000) üretir.
    """
    if email is None:
        email = f"iot_{uuid_suffix()}@ciftci.com"
    register_user(client, email=email)
    return login_and_token(client, email=email)


class TestIotHeartbeat:
    """POST /api/iot/heartbeat: doğrulama + yetkilendirme + kayıt akışı."""

    def test_heartbeat_requires_json_body(self, client):
        resp = client.post("/api/iot/heartbeat", json={})
        assert resp.status_code == 400
        assert resp.get_json()["error"] == "JSON body gerekli"

    def test_heartbeat_requires_device_id(self, client):
        resp = client.post("/api/iot/heartbeat", json={"battery_level": 80})
        assert resp.status_code == 400
        assert resp.get_json()["error"] == "device_id gerekli"

    def test_heartbeat_unknown_device_returns_404(self, client):
        resp = client.post("/api/iot/heartbeat", json={"device_id": "kayitsiz-cihaz"})
        assert resp.status_code == 404
        assert resp.get_json()["data"]["authorized"] is False

    def test_heartbeat_unauthorized_device_returns_403(self, client, mongodb):
        token = _user_token(client)
        device = register_device_and_token(client, token)
        mongodb.devices.update_one(
            {"device_id": device["device_id"]}, {"$set": {"authorized": False}}
        )

        resp = client.post(
            "/api/iot/heartbeat", json={"device_id": device["device_id"]}
        )

        assert resp.status_code == 403
        assert "yetkisi yok" in resp.get_json()["error"]

    def test_heartbeat_authorized_device_updates_record(self, client, mongodb):
        token = _user_token(client)
        device = register_device_and_token(client, token)
        mongodb.devices.update_one(
            {"device_id": device["device_id"]}, {"$set": {"authorized": True}}
        )

        resp = client.post(
            "/api/iot/heartbeat",
            json={
                "device_id": device["device_id"],
                "device_type": "esp32",
                "battery_level": 55,
                "firmware_version": "1.4.2",
                "rssi": -61,
            },
        )

        assert resp.status_code == 200
        body = resp.get_json()
        assert body["success"] is True
        assert body["data"]["commands"] == []

        updated = mongodb.devices.find_one({"device_id": device["device_id"]})
        assert updated["status"] == "online"
        assert updated["battery_level"] == 55
        assert updated["firmware_version"] == "1.4.2"
        assert (
            mongodb.heartbeats.count_documents({"device_id": device["device_id"]}) == 1
        )


class TestIotStatsAndHealth:
    """GET /api/iot/stats (admin) ve GET /api/iot/health (auth)."""

    def test_stats_denied_for_regular_user(self, client):
        token = _user_token(client)
        resp = client.get("/api/iot/stats", headers=auth_headers(token))
        assert resp.status_code in (401, 403)

    def test_stats_returns_payload_for_admin(self, client, mongodb):
        email = f"iot_admin_{uuid_suffix()}@ciftci.com"
        token = _user_token(client, email=email)
        # Rol, token sahibinin KENDİ kullanıcısına yükseltilmeli; sabit
        # adresle aramak 0 kayıt günceller ve yetki kontrolü hiç
        # tetiklenmeden test yeşil görünürdü.
        res = mongodb.users.update_one({"email": email}, {"$set": {"role": "admin"}})
        assert res.matched_count == 1, "admin rolü verilen kullanıcı bulunamadı"

        resp = client.get("/api/iot/stats", headers=auth_headers(token))

        assert resp.status_code == 200
        body = resp.get_json()
        assert body["success"] is True
        assert set(body["data"]) >= {"total", "online", "offline", "health_percentage"}

    def test_health_returns_stats_and_stale_devices(self, client, mongodb):
        token = _user_token(client)
        device = register_device_and_token(client, token)
        mongodb.devices.update_one(
            {"device_id": device["device_id"]}, {"$set": {"status": "online"}}
        )

        resp = client.get("/api/iot/health", headers=auth_headers(token))

        assert resp.status_code == 200
        data = resp.get_json()["data"]
        assert data["stats"]["online"] == 1
        assert data["status"] == "healthy"
        assert isinstance(data["stale_devices"], list)

    def test_health_requires_auth(self, client):
        assert client.get("/api/iot/health").status_code == 401
