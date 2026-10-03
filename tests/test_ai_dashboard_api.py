"""AI dashboard uçları: `/api/ai/dashboard/*`.

9.59'da bulunan 3 gerçek hatayı kilitleyen regresyon testleri:

1. **Güvenlik**: blueprint'in hiçbir ucunda `token_required` yoktu —
   kimliksiz istemciyle 4 GET ucu 200 dönüyordu.
2. **Çökme**: `/irrigation-command` `from ... import predictor` yapıyordu
   ama modülde `predictor` adlı bir şey yok → `ImportError`, 500.
3. **Doğrulama**: limit/device_id hataları 400 dönmeli (500 değil).
"""

import pytest

from tests.conftest import auth_headers
from tests.conftest import register_and_login


@pytest.fixture()
def auth(client):
    token = register_and_login(client)
    return auth_headers(token)


UC_GET = [
    "/api/ai/dashboard/overview",
    "/api/ai/dashboard/recommendations",
    "/api/ai/dashboard/models",
]
UC_POST = ["/api/ai/dashboard/crops", "/api/ai/dashboard/irrigation-command"]


class TestGuvenlik:
    """9.59: tüm uçlar kimlik doğrulaması istemeli."""

    @pytest.mark.parametrize("yol", UC_GET)
    def test_get_ucu_kimliksiz_401(self, anon_client, yol):
        assert anon_client.get(yol).status_code == 401, yol

    @pytest.mark.parametrize("yol", UC_POST)
    def test_post_ucu_kimliksiz_401(self, anon_client, yol):
        assert anon_client.post(yol, json={}).status_code == 401, yol

    def test_history_ucu_kimliksiz_401(self, anon_client):
        """Sorgu dizesi dolu olsa bile yetkisiz erişim reddedilmeli."""
        resp = anon_client.get("/api/ai/dashboard/history?device_id=x&limit=5")
        assert resp.status_code == 401, resp.status_code

    def test_gecersiz_token_401(self, client):
        resp = client.get(
            "/api/ai/dashboard/overview",
            headers={"Authorization": "Bearer sahte.jeton.degeri"},
        )
        assert resp.status_code == 401, resp.status_code

    @pytest.mark.parametrize("yol", UC_GET)
    def test_kimlikli_erisim_calisir(self, client, auth, yol):
        """Güvenlik eklenirken uçlar çalışmaz hâle gelmemeli.

        Yalnız 200 yetmez: uç doğru gövde şeklini dönmeli. `overview`
        `device_count`/`devices`, `recommendations` liste, `models` ise
        model sözlüğü döndürür.
        """
        resp = client.get(yol, headers=auth)
        assert resp.status_code == 200, yol
        govde = resp.get_json()
        assert govde, f"{yol} boş gövde döndü"
        # Uç kendi sözleşmesindeki anahtarı dönmeli
        beklenen = {
            "/api/ai/dashboard/overview": "device_count",
            "/api/ai/dashboard/recommendations": "recommendations",
            "/api/ai/dashboard/models": "models",
        }[yol]
        assert beklenen in govde, f"{yol} -> {beklenen} alanı yok: {list(govde)}"
        if beklenen == "device_count":
            assert isinstance(govde["device_count"], int), govde
            assert isinstance(govde["devices"], list), govde


class TestHistory:
    """`/history` — sorgu parametreleri doğrulanmalı."""

    def test_device_id_eksik_400(self, client, auth):
        resp = client.get("/api/ai/dashboard/history", headers=auth)
        assert resp.status_code == 400, resp.data
        assert resp.get_json()["error"] == "device_id gerekli"

    def test_limit_sayisal_degil_400(self, client, auth):
        """9.34: `int(...)` korumasızdı, `?limit=abc` 500 fırlatıyordu."""
        resp = client.get(
            "/api/ai/dashboard/history?device_id=x&limit=abc", headers=auth
        )
        assert resp.status_code == 400, resp.data
        assert "sayısal" in resp.get_json()["error"]

    def test_limit_sifirdan_kucuk_400(self, client, auth):
        resp = client.get("/api/ai/dashboard/history?device_id=x&limit=0", headers=auth)
        assert resp.status_code == 400, resp.data

    def test_gecerli_istek_govde_donusu(self, client, auth):
        resp = client.get("/api/ai/dashboard/history?device_id=x&limit=5", headers=auth)
        assert resp.status_code == 200, resp.data
        govde = resp.get_json()
        assert govde["device_id"] == "x", govde
        assert isinstance(govde["predictions"], list), govde
        assert "count" in govde, govde


