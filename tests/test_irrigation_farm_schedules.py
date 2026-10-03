"""Tarla sulama plani (farm irrigation-schedule) endpoint'leri icin gercek sema testleri.

Bu aile daha once hic test edilmiyordu: mevcut testler ``owner_id`` yazan
conftest fabrikasini kullaniyor, uretimde ise tarla ``user_id`` ile saklandigi
icin istekler 404 aliyor ve gevsek ``assert ... in [200, 201, 401]`` ile geciyordu.

Burada tarla ve cihaz gercek uretim semasiyla kurulur (farms.user_id,
devices.farm_id) ve istemci JWT'siyle giris yapar; boylece hem mutabakat
korunur hem de servis dallari gercekten calisir.
"""

import pytest

from tests.conftest import auth_headers
from tests.conftest import login_and_token
from tests.conftest import register_and_login
from tests.conftest import register_user

FARM_URL = "/api/farms"
SCHEDULE_URL = "/api/farms/{farm_id}/irrigation-schedules"


@pytest.fixture()
def ctx(client, app, mongodb):
    """Girisli kullanici + uretim semasiyla tarla ve cihaz."""
    headers = auth_headers(register_and_login(client))

    farm_resp = client.post(
        FARM_URL,
        json={
            "name": "Konya Merkez",
            "city": "Konya",
            "latitude": 37.8746,
            "longitude": 32.4932,
        },
        headers=headers,
    )
    assert farm_resp.status_code in (200, 201), farm_resp.get_json()
    farm = mongodb.farms.find_one({"name": "Konya Merkez"})
    assert farm is not None, "tarla uretilmedi"

    device = {
        "user_id": farm["user_id"],
        "farm_id": str(farm["_id"]),
        "device_name": "Sulama Kontrolcusu",
        "device_type": "watering_controller",
        "device_token_hash": "test-token-hash",
        # idx_devices_device_id_unique index'i unique: eksik alan null üretir
        # ve ikinci cihaz eklenirken E11000 çakışması fırlatıyordu.
        "device_id": "ESP32-TEST-0001",
        "authorized": True,
        "status": "active",
    }
    mongodb.devices.insert_one(device)

    return {
        "app": app,
        "client": client,
        "mongodb": mongodb,
        "headers": headers,
        "farm": farm,
        "device": device,
        "user_id": farm["user_id"],
        "url": SCHEDULE_URL.format(farm_id=farm["_id"]),
    }


def _payload(device_id, **overrides):
    """Gecerli bir plan olusturma payload'i; overrides ile bozulur."""
    body = {
        "device_id": str(device_id),
        "start_time": "06:00",
        "end_time": "10:00",
        "frequency": "daily",
        "duration_minutes": 30,
    }
    body.update(overrides)
    return body


def _create(client, url, headers, device_id, **overrides):
    resp = client.post(url, json=_payload(device_id, **overrides), headers=headers)
    assert resp.status_code == 201, resp.get_data(as_text=True)
    return resp.get_json()


