"""``app/devices/service.py`` icin davranis (dal) testleri.

Servis katmani 443 satir / 146 branch ile %59'da kalmisti: cihaz istatistikleri,
tarla tasima, saglik kontrolu, konum/yakinlik hesapları ve farm kapsamlı durum
gecmi dallari hic calistirilmamisti. Bu aile endpoint'ler uzerinden (JWT + gercek
uretim semasi) ilerler; boylece hem route eslemesi hem servis dallari dogrulanir.
"""

from datetime import datetime
from datetime import timedelta

import pytest
from bson import ObjectId

from tests.conftest import auth_headers
from tests.conftest import register_and_login
from tests.conftest import uuid_suffix

DEVICES = "/api/devices"
FARM_DEVICES = "/api/farms/{farm_id}/devices"
FARM_URL = "/api/farms"


@pytest.fixture()
def ctx(client, app, mongodb):
    """Girisli kullanici + uretim semasiyla tarla (farms.user_id)."""
    headers = auth_headers(register_and_login(client))

    farm_resp = client.post(
        FARM_URL,
        json={
            "name": "Deneme Ovasi",
            "city": "Konya",
            "latitude": 37.8746,
            "longitude": 32.4932,
        },
        headers=headers,
    )
    assert farm_resp.status_code in (200, 201), farm_resp.get_json()
    # Tarla **kullanıcıya göre** bulunmalı. Yalnız ada bakmak önceki testlerin
    # bıraktığı tarlayı döndürüyordu; onun kullanıcısı silinmiş olduğu için
    # uç "Kullanıcı bulunamadı" (404) veriyor ve test sıraya bağlı olarak
    # Flask hatasıyla düşüyordu (9.34 ölçümü: tek başına geçer, pakette ERROR).
    yeni_id = farm_resp.get_json().get("farm", {}).get(
        "_id"
    ) or farm_resp.get_json().get("_id")
    farm = (
        mongodb.farms.find_one({"_id": ObjectId(yeni_id)})
        if yeni_id
        else mongodb.farms.find_one({"name": "Deneme Ovasi", "user_id": {"$ne": None}})
    )
    assert farm is not None, "tarla uretilmedi"

    return {
        "client": client,
        "mongodb": mongodb,
        "headers": headers,
        "farm": farm,
        "farm_id": str(farm["_id"]),
        "user_id": farm["user_id"],
    }


def insert_device(mongodb, user_id, farm_id=None, **overrides):
    """Benzersiz device_id ile cihaz ekler (unique index geregi)."""
    doc = {
        "user_id": user_id,
        "farm_id": farm_id,
        "device_id": f"ESP-{uuid_suffix()}",
        "device_name": "Test Cihazi",
        "device_type": "sensor",
        "device_token_hash": "hash",
        "status": "active",
        "last_seen": None,
        "created_at": None,
    }
    doc.update(overrides)
    mongodb.devices.insert_one(doc)
    return doc


def add_reading(mongodb, device_id, **overrides):
    """metadata.device_id ile sensör okumasi ekler."""
    doc = {
        "metadata": {"device_id": device_id},
        "soil_moisture": 30.0,
        "temperature": 22.0,
        "humidity": 55.0,
        "timestamp": datetime.utcnow() - timedelta(minutes=5),
    }
    doc.update(overrides)
    mongodb.sensor_readings.insert_one(doc)
    return doc


class TestRegisterAndList:
    """POST /api/devices/register + GET /api/devices"""

    def test_isimsiz_kayit_400(self, ctx):
        resp = ctx["client"].post(
            f"{DEVICES}/register", json={"location": "A"}, headers=ctx["headers"]
        )
        assert resp.status_code == 400
        assert "device_name" in resp.get_json()["error"]

    def test_kayit_token_ve_belge_uretir(self, ctx):
        resp = ctx["client"].post(
            f"{DEVICES}/register",
            json={"device_name": "Sera 1", "farm_id": ctx["farm_id"]},
            headers=ctx["headers"],
        )
        assert resp.status_code == 201
        body = resp.get_json()
        assert len(body["device_token"]) == 64
        kayit = ctx["mongodb"].devices.find_one({"_id": ObjectId(body["device_id"])})
        assert kayit["status"] == "offline"
        assert kayit["device_token_hash"] != body["device_token"]

    def test_liste_zaman_damgali_ve_ciftlikli_cihaz_dahil(self, ctx):
        now = datetime.utcnow()
        insert_device(
            ctx["mongodb"],
            ctx["user_id"],
            farm_id=ctx["farm_id"],
            last_seen=now,
            created_at=now,
        )
        add_reading(ctx["mongodb"], "yok-x")
        resp = ctx["client"].get(DEVICES, headers=ctx["headers"])
        assert resp.status_code == 200
        body = resp.get_json()
        assert body["count"] >= 1
        cihaz = body["devices"][0]
        assert cihaz["farm_name"] == "Deneme Ovasi"
        assert cihaz["last_seen"].endswith("Z")
        assert cihaz["created_at"].endswith("Z")
        assert cihaz["last_soil_moisture"] is None

    def test_liste_genel_cihaz_ve_okumali_cihaz_dahil(self, ctx):
        cihaz = insert_device(ctx["mongodb"], None, authorized=True, status="online")
        # list_devices okumayi str(_id) ile arar (device_id alaniyla degil)
        add_reading(ctx["mongodb"], str(cihaz["_id"]))
        body = ctx["client"].get(DEVICES, headers=ctx["headers"]).get_json()
        genel = next(d for d in body["devices"] if d["device_id"] == cihaz["device_id"])
        assert genel["farm_name"] is None
        assert genel["last_soil_moisture"] == 30.0
        assert genel["last_temperature"] == 22.0


