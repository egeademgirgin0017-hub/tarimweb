"""Irrigation scheduling tests.

Bu dosya gerçek uçları kimlikli olarak çağırır ve **gövdeyi** doğrular.
Geçmişteki hâlinde testler `create_test_user` fabrikasıyla tarla/cihaz
yaratıyor ama isteklere Authorization başlığı koymuyordu; tüm çağrılar
401 alıyor, `assert ... in [200, 201, 401]` gibi gevşek listeler de bunu
yeşile çeviriyordu. Yani hiçbir sulama planı gerçekten oluşturulmuyordu.
"""

import pytest
from bson import ObjectId

from tests.conftest import auth_headers
from tests.conftest import register_and_login

AUTH_ERR = (401, 403)


def _setup(client, token, device_type="watering_controller"):
    """Gerçek tarla + cihaz kurar, (farm_id, device_id) döndürür."""
    headers = auth_headers(token)
    farm = client.post("/api/farms", json={"name": "Sulama Tarlası"}, headers=headers)
    assert farm.status_code == 201, farm.get_data(as_text=True)
    farm_id = farm.get_json()["farm_id"]

    dev = client.post(
        f"/api/farms/{farm_id}/devices",
        json={
            "name": "Sulama Kontrolcüsü",
            "device_type": device_type,
            "device_id": f"WC-{farm_id[:6]}",
        },
        headers=headers,
    )
    assert dev.status_code in (200, 201), dev.get_data(as_text=True)
    return farm_id, dev.get_json()["device_id"]


def _payload(device_id, **overrides):
    """Geçerli plan gövdesi; `overrides` ile bozulur."""
    body = {
        "device_id": device_id,
        "start_time": "06:00",
        "end_time": "10:00",
        "frequency": "daily",
        "duration_minutes": 30,
    }
    body.update(overrides)
    return body


def _create_schedule(client, token, farm_id, device_id, **overrides):
    headers = auth_headers(token)
    resp = client.post(
        f"/api/farms/{farm_id}/irrigation-schedules",
        json=_payload(device_id, **overrides),
        headers=headers,
    )
    assert resp.status_code == 201, resp.get_data(as_text=True)
    body = resp.get_json()
    assert body["message"], "oluşturma mesajı dönmeli"
    return body["schedule"]["_id"]