class TestCreateFarmSchedule:
    """POST /api/farms/<id>/irrigation-schedules"""

    def test_olusturma_kaydeder_ve_geri_doner(self, ctx):
        body = _create(ctx["client"], ctx["url"], ctx["headers"], ctx["device"]["_id"])
        assert body["schedule"]["frequency"] == "daily"
        assert body["schedule"]["duration_minutes"] == 30
        assert body["schedule"]["paused"] is False

        kayit = ctx["mongodb"].irrigation_schedules.find_one(
            {"user_id": ctx["user_id"]}
        )
        assert kayit is not None, "plan veritabanina yazilmadi"
        assert kayit["farm_id"] == str(ctx["farm"]["_id"])
        assert kayit["status"] == "active"
        assert kayit["last_run"] is None

    def test_weekly_frequency_gunleri_kaydeder(self, ctx):
        body = _create(
            ctx["client"],
            ctx["url"],
            ctx["headers"],
            ctx["device"]["_id"],
            frequency="weekly",
            days_of_week=["monday", "friday"],
        )
        assert body["schedule"]["days_of_week"] == ["monday", "friday"]

    def test_interval_days_sayisal_deger_ile_kaydedilir(self, ctx):
        body = _create(
            ctx["client"],
            ctx["url"],
            ctx["headers"],
            ctx["device"]["_id"],
            frequency="custom",
            interval_days=3,
        )
        assert body["schedule"]["interval_days"] == 3

    def test_sayisal_olmayan_interval_days_istemci_hatasi_verir(self, ctx):
        """frequency != custom iken interval_days dogrulanmiyordu -> 500.

        ``int("abc")`` ValueError firlatiyor ve route 500 donuyordu.
        """
        resp = ctx["client"].post(
            ctx["url"],
            json=_payload(ctx["device"]["_id"], interval_days="abc"),
            headers=ctx["headers"],
        )
        assert resp.status_code == 400, resp.get_data(as_text=True)
        assert "interval_days" in resp.get_json()["error"]

    def test_sifir_ve_negatif_interval_days_reddedilir(self, ctx):
        for kotu_deger in (0, -2):
            resp = ctx["client"].post(
                ctx["url"],
                json=_payload(ctx["device"]["_id"], interval_days=kotu_deger),
                headers=ctx["headers"],
            )
            assert resp.status_code == 400, f"{kotu_deger} icin 400 bekleniyordu"

    def test_basksiz_tarla_404_doner(self, ctx):
        resp = ctx["client"].post(
            "/api/farms/64b7f0f0f0f0f0f0f0f0f0f0/irrigation-schedules",
            json=_payload(ctx["device"]["_id"]),
            headers=ctx["headers"],
        )
        assert resp.status_code == 404

    def test_baska_kullanicinin_tarlasi_404_doner(self, ctx, client, mongodb):
        register_user(client, email="baska@ciftci.com")
        yonetici = auth_headers(login_and_token(client, email="baska@ciftci.com"))
        yonetici_farm = mongodb.farms.find_one({"name": "Konya Merkez"})
        yonetici_farm["user_id"] = "baska-kullanici"
        mongodb.farms.update_one(
            {"_id": yonetici_farm["_id"]}, {"$set": {"user_id": "baska-kullanici"}}
        )
        del yonetici

        resp = client.post(
            SCHEDULE_URL.format(farm_id=yonetici_farm["_id"]),
            json=_payload(ctx["device"]["_id"]),
            headers=ctx["headers"],
        )
        assert resp.status_code == 404

    def test_baska_tarlanin_cihazi_404_doner(self, ctx, mongodb):
        yabanci = mongodb.farms.insert_one(
            {
                "user_id": ctx["user_id"],
                "name": "Yabanci Tarla",
                "created_at": None,
            }
        ).inserted_id
        yabanci_cihaz = mongodb.devices.insert_one(
            {
                "user_id": ctx["user_id"],
                "farm_id": str(yabanci),
                "device_name": "Yabanci Kontrolcu",
                "device_id": "ESP32-YABANCI-0002",
                "status": "active",
            }
        ).inserted_id

        resp = ctx["client"].post(
            ctx["url"],
            json=_payload(yabanci_cihaz),
            headers=ctx["headers"],
        )
        assert resp.status_code == 404

    def test_bozuk_device_id_404_doner(self, ctx):
        resp = ctx["client"].post(
            ctx["url"],
            json=_payload("bozuk-id"),
            headers=ctx["headers"],
        )
        assert resp.status_code == 404

    def test_oturumsuz_istek_reddedilir(self, ctx):
        """JWT'siz istek reddedilmeli.

        ``ctx["client"]`` login sirasinda JWT cookie'si aliyor; onu kullanmak
        testi sahte bir sekilde gecirirdi. Temiz bir test client'i sart.
        """
        anonim = ctx["app"].test_client()
        resp = anonim.post(ctx["url"], json=_payload(ctx["device"]["_id"]))
        assert resp.status_code in (401, 403), resp.get_data(as_text=True)