class TestGetAndUpdateDevice:
    """GET/PATCH /api/devices/<id>"""

    def test_get_gecersiz_id_404(self, ctx):
        resp = ctx["client"].get(f"{DEVICES}/gecersiz", headers=ctx["headers"])
        assert resp.status_code == 404

    def test_get_baskasina_ait_404(self, ctx):
        insert_device(ctx["mongodb"], "baska-kullanici")
        cihaz = ctx["mongodb"].devices.find_one({"user_id": "baska-kullanici"})
        resp = ctx["client"].get(f"{DEVICES}/{cihaz['_id']}", headers=ctx["headers"])
        assert resp.status_code == 404

    def test_get_zaman_damgalarini_serilestirir(self, ctx):
        now = datetime.utcnow()
        cihaz = insert_device(
            ctx["mongodb"],
            ctx["user_id"],
            last_seen=now,
            created_at=now,
            device_token="sifre-lenitesi",
        )
        resp = ctx["client"].get(f"{DEVICES}/{cihaz['_id']}", headers=ctx["headers"])
        assert resp.status_code == 200
        body = resp.get_json()
        assert body["last_seen"].endswith("Z")
        assert body["created_at"].endswith("Z")
        assert "device_token" not in body

    def test_patch_tum_alanlari_gunceller(self, ctx):
        now = datetime.utcnow()
        cihaz = insert_device(
            ctx["mongodb"], ctx["user_id"], last_seen=now, created_at=now
        )
        resp = ctx["client"].patch(
            f"{DEVICES}/{cihaz['_id']}",
            json={
                "device_name": "Yeni Ad  ",
                "location": "   ",
                "farm_id": ctx["farm_id"],
                "status": "ONLINE",
            },
            headers=ctx["headers"],
        )
        assert resp.status_code == 200
        body = resp.get_json()
        assert body["device_name"] == "Yeni Ad"
        assert body["location"] is None
        assert body["farm_id"] == ctx["farm_id"]
        assert body["status"] == "online"
        assert body["last_seen"].endswith("Z")

    def test_patch_giris_olmayan_status_gozardi_edilir(self, ctx):
        cihaz = insert_device(ctx["mongodb"], ctx["user_id"])
        resp = ctx["client"].patch(
            f"{DEVICES}/{cihaz['_id']}",
            json={"status": "bozuk-durum"},
            headers=ctx["headers"],
        )
        assert resp.status_code == 200
        assert resp.get_json()["status"] == "active"

    def test_patch_gecersiz_id_404(self, ctx):
        resp = ctx["client"].patch(
            f"{DEVICES}/xyz", json={"device_name": "x"}, headers=ctx["headers"]
        )
        assert resp.status_code == 404

    def test_patch_bos_govde_guncelleme_yapmaz(self, ctx):
        cihaz = insert_device(ctx["mongodb"], ctx["user_id"], farm_id=ctx["farm_id"])
        resp = ctx["client"].patch(
            f"{DEVICES}/{cihaz['_id']}", json={}, headers=ctx["headers"]
        )
        assert resp.status_code == 200
        assert resp.get_json()["farm_id"] == ctx["farm_id"]

    def test_delete_akisi_ve_tekrar_404(self, ctx):
        cihaz = insert_device(ctx["mongodb"], ctx["user_id"])
        sil = ctx["client"].delete(f"{DEVICES}/{cihaz['_id']}", headers=ctx["headers"])
        assert sil.status_code == 200
        assert ctx["mongodb"].devices.find_one({"_id": cihaz["_id"]}) is None
        tekrar = ctx["client"].delete(
            f"{DEVICES}/{cihaz['_id']}", headers=ctx["headers"]
        )
        assert tekrar.status_code == 404
        assert (
            ctx["client"]
            .delete(f"{DEVICES}/olmayan-id", headers=ctx["headers"])
            .status_code
            == 404
        )


class TestDeviceStats:
    """GET /api/devices/<id>/stats (son 24 saat)"""

    def test_gecersiz_id_404(self, ctx):
        resp = ctx["client"].get(f"{DEVICES}/olmayan/stats", headers=ctx["headers"])
        assert resp.status_code == 404

    def test_okuma_yoksa_ozet_alanlari_yok(self, ctx):
        cihaz = insert_device(ctx["mongodb"], ctx["user_id"])
        resp = ctx["client"].get(
            f"{DEVICES}/{cihaz['_id']}/stats", headers=ctx["headers"]
        )
        assert resp.status_code == 200
        body = resp.get_json()
        assert body["total_readings"] == 0
        assert body["period_hours"] == 24
        assert "soil_moisture" not in body

    def test_okumalar_ort_min_max_hesaplanir(self, ctx):
        cihaz = insert_device(ctx["mongodb"], ctx["user_id"], device_name="Sera")
        add_reading(
            ctx["mongodb"],
            str(cihaz["_id"]),  # device_stats okumayi str(_id) ile arar
            soil_moisture=40.0,
            temperature=30.0,
            humidity=70.0,
            timestamp=datetime.utcnow() - timedelta(minutes=1),
        )
        add_reading(
            ctx["mongodb"],
            str(cihaz["_id"]),  # device_stats okumayi str(_id) ile arar
            soil_moisture=20.0,
            temperature=10.0,
            humidity=30.0,
            timestamp=datetime.utcnow() - timedelta(hours=2),
        )
        # 24 saatlik pencere disindaki kayit sayilmamali
        add_reading(
            ctx["mongodb"],
            str(cihaz["_id"]),  # device_stats okumayi str(_id) ile arar
            timestamp=datetime.utcnow() - timedelta(hours=30),
        )
        body = (
            ctx["client"]
            .get(f"{DEVICES}/{cihaz['_id']}/stats", headers=ctx["headers"])
            .get_json()
        )
        assert body["total_readings"] == 2
        assert body["device_name"] == "Sera"
        assert body["soil_moisture"] == {
            "avg": 30.0,
            "min": 20.0,
            "max": 40.0,
            "latest": 40.0,
        }
        assert body["temperature"]["avg"] == 20.0
        assert body["humidity"]["latest"] == 70.0
        assert body["last_reading_at"].endswith("Z")

    def test_uretim_yazma_anahtari_stats_aramasiyla_ayni(self, ctx):
        """KİLİT: cihazın okuması istatistikte GÖRÜNMELİ (9.25 / P0-14).

        Bu test önce tersini kilitliyordu: "üretim `device_id` (ESP-xxxx)
        anahtarıyla yazar, `device_stats` `str(_id)` ile arar, istatistik
        sessizce boş döner" — yani **hata yeşil yapılmış** bir testti.
        Yazıcı kanonik `str(_id)`'ye hizalandı; şimdi kayıt görünmeli.
        """
        cihaz = insert_device(ctx["mongodb"], ctx["user_id"], farm_id=ctx["farm_id"])
        # Kanonik yazıcı: add_farm_device_reading -> metadata.device_id=str(_id)
        assert (
            ctx["client"]
            .post(
                farm_url(ctx, f"/{cihaz['_id']}/reading"),
                json={"value": 44.0, "sensor_type": "soil_moisture"},
                headers=ctx["headers"],
            )
            .status_code
            == 201
        )
        body = (
            ctx["client"]
            .get(f"{DEVICES}/{cihaz['_id']}/stats", headers=ctx["headers"])
            .get_json()
        )
        assert body["total_readings"] == 1
        assert body["soil_moisture"]["latest"] == 44.0

    def test_degeri_olmayan_okumalar_istatistige_girmez(self, ctx):
        cihaz = insert_device(ctx["mongodb"], ctx["user_id"])
        add_reading(
            ctx["mongodb"],
            str(cihaz["_id"]),  # device_stats okumayi str(_id) ile arar
            soil_moisture=None,
            temperature=None,
            humidity=None,
        )
        body = (
            ctx["client"]
            .get(f"{DEVICES}/{cihaz['_id']}/stats", headers=ctx["headers"])
            .get_json()
        )
        assert body["total_readings"] == 1
        assert body["soil_moisture"]["avg"] is None
        assert body["soil_moisture"]["min"] is None
        assert body["temperature"]["max"] is None
        assert body["humidity"]["latest"] is None

    def test_baskasina_ait_cihaz_404(self, ctx):
        cihaz = insert_device(ctx["mongodb"], "baska-kullanici")
        resp = ctx["client"].get(
            f"{DEVICES}/{cihaz['_id']}/stats", headers=ctx["headers"]
        )
        assert resp.status_code == 404