class TestIrrigationSchedule:
    """Test irrigation schedule operations."""

    def test_create_schedule_success(self, client):
        """Plan oluşturulmalı ve gövde beklenen alanları taşımalı."""
        token = register_and_login(client)
        farm_id, device_id = _setup(client, token)

        schedule_id = _create_schedule(client, token, farm_id, device_id)

        headers = auth_headers(token)
        detail = client.get(
            f"/api/farms/{farm_id}/irrigation-schedules/{schedule_id}", headers=headers
        )
        assert detail.status_code == 200, detail.get_data(as_text=True)
        sched = detail.get_json()
        assert sched["_id"] == schedule_id
        assert sched["device_id"] == device_id, sched
        assert sched["start_time"] == "06:00"
        assert sched["end_time"] == "10:00"
        assert sched["duration_minutes"] == 30

    def test_create_schedule_missing_fields(self, client):
        """Eksik alanlar 400 dönmeli ve hata mesajı taşımalı."""
        token = register_and_login(client)
        farm_id, _ = _setup(client, token)

        resp = client.post(
            f"/api/farms/{farm_id}/irrigation-schedules",
            json={"start_time": "06:00"},
            headers=auth_headers(token),
        )
        assert resp.status_code == 400, resp.get_data(as_text=True)
        assert resp.get_json().get("error")

    def test_get_schedule(self, client):
        """Var olan plan getirilmeli; olmayan 404 dönmeli."""
        token = register_and_login(client)
        farm_id, device_id = _setup(client, token)
        schedule_id = _create_schedule(client, token, farm_id, device_id)
        headers = auth_headers(token)

        ok = client.get(
            f"/api/farms/{farm_id}/irrigation-schedules/{schedule_id}", headers=headers
        )
        assert ok.status_code == 200, ok.get_data(as_text=True)
        assert ok.get_json()["_id"] == schedule_id

        missing = client.get(
            f"/api/farms/{farm_id}/irrigation-schedules/{ObjectId()}", headers=headers
        )
        assert missing.status_code == 404, missing.get_data(as_text=True)
        assert missing.get_json().get("error")

    def test_get_schedules_list(self, client):
        """Liste ucu sayım zarfı dönmeli ve planı içermeli."""
        token = register_and_login(client)
        farm_id, device_id = _setup(client, token)
        schedule_id = _create_schedule(client, token, farm_id, device_id)

        resp = client.get(
            f"/api/farms/{farm_id}/irrigation-schedules", headers=auth_headers(token)
        )
        assert resp.status_code == 200, resp.get_data(as_text=True)
        body = resp.get_json()
        assert body["count"] == 1, body
        assert [s["_id"] for s in body["schedules"]] == [schedule_id]

    def test_update_schedule(self, client):
        """Güncelleme kalıcı olmalı; olmayan plan 404 dönmeli."""
        token = register_and_login(client)
        farm_id, device_id = _setup(client, token)
        schedule_id = _create_schedule(client, token, farm_id, device_id)
        headers = auth_headers(token)

        resp = client.put(
            f"/api/farms/{farm_id}/irrigation-schedules/{schedule_id}",
            json={"duration_minutes": 45, "frequency": "alternate_day"},
            headers=headers,
        )
        assert resp.status_code == 200, resp.get_data(as_text=True)

        detail = client.get(
            f"/api/farms/{farm_id}/irrigation-schedules/{schedule_id}", headers=headers
        )
        sched = detail.get_json()
        assert sched["duration_minutes"] == 45, sched
        assert sched["frequency"] == "alternate_day", sched

        missing = client.put(
            f"/api/farms/{farm_id}/irrigation-schedules/{ObjectId()}",
            json={"duration_minutes": 45},
            headers=headers,
        )
        assert missing.status_code == 404, missing.get_data(as_text=True)

    def test_delete_schedule(self, client):
        """Silme kalıcı olmalı: plan listeden düşmeli."""
        token = register_and_login(client)
        farm_id, device_id = _setup(client, token)
        schedule_id = _create_schedule(client, token, farm_id, device_id)
        headers = auth_headers(token)

        resp = client.delete(
            f"/api/farms/{farm_id}/irrigation-schedules/{schedule_id}", headers=headers
        )
        assert resp.status_code in (200, 204), resp.get_data(as_text=True)

        after = client.get(
            f"/api/farms/{farm_id}/irrigation-schedules/{schedule_id}", headers=headers
        )
        assert after.status_code == 404, after.get_data(as_text=True)

        listed = client.get(
            f"/api/farms/{farm_id}/irrigation-schedules", headers=headers
        )
        assert listed.get_json()["count"] == 0, "silinen plan listede kalmamali"


class TestScheduleTiming:
    """Test schedule timing calculations."""

    def test_schedule_valid_time_range(self, client):
        """Geçerli pencere kabul edilmeli ve saklanmalı."""
        token = register_and_login(client)
        farm_id, device_id = _setup(client, token)

        schedule_id = _create_schedule(
            client, token, farm_id, device_id, start_time="06:00", end_time="22:00"
        )
        detail = client.get(
            f"/api/farms/{farm_id}/irrigation-schedules/{schedule_id}",
            headers=auth_headers(token),
        )
        sched = detail.get_json()
        assert sched["start_time"] == "06:00"
        assert sched["end_time"] == "22:00"

    def test_schedule_invalid_time_range(self, client):
        """Bitiş başlangıçtan önceyse 400 dönmeli."""
        token = register_and_login(client)
        farm_id, device_id = _setup(client, token)

        resp = client.post(
            f"/api/farms/{farm_id}/irrigation-schedules",
            json=_payload(device_id, start_time="22:00", end_time="06:00"),
            headers=auth_headers(token),
        )
        assert resp.status_code == 400, resp.get_data(as_text=True)
        assert resp.get_json().get("error")

    def test_schedule_duration_exceeds_window(self, client):
        """Süre pencereyi aşıyorsa 400 dönmeli."""
        token = register_and_login(client)
        farm_id, device_id = _setup(client, token)

        resp = client.post(
            f"/api/farms/{farm_id}/irrigation-schedules",
            json=_payload(
                device_id, start_time="06:00", end_time="07:00", duration_minutes=120
            ),
            headers=auth_headers(token),
        )
        assert resp.status_code == 400, resp.get_data(as_text=True)
        assert resp.get_json().get("error")