class TestListAndGetFarmSchedule:
    """GET listesi ve tek plan getirme."""

    def test_liste_kendi_planlarini_dondurur(self, ctx):
        _create(ctx["client"], ctx["url"], ctx["headers"], ctx["device"]["_id"])
        resp = ctx["client"].get(ctx["url"], headers=ctx["headers"])
        assert resp.status_code == 200
        body = resp.get_json()
        assert body["count"] == 1
        assert body["schedules"][0]["farm_id"] == str(ctx["farm"]["_id"])

    def test_liste_bos_dondurur(self, ctx):
        resp = ctx["client"].get(ctx["url"], headers=ctx["headers"])
        assert resp.status_code == 200
        assert resp.get_json()["count"] == 0

    def test_basksiz_tarla_listesi_404(self, ctx):
        resp = ctx["client"].get(
            "/api/farms/64b7f0f0f0f0f0f0f0f0f0f0/irrigation-schedules",
            headers=ctx["headers"],
        )
        assert resp.status_code == 404

    def test_tek_plan_getirilir(self, ctx):
        body = _create(ctx["client"], ctx["url"], ctx["headers"], ctx["device"]["_id"])
        resp = ctx["client"].get(
            f"{ctx['url']}/{body['schedule_id']}", headers=ctx["headers"]
        )
        assert resp.status_code == 200
        # Servis tek plani donerken `schedule_id` degil `_id` uretiyor.
        assert resp.get_json()["_id"] == body["schedule_id"]

    def test_yabanci_plan_404(self, ctx, mongodb):
        plan = _create(ctx["client"], ctx["url"], ctx["headers"], ctx["device"]["_id"])
        mongodb.irrigation_schedules.update_one(
            {"_id": mongodb.irrigation_schedules.find_one({})["_id"]},
            {"$set": {"user_id": "baska-kullanici"}},
        )
        assert plan["schedule_id"]
        resp = ctx["client"].get(
            f"{ctx['url']}/{plan['schedule_id']}", headers=ctx["headers"]
        )
        assert resp.status_code == 404

    def test_plan_baska_tarlaya_sorgulanirsa_404(self, ctx, mongodb):
        body = _create(ctx["client"], ctx["url"], ctx["headers"], ctx["device"]["_id"])
        diger = mongodb.farms.insert_one(
            {"user_id": ctx["user_id"], "name": "Diger Tarla"}
        ).inserted_id
        resp = ctx["client"].get(
            f"/api/farms/{diger}/irrigation-schedules/{body['schedule_id']}",
            headers=ctx["headers"],
        )
        assert resp.status_code == 404


class TestUpdateFarmSchedule:
    """PUT /api/farms/<id>/irrigation-schedules/<sid>"""

    def _create(self, ctx, **overrides):
        return _create(
            ctx["client"],
            ctx["url"],
            ctx["headers"],
            ctx["device"]["_id"],
            **overrides,
        )

    def test_alanlar_guncellenir(self, ctx):
        body = self._create(ctx)
        resp = ctx["client"].put(
            f"{ctx['url']}/{body['schedule_id']}",
            json={"end_time": "12:00", "duration_minutes": 45},
            headers=ctx["headers"],
        )
        assert resp.status_code == 200
        data = resp.get_json()
        assert data["end_time"] == "12:00"
        assert data["duration_minutes"] == 45

        kayit = ctx["mongodb"].irrigation_schedules.find_one({})
        assert kayit["end_time"] == "12:00"
        assert kayit["duration_minutes"] == 45

    def test_bozuk_payload_400_doner(self, ctx):
        body = self._create(ctx)
        resp = ctx["client"].put(
            f"{ctx['url']}/{body['schedule_id']}",
            json={"end_time": "05:00"},
            headers=ctx["headers"],
        )
        assert resp.status_code == 400

    def test_guncelleme_zamanlari_arasini_asan_sureyi_reddeder(self, ctx):
        body = self._create(ctx)
        resp = ctx["client"].put(
            f"{ctx['url']}/{body['schedule_id']}",
            json={"duration_minutes": 9999},
            headers=ctx["headers"],
        )
        assert resp.status_code == 400

    def test_sayisal_olmayan_interval_days_400_doner(self, ctx):
        body = self._create(ctx)
        resp = ctx["client"].put(
            f"{ctx['url']}/{body['schedule_id']}",
            json={"interval_days": "abc"},
            headers=ctx["headers"],
        )
        assert resp.status_code == 400, resp.get_data(as_text=True)

    def test_bos_govde_no_op_200_doner(self, ctx):
        """Bos govdeli PUT reddedilmez, mevcut plani oldugu gibi doner.

        Servis `merged = dict(schedule)` + `merged.update(data)` kuruyor ve
        `updates` bos kaldigi icin hicbir yazma yapmiyor; sonuc 200. Yani
        davranis bir no-op: plan degismez, hata uretilmez. 400 beklemek
        gercek davranisla celisirdi, bu yuzden olculen sonuc kilitleniyor.
        """
        body = self._create(ctx)
        onceki = ctx["mongodb"].irrigation_schedules.find_one({})

        resp = ctx["client"].put(
            f"{ctx['url']}/{body['schedule_id']}", json={}, headers=ctx["headers"]
        )
        assert resp.status_code == 200, resp.get_data(as_text=True)

        sonraki = ctx["mongodb"].irrigation_schedules.find_one({})
        assert sonraki["end_time"] == onceki["end_time"]
        assert sonraki["duration_minutes"] == onceki["duration_minutes"]

    def test_olmayan_plan_404(self, ctx):
        resp = ctx["client"].put(
            f"{ctx['url']}/64b7f0f0f0f0f0f0f0f0f0f0",
            json={"end_time": "11:00"},
            headers=ctx["headers"],
        )
        assert resp.status_code == 404

    def test_water_volume_guncellenir(self, ctx):
        body = self._create(ctx)
        resp = ctx["client"].put(
            f"{ctx['url']}/{body['schedule_id']}",
            json={"water_volume_liters": 120},
            headers=ctx["headers"],
        )
        assert resp.status_code == 200
        assert resp.get_json()["water_volume_liters"] == 120