class TestFarmReassignment:
    """PATCH/DELETE /api/devices/<id>/farm"""

    def test_tasma_bos_alt_govde_400(self, ctx):
        cihaz = insert_device(ctx["mongodb"], ctx["user_id"])
        resp = ctx["client"].patch(
            f"{DEVICES}/{cihaz['_id']}/farm", json={}, headers=ctx["headers"]
        )
        assert resp.status_code == 400
        assert "farm_id" in resp.get_json()["error"]

    def test_tasma_gecersiz_farm_id_400(self, ctx):
        cihaz = insert_device(ctx["mongodb"], ctx["user_id"])
        resp = ctx["client"].patch(
            f"{DEVICES}/{cihaz['_id']}/farm",
            json={"farm_id": "gecersiz"},
            headers=ctx["headers"],
        )
        assert resp.status_code == 400

    def test_tasma_baska_ciftlige_404(self, ctx):
        cihaz = insert_device(ctx["mongodb"], ctx["user_id"])
        resp = ctx["client"].patch(
            f"{DEVICES}/{cihaz['_id']}/farm",
            json={"farm_id": str(ObjectId())},
            headers=ctx["headers"],
        )
        assert resp.status_code == 404

    def test_tasma_ve_cikarma_basari(self, ctx):
        cihaz = insert_device(
            ctx["mongodb"], ctx["user_id"], farm_id=None, field_id="eski-alan"
        )
        tasindi = ctx["client"].patch(
            f"{DEVICES}/{cihaz['_id']}/farm",
            json={"farm_id": ctx["farm_id"]},
            headers=ctx["headers"],
        )
        assert tasindi.status_code == 200
        guncel = ctx["mongodb"].devices.find_one({"_id": cihaz["_id"]})
        assert guncel["farm_id"] == ctx["farm_id"]
        assert guncel["field_id"] is None

        cikarildi = ctx["client"].delete(
            f"{DEVICES}/{cihaz['_id']}/farm", headers=ctx["headers"]
        )
        assert cikarildi.status_code == 200
        guncel = ctx["mongodb"].devices.find_one({"_id": cihaz["_id"]})
        assert guncel["farm_id"] is None
        assert guncel["field_id"] is None

    def test_farm_islemleri_gecersiz_id_404(self, ctx):
        assert (
            ctx["client"]
            .patch(
                f"{DEVICES}/olmayan/farm",
                json={"farm_id": ctx["farm_id"]},
                headers=ctx["headers"],
            )
            .status_code
            == 404
        )
        assert (
            ctx["client"]
            .delete(f"{DEVICES}/olmayan/farm", headers=ctx["headers"])
            .status_code
            == 404
        )


class TestLegacyStatusPaths:
    """GET/PATCH /api/devices/<id>/status + /status-history"""

    def test_status_guncelleme_gecersiz_id_404(self, ctx):
        assert (
            ctx["client"]
            .patch(
                f"{DEVICES}/olmayan/status",
                json={"status": "online"},
                headers=ctx["headers"],
            )
            .status_code
            == 404
        )
        assert (
            ctx["client"]
            .get(f"{DEVICES}/olmayan/status", headers=ctx["headers"])
            .status_code
            == 404
        )
        assert (
            ctx["client"]
            .get(f"{DEVICES}/olmayan/status-history", headers=ctx["headers"])
            .status_code
            == 404
        )

    def test_status_guncelleme_alt_govde_400(self, ctx):
        cihaz = insert_device(ctx["mongodb"], ctx["user_id"])
        resp = ctx["client"].patch(
            f"{DEVICES}/{cihaz['_id']}/status", json={}, headers=ctx["headers"]
        )
        assert resp.status_code == 400

    def test_status_guncelleme_ve_oku(self, ctx):
        cihaz = insert_device(ctx["mongodb"], ctx["user_id"], status="offline")
        guncelle = ctx["client"].patch(
            f"{DEVICES}/{cihaz['_id']}/status",
            json={"status": "maintenance"},
            headers=ctx["headers"],
        )
        assert guncelle.status_code == 200
        assert guncelle.get_json()["status"] == "maintenance"
        assert ctx["mongodb"].devices.find_one({"_id": cihaz["_id"]})["status"] == (
            "maintenance"
        )

        oku = ctx["client"].get(
            f"{DEVICES}/{cihaz['_id']}/status", headers=ctx["headers"]
        )
        assert oku.status_code == 200
        assert oku.get_json()["status"] == "maintenance"

    def test_status_gecmisi_tarihleri_serilestirir(self, ctx):
        cihaz = insert_device(ctx["mongodb"], ctx["user_id"])
        simdiler = datetime.utcnow()
        ctx["mongodb"].device_status_history.insert_many(
            [
                {
                    "device_id": str(cihaz["_id"]),
                    "old_status": "offline",
                    "new_status": "online",
                    "changed_at": simdiler,
                },
                {
                    "device_id": str(cihaz["_id"]),
                    "old_status": None,
                    "new_status": "offline",
                },
                {"device_id": "ilgisiz-kayit"},
            ]
        )
        resp = ctx["client"].get(
            f"{DEVICES}/{cihaz['_id']}/status-history", headers=ctx["headers"]
        )
        assert resp.status_code == 200
        body = resp.get_json()
        assert body["count"] == 2
        assert body["history"][0]["changed_at"].endswith("Z")
        assert "changed_at" not in body["history"][1]

    def test_status_gecmisi_bos(self, ctx):
        cihaz = insert_device(ctx["mongodb"], ctx["user_id"])
        body = (
            ctx["client"]
            .get(f"{DEVICES}/{cihaz['_id']}/status-history", headers=ctx["headers"])
            .get_json()
        )
        assert body == {"count": 0, "history": []}