class TestScheduleFrequency:
    """Test different schedule frequencies."""

    @pytest.mark.parametrize("frequency", ["daily", "alternate_day"])
    def test_schedule_frequency_kaydedilir(self, client, frequency):
        """Sıklık alanı saklanmalı."""
        token = register_and_login(client)
        farm_id, device_id = _setup(client, token)

        schedule_id = _create_schedule(
            client, token, farm_id, device_id, frequency=frequency
        )
        detail = client.get(
            f"/api/farms/{farm_id}/irrigation-schedules/{schedule_id}",
            headers=auth_headers(token),
        )
        assert detail.get_json()["frequency"] == frequency

    def test_schedule_weekly_frequency(self, client):
        """Haftalık planda günler saklanmalı."""
        token = register_and_login(client)
        farm_id, device_id = _setup(client, token)

        days = ["monday", "wednesday", "friday"]
        schedule_id = _create_schedule(
            client,
            token,
            farm_id,
            device_id,
            frequency="weekly",
            days_of_week=days,
        )
        detail = client.get(
            f"/api/farms/{farm_id}/irrigation-schedules/{schedule_id}",
            headers=auth_headers(token),
        )
        sched = detail.get_json()
        assert sched["frequency"] == "weekly", sched
        assert sched["days_of_week"] == days, sched

    def test_schedule_custom_frequency(self, client):
        """Geçersiz sıklık reddedilmeli."""
        token = register_and_login(client)
        farm_id, device_id = _setup(client, token)

        resp = client.post(
            f"/api/farms/{farm_id}/irrigation-schedules",
            json=_payload(device_id, frequency="bu_yok"),
            headers=auth_headers(token),
        )
        assert resp.status_code == 400, resp.get_data(as_text=True)
        assert resp.get_json().get("error")


class TestScheduleOperations:
    """Test start/stop/pause/resume."""

    def test_schedule_start_watering(self, client):
        """Başlatma planı çalışır duruma getirmeli."""
        token = register_and_login(client)
        farm_id, device_id = _setup(client, token)
        schedule_id = _create_schedule(client, token, farm_id, device_id)
        headers = auth_headers(token)

        resp = client.post(
            f"/api/farms/{farm_id}/irrigation-schedules/{schedule_id}/start",
            headers=headers,
        )
        assert resp.status_code == 200, resp.get_data(as_text=True)

        status = client.get(
            f"/api/farms/{farm_id}/irrigation-schedules/{schedule_id}/status",
            headers=headers,
        )
        assert status.status_code == 200, status.get_data(as_text=True)
        assert status.get_json(), "durum gövdesi boş olmamalı"

    def test_schedule_stop_watering(self, client):
        """Durdurma çalışan planı durdurmalı."""
        token = register_and_login(client)
        farm_id, device_id = _setup(client, token)
        schedule_id = _create_schedule(client, token, farm_id, device_id)
        headers = auth_headers(token)

        client.post(
            f"/api/farms/{farm_id}/irrigation-schedules/{schedule_id}/start",
            headers=headers,
        )
        resp = client.post(
            f"/api/farms/{farm_id}/irrigation-schedules/{schedule_id}/stop",
            headers=headers,
        )
        assert resp.status_code == 200, resp.get_data(as_text=True)

    def test_schedule_pause(self, client):
        """Duraklatma kalıcı olmalı."""
        token = register_and_login(client)
        farm_id, device_id = _setup(client, token)
        schedule_id = _create_schedule(client, token, farm_id, device_id)
        headers = auth_headers(token)

        resp = client.patch(
            f"/api/farms/{farm_id}/irrigation-schedules/{schedule_id}/pause",
            headers=headers,
        )
        assert resp.status_code == 200, resp.get_data(as_text=True)

        detail = client.get(
            f"/api/farms/{farm_id}/irrigation-schedules/{schedule_id}", headers=headers
        )
        sched = detail.get_json()
        assert sched["paused"] is True, sched
        assert sched["status"] == "paused", sched

    def test_schedule_resume(self, client):
        """Devam ettirme duraklatmayı geri almalı."""
        token = register_and_login(client)
        farm_id, device_id = _setup(client, token)
        schedule_id = _create_schedule(client, token, farm_id, device_id)
        headers = auth_headers(token)

        client.patch(
            f"/api/farms/{farm_id}/irrigation-schedules/{schedule_id}/pause",
            headers=headers,
        )
        resp = client.patch(
            f"/api/farms/{farm_id}/irrigation-schedules/{schedule_id}/resume",
            headers=headers,
        )
        assert resp.status_code == 200, resp.get_data(as_text=True)

        detail = client.get(
            f"/api/farms/{farm_id}/irrigation-schedules/{schedule_id}", headers=headers
        )
        sched = detail.get_json()
        assert sched["paused"] is False, sched
        assert sched["status"] != "paused", sched

    def test_schedule_execution_history(self, client):
        """Geçmiş ucu liste zarfı dönmeli."""
        token = register_and_login(client)
        farm_id, device_id = _setup(client, token)
        schedule_id = _create_schedule(client, token, farm_id, device_id)

        resp = client.get(
            f"/api/farms/{farm_id}/irrigation-schedules/{schedule_id}/history",
            headers=auth_headers(token),
        )
        assert resp.status_code == 200, resp.get_data(as_text=True)
        body = resp.get_json()
        assert isinstance(body.get("history", body.get("executions")), list)