class TestDeleteFarmSchedule:
    """DELETE /api/farms/<id>/irrigation-schedules/<sid>"""

    def test_plan_silinir(self, ctx):
        body = _create(ctx["client"], ctx["url"], ctx["headers"], ctx["device"]["_id"])
        resp = ctx["client"].delete(
            f"{ctx['url']}/{body['schedule_id']}", headers=ctx["headers"]
        )
        assert resp.status_code == 200
        assert ctx["mongodb"].irrigation_schedules.count_documents({}) == 0

    def test_yoksa_404(self, ctx):
        resp = ctx["client"].delete(
            f"{ctx['url']}/64b7f0f0f0f0f0f0f0f0f0f0", headers=ctx["headers"]
        )
        assert resp.status_code == 404


class TestScheduleLifecycle:
    """start / stop / pause / resume uclarinda durum gecisleri."""

    def _create(self, ctx):
        return _create(ctx["client"], ctx["url"], ctx["headers"], ctx["device"]["_id"])

    def test_baslat_durdur_durumak(self, ctx):
        body = self._create(ctx)
        base = f"{ctx['url']}/{body['schedule_id']}"

        resp = ctx["client"].post(f"{base}/start", headers=ctx["headers"])
        assert resp.status_code == 200
        assert resp.get_json()["status"] == "running"
        assert resp.get_json()["last_run"] is not None

        resp = ctx["client"].post(f"{base}/stop", headers=ctx["headers"])
        assert resp.status_code == 200
        assert resp.get_json()["status"] == "stopped"

    def test_duraklat_devam_et(self, ctx):
        body = self._create(ctx)
        base = f"{ctx['url']}/{body['schedule_id']}"

        resp = ctx["client"].patch(f"{base}/pause", headers=ctx["headers"])
        assert resp.status_code == 200
        assert resp.get_json()["paused"] is True
        assert resp.get_json()["status"] == "paused"

        resp = ctx["client"].patch(f"{base}/resume", headers=ctx["headers"])
        assert resp.status_code == 200
        assert resp.get_json()["paused"] is False
        assert resp.get_json()["status"] == "active"

    def test_baslat_olay_kaydi_yazar(self, ctx):
        body = self._create(ctx)
        ctx["client"].post(
            f"{ctx['url']}/{body['schedule_id']}/start", headers=ctx["headers"]
        )
        olay = ctx["mongodb"].irrigation_events.find_one({})
        assert olay is not None, "olay kaydi yazilmadi"
        assert olay["event_type"] == "started"
        assert olay["schedule_id"] == body["schedule_id"]

    def test_olmayan_planda_yasam_dongusu_404(self, ctx):
        for method, suffix in (
            ("post", "start"),
            ("post", "stop"),
            ("patch", "pause"),
            ("patch", "resume"),
        ):
            resp = getattr(ctx["client"], method)(
                f"{ctx['url']}/64b7f0f0f0f0f0f0f0f0f0f0/{suffix}",
                headers=ctx["headers"],
            )
            assert resp.status_code == 404, suffix