class TestDeviceHealth:
    """GET /api/devices/<id>/health"""

    def _health(self, ctx, cihaz_id):
        resp = ctx["client"].get(f"{DEVICES}/{cihaz_id}/health", headers=ctx["headers"])
        assert resp.status_code == 200
        return resp.get_json()

    def test_gecersiz_id_404(self, ctx):
        assert (
            ctx["client"]
            .get(f"{DEVICES}/olmayan/health", headers=ctx["headers"])
            .status_code
            == 404
        )

    @pytest.mark.parametrize(
        "durum,saglik",
        [
            ("inactive", "inactive"),
            ("offline", "offline"),
            ("maintenance", "maintenance"),
        ],
    )
    def test_durum_sagliga_yansir(self, ctx, durum, saglik):
        cihaz = insert_device(ctx["mongodb"], ctx["user_id"], status=durum)
        assert self._health(ctx, cihaz["_id"])["health"] == saglik

    def test_batarya_dusukse_kritik(self, ctx):
        cihaz = insert_device(
            ctx["mongodb"], ctx["user_id"], status="active", battery_level=15
        )
        body = self._health(ctx, cihaz["_id"])
        assert body["health"] == "critical"
        assert body["battery_level"] == 15

    def test_batarya_dusuk_ama_zaten_offline(self, ctx):
        cihaz = insert_device(
            ctx["mongodb"], ctx["user_id"], status="offline", battery_level=5
        )
        assert self._health(ctx, cihaz["_id"])["health"] == "offline"

    def test_batarya_alani_yoksa_varsayilan_yuksek(self, ctx):
        cihaz = insert_device(ctx["mongodb"], ctx["user_id"])
        ctx["mongodb"].devices.update_one(
            {"_id": cihaz["_id"]}, {"$unset": {"battery_level": ""}}
        )
        body = self._health(ctx, cihaz["_id"])
        assert body["health"] == "healthy"
        assert body["battery_level"] == 100

    @pytest.mark.parametrize("deger", ["bilinmiyor", None])
    def test_batarya_sayisal_degilse_cokmez(self, ctx, deger):
        """Duz (legacy) yolda battery_level null/metin olabilir.

        Farm-kapsamli yol (``farm_device_health``) bu karsilastirmayi
        ``isinstance`` ile koruyordu; duz yol korumasizdi ve satir 348'de
        ``TypeError: '<' not supported`` ile 500 uretiyordu.
        """
        cihaz = insert_device(ctx["mongodb"], ctx["user_id"], status="active")
        ctx["mongodb"].devices.update_one(
            {"_id": cihaz["_id"]}, {"$set": {"battery_level": deger}}
        )
        body = self._health(ctx, cihaz["_id"])
        assert body["health"] == "healthy"
        assert body["battery_level"] == deger

    def test_durum_alani_yoksa_bilinmeyen(self, ctx):
        cihaz = insert_device(ctx["mongodb"], ctx["user_id"])
        ctx["mongodb"].devices.update_one(
            {"_id": cihaz["_id"]}, {"$unset": {"status": ""}}
        )
        body = self._health(ctx, cihaz["_id"])
        assert body["status"] == "unknown"
        assert body["last_reading"] is None

    def test_son_okuma_zaman_damgasi(self, ctx):
        cihaz = insert_device(ctx["mongodb"], ctx["user_id"])
        # Kanonik cihaz kimligi = str(_id) (uretim yazicisi ile ayni)
        add_reading(ctx["mongodb"], str(cihaz["_id"]))
        assert self._health(ctx, cihaz["_id"])["last_reading"].endswith("Z")


def farm_url(ctx, path=""):
    """Farm kapsamlı cihaz endpoint'i URL'i uretir."""
    return FARM_DEVICES.format(farm_id=ctx["farm_id"]) + path


class TestCreateFarmDevice:
    """POST /api/farms/<farm_id>/devices"""

    def test_gecersiz_farm_id_404(self, ctx):
        resp = ctx["client"].post(
            FARM_DEVICES.format(farm_id="gecersiz"),
            json={"name": "X", "device_type": "sensor"},
            headers=ctx["headers"],
        )
        assert resp.status_code == 404

    def test_baska_ciftlige_404(self, ctx):
        resp = ctx["client"].post(
            FARM_DEVICES.format(farm_id=str(ObjectId())),
            json={"name": "X", "device_type": "sensor"},
            headers=ctx["headers"],
        )
        assert resp.status_code == 404

    def test_name_ve_tur_zorunlu(self, ctx):
        eksik = ctx["client"].post(
            farm_url(ctx), json={"name": "Sadece ad"}, headers=ctx["headers"]
        )
        assert eksik.status_code == 400
        assert (
            ctx["client"]
            .post(
                farm_url(ctx),
                json={"device_type": "sensor"},
                headers=ctx["headers"],
            )
            .status_code
            == 400
        )

    def test_device_name_alani_ad_yerine_gecer(self, ctx):
        resp = ctx["client"].post(
            farm_url(ctx),
            json={"device_name": "Alias Ad", "device_type": "valve"},
            headers=ctx["headers"],
        )
        assert resp.status_code == 201
        kayit = ctx["mongodb"].devices.find_one(
            {"_id": ObjectId(resp.get_json()["device_id"])}
        )
        assert kayit["device_name"] == "Alias Ad"
        assert kayit["farm_id"] == ctx["farm_id"]
        assert kayit["status"] == "offline"

    def test_used_device_id_409(self, ctx):
        """Kullanılmış device_id reddedilmeli; ikinci kayıt oluşmamalı."""
        govde = {"name": "A", "device_type": "sensor", "device_id": "ESP-TEK"}
        ilk = ctx["client"].post(farm_url(ctx), json=govde, headers=ctx["headers"])
        assert ilk.status_code == 201, ilk.get_data(as_text=True)

        sayi = ctx["mongodb"].devices.count_documents({"device_id": "ESP-TEK"})

        tekrar = ctx["client"].post(farm_url(ctx), json=govde, headers=ctx["headers"])
        assert tekrar.status_code == 409, tekrar.get_data(as_text=True)
        assert tekrar.get_json().get("error"), "çakışma hata mesajı taşımalı"

        sonra = ctx["mongodb"].devices.count_documents({"device_id": "ESP-TEK"})
        assert sonra == sayi, f"duplicate kaydı oluştu: {sayi} -> {sonra}"