class TestWateringLogic:
    """Test watering calculation logic."""

    def test_water_volume_calculation(self, client):
        """Su hacmi alanı saklanmalı."""
        token = register_and_login(client)
        farm_id, device_id = _setup(client, token)

        schedule_id = _create_schedule(
            client, token, farm_id, device_id, water_volume_liters=1000
        )
        detail = client.get(
            f"/api/farms/{farm_id}/irrigation-schedules/{schedule_id}",
            headers=auth_headers(token),
        )
        assert detail.get_json()["water_volume_liters"] == 1000, detail.get_json()

    def test_schedule_notifications(self, client):
        """Bildirim ayarı kaydedilmeli."""
        token = register_and_login(client)
        farm_id, device_id = _setup(client, token)
        schedule_id = _create_schedule(client, token, farm_id, device_id)

        resp = client.post(
            f"/api/farms/{farm_id}/irrigation-schedules/{schedule_id}/notify",
            json={"enabled": True, "notify_before_minutes": 15},
            headers=auth_headers(token),
        )
        assert resp.status_code == 200, resp.get_data(as_text=True)
        assert resp.get_json(), "bildirim yanıtı boş olmamalı"

    def test_schedule_status(self, client):
        """Durum ucu anlamlı gövde dönmeli."""
        token = register_and_login(client)
        farm_id, device_id = _setup(client, token)
        schedule_id = _create_schedule(client, token, farm_id, device_id)

        resp = client.get(
            f"/api/farms/{farm_id}/irrigation-schedules/{schedule_id}/status",
            headers=auth_headers(token),
        )
        assert resp.status_code == 200, resp.get_data(as_text=True)
        body = resp.get_json()
        assert body, "durum gövdesi boş olmamalı"
        assert "status" in body or "paused" in body, body


@pytest.mark.parametrize("method", ["get", "post"])
def test_kimliksiz_plan_erisimi_reddedilir(anon_client, method):
    """Plan uçları kimliksiz çağrıda 401/403 vermeli.

    Not: `farm_id="x"` geçersiz bir ObjectId olduğu için yetki katmanından
    ÖNCE 400 döner. Yetkiyi denetlemek için geçerli bir kimlik kullanılır.
    """
    path = f"/api/farms/{ObjectId()}/irrigation-schedules"
    resp = getattr(anon_client, method)(path, json={})
    assert (
        resp.status_code in AUTH_ERR
    ), f"{method.upper()} {path} -> {resp.status_code}"
    assert resp.get_json().get("error"), "hata mesajı dönmeli"