class TestScheduleStatusAndHistory:
    """status / history / notify ucları."""

    def _create(self, ctx):
        return _create(ctx["client"], ctx["url"], ctx["headers"], ctx["device"]["_id"])

    def test_status_varsayilan_degerleri_dondurur(self, ctx):
        body = self._create(ctx)
        resp = ctx["client"].get(
            f"{ctx['url']}/{body['schedule_id']}/status", headers=ctx["headers"]
        )
        assert resp.status_code == 200
        data = resp.get_json()
        assert data["status"] == "active"
        assert data["paused"] is False
        assert data["last_run"] is None

    def test_status_calistirildiktan_sonra_last_run_doldurulur(self, ctx):
        body = self._create(ctx)
        ctx["client"].post(
            f"{ctx['url']}/{body['schedule_id']}/start", headers=ctx["headers"]
        )
        resp = ctx["client"].get(
            f"{ctx['url']}/{body['schedule_id']}/status", headers=ctx["headers"]
        )
        assert resp.get_json()["last_run"] is not None

    def test_status_yabanci_plan_404(self, ctx):
        body = self._create(ctx)
        ctx["mongodb"].irrigation_schedules.update_one(
            {"_id": ctx["mongodb"].irrigation_schedules.find_one({})["_id"]},
            {"$set": {"user_id": "baska-kullanici"}},
        )
        resp = ctx["client"].get(
            f"{ctx['url']}/{body['schedule_id']}/status", headers=ctx["headers"]
        )
        assert resp.status_code == 404

    def test_history_bos_dondurur(self, ctx):
        body = self._create(ctx)
        resp = ctx["client"].get(
            f"{ctx['url']}/{body['schedule_id']}/history", headers=ctx["headers"]
        )
        assert resp.status_code == 200
        assert resp.get_json()["count"] == 0

    def test_history_olaylari_yeni_once_dondurur(self, ctx):
        body = self._create(ctx)
        base = f"{ctx['url']}/{body['schedule_id']}"
        ctx["client"].post(f"{base}/start", headers=ctx["headers"])
        ctx["client"].post(f"{base}/stop", headers=ctx["headers"])

        resp = ctx["client"].get(f"{base}/history", headers=ctx["headers"])
        assert resp.status_code == 200
        data = resp.get_json()
        assert data["count"] == 2
        assert [e["event_type"] for e in data["history"]] == ["stopped", "started"]
        assert isinstance(data["history"][0]["_id"], str)

    def test_notify_ayarini_kaydeder(self, ctx):
        body = self._create(ctx)
        resp = ctx["client"].post(
            f"{ctx['url']}/{body['schedule_id']}/notify",
            json={"enabled": True, "notify_before_minutes": 15},
            headers=ctx["headers"],
        )
        assert resp.status_code == 200
        data = resp.get_json()
        assert data["notify_enabled"] is True
        assert data["notify_before_minutes"] == 15

    def test_notify_varsayilan_aktif(self, ctx):
        body = self._create(ctx)
        resp = ctx["client"].post(
            f"{ctx['url']}/{body['schedule_id']}/notify",
            json={},
            headers=ctx["headers"],
        )
        assert resp.status_code == 200
        assert resp.get_json()["notify_enabled"] is True

    def test_notify_gecersiz_dakika_400(self, ctx):
        body = self._create(ctx)
        for kotu in (-1, "abc", True):
            resp = ctx["client"].post(
                f"{ctx['url']}/{body['schedule_id']}/notify",
                json={"notify_before_minutes": kotu},
                headers=ctx["headers"],
            )
            assert resp.status_code == 400, repr(kotu)

    def test_history_yabanci_plan_404(self, ctx):
        body = self._create(ctx)
        ctx["mongodb"].irrigation_schedules.update_one(
            {"_id": ctx["mongodb"].irrigation_schedules.find_one({})["_id"]},
            {"$set": {"user_id": "baska-kullanici"}},
        )
        resp = ctx["client"].get(
            f"{ctx['url']}/{body['schedule_id']}/history", headers=ctx["headers"]
        )
        assert resp.status_code == 404