class TestListFarmDevices:
    """GET /api/farms/<farm_id>/devices"""

    def test_gecersiz_farm_404(self, ctx):
        assert (
            ctx["client"]
            .get(FARM_DEVICES.format(farm_id="yok"), headers=ctx["headers"])
            .status_code
            == 404
        )

    def test_baska_ciftlige_404(self, ctx):
        assert (
            ctx["client"]
            .get(FARM_DEVICES.format(farm_id=str(ObjectId())), headers=ctx["headers"])
            .status_code
            == 404
        )

    def test_liste_okuma_ve_tarihler_islenir(self, ctx):
        now = datetime.utcnow()
        insert_device(
            ctx["mongodb"],
            ctx["user_id"],
            farm_id=ctx["farm_id"],
            last_seen=now,
            created_at=now,
        )
        add_reading(ctx["mongodb"], "uyusmayan-id")
        body = ctx["client"].get(farm_url(ctx), headers=ctx["headers"]).get_json()
        assert body["count"] == 1
        cihaz = body["devices"][0]
        assert cihaz["last_soil_moisture"] is None
        assert cihaz["last_temperature"] is None
        assert cihaz["last_seen"].endswith("Z")
        assert cihaz["created_at"].endswith("Z")

    def test_liste_okumali_cihazlar(self, ctx):
        cihaz = insert_device(ctx["mongodb"], ctx["user_id"], farm_id=ctx["farm_id"])
        # Kanonik kimlik = str(_id); `device_id` alanı olmayan cihazda da aynı
        add_reading(ctx["mongodb"], str(cihaz["_id"]), soil_moisture=12.5)
        kimliksiz = insert_device(
            ctx["mongodb"], ctx["user_id"], farm_id=ctx["farm_id"]
        )
        ctx["mongodb"].devices.update_one(
            {"_id": kimliksiz["_id"]}, {"$unset": {"device_id": ""}}
        )
        add_reading(ctx["mongodb"], str(kimliksiz["_id"]), soil_moisture=99.0)
        body = ctx["client"].get(farm_url(ctx), headers=ctx["headers"]).get_json()
        assert body["count"] == 2
        nemeler = {d["last_soil_moisture"] for d in body["devices"]}
        assert nemeler == {12.5, 99.0}

    def test_baska_ciftligin_cihazi_gorunmez(self, ctx):
        insert_device(ctx["mongodb"], ctx["user_id"], farm_id=str(ObjectId()))
        body = ctx["client"].get(farm_url(ctx), headers=ctx["headers"]).get_json()
        assert body == {"count": 0, "devices": []}


class TestFarmDeviceCrud:
    """GET/PUT/DELETE /api/farms/<farm_id>/devices/<device_id>"""

    def test_get_gecersiz_id_404(self, ctx):
        assert (
            ctx["client"]
            .get(farm_url(ctx, "/olmayan"), headers=ctx["headers"])
            .status_code
            == 404
        )

    def test_get_farm_disindaki_cihaz_404(self, ctx):
        cihaz = insert_device(ctx["mongodb"], ctx["user_id"], farm_id=None)
        assert (
            ctx["client"]
            .get(farm_url(ctx, f"/{cihaz['_id']}"), headers=ctx["headers"])
            .status_code
            == 404
        )

    def test_get_tarihleri_serilestirir(self, ctx):
        now = datetime.utcnow()
        cihaz = insert_device(
            ctx["mongodb"],
            ctx["user_id"],
            farm_id=ctx["farm_id"],
            last_seen=now,
            created_at=now,
        )
        body = (
            ctx["client"]
            .get(farm_url(ctx, f"/{cihaz['_id']}"), headers=ctx["headers"])
            .get_json()
        )
        assert body["last_seen"].endswith("Z")
        assert body["created_at"].endswith("Z")

    def test_put_tum_alanlari_gunceller(self, ctx):
        cihaz = insert_device(
            ctx["mongodb"],
            ctx["user_id"],
            farm_id=ctx["farm_id"],
            last_seen=datetime.utcnow(),
        )
        resp = ctx["client"].put(
            farm_url(ctx, f"/{cihaz['_id']}"),
            json={
                "name": "Ad A",
                "device_type": "valve",
                "status": "maintenance",
            },
            headers=ctx["headers"],
        )
        assert resp.status_code == 200
        body = resp.get_json()
        assert body["device_name"] == "Ad A"
        assert body["device_type"] == "valve"
        assert body["status"] == "maintenance"
        assert body["last_seen"].endswith("Z")

    def test_put_device_name_name_alanini_ezer(self, ctx):
        cihaz = insert_device(ctx["mongodb"], ctx["user_id"], farm_id=ctx["farm_id"])
        body = (
            ctx["client"]
            .put(
                farm_url(ctx, f"/{cihaz['_id']}"),
                json={"name": "Ilk", "device_name": "Ikinci"},
                headers=ctx["headers"],
            )
            .get_json()
        )
        assert body["device_name"] == "Ikinci"

    def test_put_bos_govde_guncellemez(self, ctx):
        cihaz = insert_device(
            ctx["mongodb"], ctx["user_id"], farm_id=ctx["farm_id"], status="offline"
        )
        body = (
            ctx["client"]
            .put(farm_url(ctx, f"/{cihaz['_id']}"), json={}, headers=ctx["headers"])
            .get_json()
        )
        assert body["status"] == "offline"

    def test_put_gecersiz_id_404(self, ctx):
        assert (
            ctx["client"]
            .put(farm_url(ctx, "/olmayan"), json={"name": "x"}, headers=ctx["headers"])
            .status_code
            == 404
        )

    def test_delete_akisi(self, ctx):
        cihaz = insert_device(ctx["mongodb"], ctx["user_id"], farm_id=ctx["farm_id"])
        silinen = ctx["client"].delete(
            farm_url(ctx, f"/{cihaz['_id']}"), headers=ctx["headers"]
        )
        assert silinen.status_code == 200
        assert ctx["mongodb"].devices.find_one({"_id": cihaz["_id"]}) is None
        assert (
            ctx["client"]
            .delete(farm_url(ctx, f"/{cihaz['_id']}"), headers=ctx["headers"])
            .status_code
            == 404
        )

    def test_delete_gecersiz_id_404(self, ctx):
        assert (
            ctx["client"]
            .delete(farm_url(ctx, "/olmayan"), headers=ctx["headers"])
            .status_code
            == 404
        )