class TestIrrigationCommand:
    """`/irrigation-command` — 9.59'da ImportError ile çöküyordu."""

    def test_device_id_eksik_400(self, client, auth):
        resp = client.post(
            "/api/ai/dashboard/irrigation-command", json={}, headers=auth
        )
        assert resp.status_code == 400, resp.data
        assert resp.get_json()["error"] == "device_id gerekli"

    def test_kuru_tarla_sulama_baslatir(self, client, auth):
        """Toprak nemi düşükse `irrigation_start` komutu yazılmalı."""
        resp = client.post(
            "/api/ai/dashboard/irrigation-command",
            json={"device_id": "kuru-cihaz", "soil_moisture": 10},
            headers=auth,
        )

        assert resp.status_code == 201, resp.data
        komut = resp.get_json()["command"]
        assert komut["device_id"] == "kuru-cihaz", komut
        assert komut["action"] == "irrigation_start", komut
        assert komut["status"] == "queued", komut
        assert komut["_id"], "komut kimliği dönmüyor"

    def test_islak_tarla_sulama_atlanir(self, client, auth):
        """Nem yüksekse `irrigation_skip` — gereksiz su harcanmaz."""
        resp = client.post(
            "/api/ai/dashboard/irrigation-command",
            json={"device_id": "islak-cihaz", "soil_moisture": 80},
            headers=auth,
        )

        assert resp.status_code == 201, resp.data
        komut = resp.get_json()["command"]
        assert komut["action"] == "irrigation_skip", komut
        assert komut["status"] == "skipped", komut

    def test_komut_gercekten_veritabanina_yazilir(self, client, auth, app):
        """9.59: komut yalnız cevapta görünüyordu; diske yazıldığı
        kanıtlanmıyordu. Cihaz komutu kuyruktan çektiği için yazım
        şarttır."""
        from bson import ObjectId

        with app.app_context():
            from app.database import db

            resp = client.post(
                "/api/ai/dashboard/irrigation-command",
                json={"device_id": "kayit-cihaz", "soil_moisture": 12},
                headers=auth,
            )
            assert resp.status_code == 201, resp.data
            try:
                kayit = db.irrigation_commands.find_one(
                    {"_id": ObjectId(resp.get_json()["command"]["_id"])}
                )
                assert kayit is not None, "komut veritabanına yazılmadı"
                assert kayit["action"] == "irrigation_start", kayit
                assert kayit["status"] == "queued", kayit
            finally:
                db.irrigation_commands.delete_many({"device_id": "kayit-cihaz"})

    def test_ozellikler_varsayilan_degerlerle(self, client, auth):
        """Eksik özellikler 0'a düşmeli, `float()` hatası vermemeli."""
        resp = client.post(
            "/api/ai/dashboard/irrigation-command",
            json={"device_id": "eksik-ozellik"},
            headers=auth,
        )

        assert resp.status_code == 201, resp.data
        ozellikler = resp.get_json()["command"]["features"]
        assert set(ozellikler) == {
            "soil_moisture",
            "air_temperature",
            "air_humidity",
            "soil_ph",
            "light_intensity",
        }, ozellikler
        assert ozellikler["soil_ph"] == 6.5, ozellikler

    def test_sayisal_degerler_kabul_edilir(self, client, auth):
        """9.59: metin değer 500 fırlatıyordu — 400 olmalı."""
        resp = client.post(
            "/api/ai/dashboard/irrigation-command",
            json={"device_id": "metin-cihaz", "soil_moisture": "abc"},
            headers=auth,
        )

        assert resp.status_code == 400, resp.status_code
        assert "soil_moisture" in resp.get_json()["error"], resp.get_json()

    def test_null_deger_500_firlatmaz(self, client, auth):
        """`null` gönderilmesi de 500 üretmemeli.

        9.59: `float(None)` `TypeError` verirdi. Yeni koruma alanı
        yakalayıp 400 ve **hangi alanın** bozuk olduğunu söylüyor.
        """
        resp = client.post(
            "/api/ai/dashboard/irrigation-command",
            json={"device_id": "null-cihaz", "soil_moisture": None},
            headers=auth,
        )

        assert resp.status_code == 400, resp.status_code
        hata = resp.get_json()["error"]
        assert "soil_moisture" in hata, hata


class TestCropSuggestions:
    """`/crops` — mahsul önerisi."""

    def test_bos_govde_400(self, client, auth):
        resp = client.post("/api/ai/dashboard/crops", json={}, headers=auth)
        assert resp.status_code == 400, resp.data
        assert resp.get_json()["error"] == "Veri gerekli"

    def test_gecerli_istek_oneri_donusu(self, client, auth):
        resp = client.post(
            "/api/ai/dashboard/crops",
            json={"climate": "mediterranean", "soil_type": "loam"},
            headers=auth,
        )

        assert resp.status_code == 200, resp.data
        oneriler = resp.get_json()["suggestions"]
        assert isinstance(oneriler, list), oneriler
        assert len(oneriler) <= 5, f"top_n=5 aşılıyor: {len(oneriler)}"


class TestOverviewVeModeller:
    """Salt okunur uçlar."""

    def test_overview_yapi_donusu(self, client, auth):
        govde = client.get("/api/ai/dashboard/overview", headers=auth).get_json()

        assert "device_count" in govde, govde
        assert isinstance(govde["devices"], list), govde
        # En fazla 5 cihaz işleniyor (kod: devices[:5])
        assert len(govde["devices"]) <= 5, govde

    def test_models_yapi_donusu(self, client, auth):
        govde = client.get("/api/ai/dashboard/models", headers=auth).get_json()

        assert "models" in govde, govde
        assert isinstance(govde["models"], (dict, list)), govde

    def test_recommendations_yapi_donusu(self, client, auth):
        govde = client.get("/api/ai/dashboard/recommendations", headers=auth).get_json()

        assert "recommendations" in govde, govde
        assert isinstance(govde["recommendations"], list), govde