class TestDeviceLocation:
    """PATCH /api/farms/<farm_id>/devices/<device_id>/location"""

    def _patch(self, ctx, cihaz_id, govde):
        return ctx["client"].patch(
            farm_url(ctx, f"/{cihaz_id}/location"),
            json=govde,
            headers=ctx["headers"],
        )

    def _cihaz(self, ctx):
        return insert_device(ctx["mongodb"], ctx["user_id"], farm_id=ctx["farm_id"])

    def test_gecersiz_id_404(self, ctx):
        assert self._patch(ctx, "olmayan", {"latitude": 10}).status_code == 404

    def test_farm_disindaki_cihaz_404(self, ctx):
        cihaz = insert_device(ctx["mongodb"], ctx["user_id"], farm_id=None)
        assert self._patch(ctx, cihaz["_id"], {"latitude": 10}).status_code == 404

    def test_metin_koordinat_400(self, ctx):
        cihaz = self._cihaz(ctx)
        resp = self._patch(ctx, cihaz["_id"], {"latitude": "kuzey"})
        assert resp.status_code == 400
        assert "latitude" in resp.get_json()["error"]

    def test_sinir_disi_enlem_400(self, ctx):
        cihaz = self._cihaz(ctx)
        assert self._patch(ctx, cihaz["_id"], {"latitude": 95}).status_code == 400

    def test_metin_boylam_400(self, ctx):
        cihaz = self._cihaz(ctx)
        resp = self._patch(ctx, cihaz["_id"], {"longitude": "dogu"})
        assert resp.status_code == 400
        assert "longitude" in resp.get_json()["error"]

    def test_sinir_disi_boylam_400(self, ctx):
        """Boylam 180° dışında reddedilmeli; kayıt DOKUNULMAMALI kalmalı."""
        cihaz = self._cihaz(ctx)
        once = ctx["mongodb"].devices.find_one({"_id": cihaz["_id"]})
        resp = self._patch(ctx, cihaz["_id"], {"longitude": 200})
        assert resp.status_code == 400, resp.get_data(as_text=True)
        assert resp.get_json().get("error"), "hata mesajı dönmeli"

        # Konum hic set edilmemis olabilir; alan yoksa None kiyaslanir.
        sonra = ctx["mongodb"].devices.find_one({"_id": cihaz["_id"]})
        assert sonra.get("longitude") == once.get(
            "longitude"
        ), "reddedilen güncelleme kalıcı olmamalı"

    def test_koordinat_yoksa_400(self, ctx):
        cihaz = self._cihaz(ctx)
        assert self._patch(ctx, cihaz["_id"], {}).status_code == 400

    def test_tek_koordinat_guncellenir(self, ctx):
        cihaz = self._cihaz(ctx)
        body = self._patch(ctx, cihaz["_id"], {"latitude": 37.87}).get_json()
        assert body["latitude"] == 37.87
        assert "longitude" not in body

    def test_iki_koordinat_guncellenir(self, ctx):
        cihaz = self._cihaz(ctx)
        body = self._patch(
            ctx, cihaz["_id"], {"latitude": "37.87", "longitude": "32.49"}
        ).get_json()
        assert body["latitude"] == 37.87
        assert body["longitude"] == 32.49


class TestNearbyDevices:
    """GET /api/farms/<farm_id>/devices/nearby"""

    URL = FARM_DEVICES.format(farm_id="{farm_id}") + "/nearby"

    def _get(self, ctx, query=None, params=None):
        url = self.URL.format(farm_id=ctx["farm_id"])
        return ctx["client"].get(
            url, json=query, query_string=params, headers=ctx["headers"]
        )

    def test_gecersiz_farm_404(self, ctx):
        assert (
            ctx["client"]
            .get(
                FARM_DEVICES.format(farm_id="yok") + "/nearby",
                json={"latitude": 1, "longitude": 1},
                headers=ctx["headers"],
            )
            .status_code
            == 404
        )

    def test_baska_ciftlige_404(self, ctx):
        assert (
            ctx["client"]
            .get(
                FARM_DEVICES.format(farm_id=str(ObjectId())) + "/nearby",
                json={"latitude": 1, "longitude": 1},
                headers=ctx["headers"],
            )
            .status_code
            == 404
        )

    def test_koordinat_exikse_400(self, ctx):
        assert self._get(ctx, query={}).status_code == 400

    def test_koordinat_metinse_400(self, ctx):
        assert (
            self._get(ctx, query={"latitude": "kuzey", "longitude": "dogu"}).status_code
            == 400
        )

    def test_yakin_cihaz_mesafe_ile_doner(self, ctx):
        insert_device(
            ctx["mongodb"],
            ctx["user_id"],
            farm_id=ctx["farm_id"],
            latitude=37.8746,
            longitude=32.4932,
        )
        body = self._get(
            ctx, query={"latitude": 37.8746, "longitude": 32.4932}
        ).get_json()
        assert body["count"] == 1
        assert body["devices"][0]["distance_km"] == 0.0

    def test_uzak_cihaz_listede_yok(self, ctx):
        insert_device(
            ctx["mongodb"],
            ctx["user_id"],
            farm_id=ctx["farm_id"],
            latitude=39.92,
            longitude=32.85,
        )
        body = self._get(
            ctx,
            query={"latitude": 37.8746, "longitude": 32.4932, "radius_km": 5},
        ).get_json()
        assert body == {"count": 0, "devices": []}

    def test_bozuk_koordinatli_cihaz_atlanir(self, ctx):
        insert_device(
            ctx["mongodb"],
            ctx["user_id"],
            farm_id=ctx["farm_id"],
            latitude="kuzey",
            longitude=32.4932,
        )
        assert (
            self._get(
                ctx, query={"latitude": 37.8746, "longitude": 32.4932}
            ).get_json()["count"]
            == 0
        )

    def test_boylami_exik_cihaz_atlanir(self, ctx):
        insert_device(
            ctx["mongodb"],
            ctx["user_id"],
            farm_id=ctx["farm_id"],
            latitude=37.8746,
        )
        assert (
            self._get(
                ctx, query={"latitude": 37.8746, "longitude": 32.4932}
            ).get_json()["count"]
            == 0
        )

    def test_query_string_ilede_calisir(self, ctx):
        insert_device(
            ctx["mongodb"],
            ctx["user_id"],
            farm_id=ctx["farm_id"],
            latitude=37.88,
            longitude=32.5,
        )
        body = self._get(
            ctx,
            params={"latitude": "37.8746", "longitude": "32.4932", "radius_km": "10"},
        ).get_json()
        assert body["count"] == 1


class TestFarmDeviceHealth:
    """GET /api/farms/<farm_id>/devices/<device_id>/health"""

    def _health(self, ctx, cihaz_id):
        return ctx["client"].get(
            farm_url(ctx, f"/{cihaz_id}/health"), headers=ctx["headers"]
        )

    def _cihaz(self, ctx, **overrides):
        return insert_device(
            ctx["mongodb"], ctx["user_id"], farm_id=ctx["farm_id"], **overrides
        )

    def test_gecersiz_id_404(self, ctx):
        assert self._health(ctx, "olmayan").status_code == 404

    def test_farm_disindaki_cihaz_404(self, ctx):
        cihaz = insert_device(ctx["mongodb"], ctx["user_id"], farm_id=None)
        assert self._health(ctx, cihaz["_id"]).status_code == 404

    @pytest.mark.parametrize(
        "durum,saglik",
        [
            ("inactive", "inactive"),
            ("offline", "offline"),
            ("maintenance", "maintenance"),
        ],
    )
    def test_durum_sagliga_yansir(self, ctx, durum, saglik):
        cihaz = self._cihaz(ctx, status=durum)
        body = self._health(ctx, cihaz["_id"]).get_json()
        assert body["health"] == saglik
        assert body["status"] == durum

    def test_batarya_dusukse_kritik(self, ctx):
        cihaz = self._cihaz(ctx, battery_level=10)
        assert self._health(ctx, cihaz["_id"]).get_json()["health"] == "critical"

    def test_batarya_dusuk_ama_durum_offline(self, ctx):
        cihaz = self._cihaz(ctx, status="offline", battery_level=10)
        assert self._health(ctx, cihaz["_id"]).get_json()["health"] == "offline"

    def test_batarya_sayisal_degilse_kontrol_atlanir(self, ctx):
        cihaz = self._cihaz(ctx, battery_level="bilinmiyor")
        body = self._health(ctx, cihaz["_id"]).get_json()
        assert body["health"] == "healthy"
        assert body["battery_level"] == "bilinmiyor"

    def test_device_id_yoksa_str_id_ile_aranir(self, ctx):
        cihaz = self._cihaz(ctx)
        ctx["mongodb"].devices.update_one(
            {"_id": cihaz["_id"]}, {"$unset": {"device_id": ""}}
        )
        add_reading(ctx["mongodb"], str(cihaz["_id"]))
        assert self._health(ctx, cihaz["_id"]).get_json()["last_reading"] is not None

    def test_bilinmeyen_durum_ve_son_okuma(self, ctx):
        cihaz = self._cihaz(ctx, status=None)
        add_reading(ctx["mongodb"], str(cihaz["_id"]))
        body = self._health(ctx, cihaz["_id"]).get_json()
        assert body["status"] == "unknown"
        assert body["health"] == "healthy"
        assert body["last_reading"].endswith("Z")

    def test_okumasiz_cihazda_son_okuma_none(self, ctx):
        cihaz = self._cihaz(ctx)
        assert self._health(ctx, cihaz["_id"]).get_json()["last_reading"] is None

    def test_tarihsiz_okuma_son_okuma_none(self, ctx):
        cihaz = self._cihaz(ctx)
        add_reading(ctx["mongodb"], str(cihaz["_id"]), timestamp=None)
        assert self._health(ctx, cihaz["_id"]).get_json()["last_reading"] is None


class TestFarmDeviceReading:
    """POST /api/farms/<farm_id>/devices/<device_id>/reading"""

    def _post(self, ctx, cihaz_id, govde):
        return ctx["client"].post(
            farm_url(ctx, f"/{cihaz_id}/reading"), json=govde, headers=ctx["headers"]
        )

    def _cihaz(self, ctx, **overrides):
        return insert_device(
            ctx["mongodb"], ctx["user_id"], farm_id=ctx["farm_id"], **overrides
        )

    def test_gecersiz_id_404(self, ctx):
        assert self._post(ctx, "olmayan", {"value": 1}).status_code == 404

    def test_farm_disindaki_cihaz_404(self, ctx):
        cihaz = insert_device(ctx["mongodb"], ctx["user_id"], farm_id=None)
        assert self._post(ctx, cihaz["_id"], {"value": 1}).status_code == 404

    def test_value_alani_zorunlu(self, ctx):
        cihaz = self._cihaz(ctx)
        resp = self._post(ctx, cihaz["_id"], {"sensor_type": "soil"})
        assert resp.status_code == 400
        assert "value" in resp.get_json()["error"]

    def test_sifir_deger_silinmis_sayilmaz(self, ctx):
        cihaz = self._cihaz(ctx)
        resp = self._post(
            ctx, cihaz["_id"], {"value": 0, "sensor_type": "soil_moisture"}
        )
        assert resp.status_code == 201
        okuma = ctx["mongodb"].sensor_readings.find_one(
            {"metadata.device_id": str(cihaz["_id"])}
        )
        assert okuma["soil_moisture"] == 0

    def test_okuma_kaydedilir_ve_last_seen_guncellenir(self, ctx):
        cihaz = self._cihaz(ctx)
        resp = self._post(
            ctx, cihaz["_id"], {"value": 21.5, "sensor_type": "temperature"}
        )
        assert resp.status_code == 201
        okuma = ctx["mongodb"].sensor_readings.find_one(
            {"metadata.device_id": str(cihaz["_id"])}
        )
        assert okuma is not None, "okuma sensor_readings'e yazilmadi"
        # TEK ŞEMA (9.25 / P0-14): geniş satır + metadata. `value`/`sensor_type`
        # ayrı alanları KAYBOLDU — okuyan taraf (`device_stats`) düz alan
        # bekliyordu, bu yüzden istatistikler null dönüyordu.
        assert okuma["temperature"] == 21.5
        assert "value" not in okuma, "ölü şema alanı geri gelmemeli"
        assert "sensor_type" not in okuma, "ölü şema alanı geri gelmemeli"
        assert okuma["metadata"]["user_id"] == ctx["user_id"]
        assert okuma["soil_moisture"] is None
        kayit = ctx["mongodb"].devices.find_one({"_id": cihaz["_id"]})
        assert isinstance(kayit["last_seen"], datetime)

    def test_yazilan_okuma_istatistikte_gorunur(self, ctx):
        """P0-14'ün kilit testi: yazılan okuma istatistikte de görünmeli.

        Önceki hâlde kayıt yazılıyor, `total_readings` 1 bulunuyor, ama
        `soil_moisture` null dönüyordu — sessiz veri kaybı. Sonra ikinci
        yüz açıldı: yazar `device_id` ("ESP-xxx"), okuyan `str(_id)` arıyordu.
        """
        cihaz = self._cihaz(ctx)
        assert (
            self._post(
                ctx, cihaz["_id"], {"value": 42.0, "sensor_type": "soil_moisture"}
            ).status_code
            == 201
        )
        # Kanonik kimlik: metadata.device_id == str(cihaz["_id"])
        okuma = ctx["mongodb"].sensor_readings.find_one(
            {"metadata.device_id": str(cihaz["_id"])}
        )
        assert okuma is not None, "okuma kanonik cihaz kimligiyle yazilmadi"
        stats = (
            ctx["client"]
            .get(f"/api/devices/{cihaz['_id']}/stats", headers=ctx["headers"])
            .get_json()
        )
        assert stats["total_readings"] == 1
        assert stats["soil_moisture"]["avg"] == 42.0
        assert stats["soil_moisture"]["latest"] == 42.0

    def test_sensor_type_verilirse_saklanir(self, ctx):
        cihaz = self._cihaz(ctx)
        self._post(ctx, cihaz["_id"], {"value": 42, "sensor_type": "temperature"})
        okuma = ctx["mongodb"].sensor_readings.find_one(
            {"metadata.device_id": str(cihaz["_id"])}
        )
        assert okuma["temperature"] == 42

    def test_gecersiz_sensor_type_400(self, ctx):
        """Kanonik şema dışı tür sessizce kaydedilmemeli."""
        cihaz = self._cihaz(ctx)
        resp = self._post(ctx, cihaz["_id"], {"value": 1, "sensor_type": "ph"})
        assert resp.status_code == 400
        assert "sensor_type" in resp.get_json()["error"]
        assert (
            ctx["mongodb"].sensor_readings.count_documents(
                {"metadata.device_id": str(cihaz["_id"])}
            )
            == 0
        )

    def test_sayisal_olmayan_deger_400(self, ctx):
        cihaz = self._cihaz(ctx)
        resp = self._post(
            ctx, cihaz["_id"], {"value": "yok", "sensor_type": "temperature"}
        )
        assert resp.status_code == 400

    def test_device_id_yoksa_str_id_yazilir(self, ctx):
        cihaz = self._cihaz(ctx)
        ctx["mongodb"].devices.update_one(
            {"_id": cihaz["_id"]}, {"$unset": {"device_id": ""}}
        )
        assert (
            self._post(
                ctx,
                cihaz["_id"],
                {"value": 7, "sensor_type": "temperature"},
            ).status_code
            == 201
        )
        assert (
            ctx["mongodb"].sensor_readings.find_one(
                {"metadata.device_id": str(cihaz["_id"])}
            )
            is not None
        )


class TestFarmDeviceStatusFlow:
    """PATCH + GET /api/farms/<farm_id>/devices/<device_id>/status(-history)"""

    def _patch(self, ctx, cihaz_id, govde):
        return ctx["client"].patch(
            farm_url(ctx, f"/{cihaz_id}/status"), json=govde, headers=ctx["headers"]
        )

    def _history(self, ctx, cihaz_id):
        return ctx["client"].get(
            farm_url(ctx, f"/{cihaz_id}/status-history"), headers=ctx["headers"]
        )

    def _cihaz(self, ctx, **overrides):
        return insert_device(
            ctx["mongodb"], ctx["user_id"], farm_id=ctx["farm_id"], **overrides
        )

    def test_patch_gecersiz_id_404(self, ctx):
        assert self._patch(ctx, "olmayan", {"status": "online"}).status_code == 404

    def test_patch_farm_disindaki_cihaz_404(self, ctx):
        cihaz = insert_device(ctx["mongodb"], ctx["user_id"], farm_id=None)
        assert self._patch(ctx, cihaz["_id"], {"status": "online"}).status_code == 404

    def test_status_alani_eksik_400(self, ctx):
        cihaz = self._cihaz(ctx)
        resp = self._patch(ctx, cihaz["_id"], {})
        assert resp.status_code == 400
        assert "status" in resp.get_json()["error"]

    def test_gecersiz_status_400(self, ctx):
        cihaz = self._cihaz(ctx)
        resp = self._patch(ctx, cihaz["_id"], {"status": "patladi"})
        assert resp.status_code == 400
        assert "status" in resp.get_json()["error"]

    def test_gecerli_status_gecmis_uyatir(self, ctx):
        cihaz = self._cihaz(ctx, status="active")
        resp = self._patch(ctx, cihaz["_id"], {"status": "maintenance"})
        assert resp.status_code == 200
        assert resp.get_json()["status"] == "maintenance"
        assert (
            ctx["mongodb"].devices.find_one({"_id": cihaz["_id"]})["status"]
            == "maintenance"
        )
        gecmis = ctx["mongodb"].device_status_history.find_one(
            {"device_id": str(cihaz["_id"])}
        )
        assert gecmis is not None, "durum gecmisi yazilmadi"
        assert gecmis["old_status"] == "active"
        assert gecmis["new_status"] == "maintenance"
        assert isinstance(gecmis["changed_at"], datetime)

    def test_history_gecersiz_id_404(self, ctx):
        assert self._history(ctx, "olmayan").status_code == 404

    def test_history_farm_disindaki_cihaz_404(self, ctx):
        cihaz = insert_device(ctx["mongodb"], ctx["user_id"], farm_id=None)
        assert self._history(ctx, cihaz["_id"]).status_code == 404

    def test_history_bos_liste_doner(self, ctx):
        cihaz = self._cihaz(ctx)
        assert self._history(ctx, cihaz["_id"]).get_json() == {
            "count": 0,
            "history": [],
        }

    def test_history_tarihleri_serilestirir(self, ctx):
        cihaz = self._cihaz(ctx)
        ctx["mongodb"].device_status_history.insert_many(
            [
                {
                    "device_id": str(cihaz["_id"]),
                    "old_status": "active",
                    "new_status": "offline",
                    "changed_at": datetime.utcnow(),
                },
                {
                    "device_id": str(cihaz["_id"]),
                    "old_status": None,
                    "new_status": "active",
                    "changed_at": None,
                },
            ]
        )
        body = self._history(ctx, cihaz["_id"]).get_json()
        assert body["count"] == 2
        assert all(isinstance(h["_id"], str) for h in body["history"])
        tarihliler = [h for h in body["history"] if h["changed_at"] is not None]
        assert len(tarihliler) == 1
        assert tarihliler[0]["changed_at"].endswith("Z")
        assert tarihliler[0]["new_status"] == "offline"


class TestGecerliOidKayitYok:
    """Gecerli ObjectId ama belge yok: kalan 404 dallari (update/tasma/saglik)."""

    @pytest.mark.parametrize(
        "yontem,ek,govde",
        [
            ("patch", "", {"device_name": "yok"}),
            ("patch", "/farm", {"farm_id": "000000000000000000000000"}),
            ("delete", "/farm", None),
            ("patch", "/status", {"status": "online"}),
            ("get", "/status", None),
            ("get", "/status-history", None),
            ("get", "/health", None),
        ],
    )
    def test_duz_yollar_kayit_yoksa_404(self, ctx, yontem, ek, govde):
        yok_oid = str(ObjectId())
        govde_param = {"json": govde} if govde is not None else {}
        resp = getattr(ctx["client"], yontem)(
            f"{DEVICES}/{yok_oid}{ek}", headers=ctx["headers"], **govde_param
        )
        assert resp.status_code == 404, f"{yontem} {ek}"

    def test_farm_put_kayit_yoksa_404(self, ctx):
        yok_oid = str(ObjectId())
        assert (
            ctx["client"]
            .put(
                farm_url(ctx, f"/{yok_oid}"),
                json={"name": "yok"},
                headers=ctx["headers"],
            )
            .status_code
            == 404
        )

    def test_get_tarihsiz_cihazda_serilestirme_atlanir(self, ctx):
        cihaz = insert_device(ctx["mongodb"], ctx["user_id"])
        body = (
            ctx["client"]
            .get(f"{DEVICES}/{cihaz['_id']}", headers=ctx["headers"])
            .get_json()
        )
        assert body["_id"] == str(cihaz["_id"])
        assert body["last_seen"] is None
        assert body["created_at"] is None

    def test_get_farm_cihaz_tarihsiz_serilestirme_atlanir(self, ctx):
        cihaz = insert_device(ctx["mongodb"], ctx["user_id"], farm_id=ctx["farm_id"])
        body = (
            ctx["client"]
            .get(farm_url(ctx, f"/{cihaz['_id']}"), headers=ctx["headers"])
            .get_json()
        )
        assert body["last_seen"] is None
        assert body["created_at"] is None
