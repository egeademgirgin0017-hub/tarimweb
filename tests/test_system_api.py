"""Sistem uçları: `/api/system/health/external`, `/info`, `/settings`.

9.60'da bulunan güvenlik bulgularını kilitleyen regresyon testleri:

1. `/health/external` kimliksiz çağrıda **tüm altyapı haritasını**
   (mongodb/redis/websocket/weather) açığa çıkarıyordu.
2. Bir servis çökünce **ham hata mesajı** yayımlanıyordu:
   `{"error": "HTTP Error 401: Unauthorized"}`.
"""

from tests.conftest import auth_headers
from tests.conftest import register_and_login


class TestExternalHealthGuvenlik:
    """`/health/external` — genel sağlık herkese, ayrıntı yalnız oturuma."""

    def test_kimliksiz_istek_200_doner(self, anon_client):
        """Ana sağlık sinyali (uptime/load balancer) kimliksiz çalışmalı."""
        resp = anon_client.get("/api/system/health/external")
        assert resp.status_code == 200, resp.data

    def test_kimliksiz_istek_genel_durum_donusu(self, anon_client):
        govde = anon_client.get("/api/system/health/external").get_json()

        assert govde["data"]["overall"] in ("healthy", "degraded"), govde
        assert govde["data"]["timestamp"], govde

    def test_kimliksiz_istek_servis_haritasi_SIZDIRMAZ(self, anon_client):
        """9.60 düzeltmesinin ana iddiası: kimliksiz çağrı altyapı
        haritasını görmemeli. Hangi servislerin açık olduğunu bilmek
        saldırgan için değerlidir."""
        resp = anon_client.get("/api/system/health/external")
        govde = resp.get_json()

        assert "services" not in govde.get(
            "data", {}
        ), f"kimliksiz çağrı servis haritası sızdırdı: {list(govde)}"
        for gizli in ("mongodb", "redis", "websocket", "weather_api"):
            assert gizli not in resp.get_data(
                as_text=True
            ), f"{gizli} adı yanıtta görünüyor"

    def test_detailed_parametresi_kimliksiz_ise_yine_sizdirmaz(self, anon_client):
        """`?detailed=1` tek başına yetki sayılmamalı."""
        resp = anon_client.get("/api/system/health/external?detailed=1")
        assert resp.status_code == 200, resp.data
        assert "services" not in resp.get_json().get("data", {}), resp.get_json()

    def test_sahte_token_detailed_sizdirmaz(self, anon_client):
        resp = anon_client.get(
            "/api/system/health/external?detailed=1",
            headers={"Authorization": "Bearer sahte.jeton"},
        )
        assert "services" not in resp.get_json().get("data", {}), resp.get_json()

    def test_kimlikli_detailed_servis_haritasi_donusu(self, client):
        """Oturum açmış kullanıcı ayrıntıyı görebilmeli (işlev bozulmaz)."""
        headers = auth_headers(register_and_login(client))
        govde = client.get(
            "/api/system/health/external?detailed=1", headers=headers
        ).get_json()

        assert "services" in govde["data"], govde
        for servis in ("mongodb", "redis", "websocket", "weather_api"):
            assert (
                servis in govde["data"]["services"]
            ), f"{servis} ayrıntılı cevapta yok: {list(govde['data']['services'])}"
            assert "status" in govde["data"]["services"][servis], govde["data"][
                "services"
            ][servis]

    def test_hata_mesaji_yanita_TASINMAZ(self, anon_client):
        """9.60: `str(e)[:100]` ile ham hata yayımlanıyordu.

        Weather API anahtarı yanlışsa gerçek bir hata üretilir ve
        cevapta `"error"` alanı görünmemeli.
        """
        resp = anon_client.get("/api/system/health/external")
        govde = resp.get_json()

        # Kimliksiz cevapta servis haritası yok → hata alanı da olamaz
        assert "error" not in govde.get("data", {}), govde
        assert "Unauthorized" not in resp.get_data(as_text=True)

    def test_kimlikli_ayrintili_cevapta_hata_yok(self, client):
        """Ayrıntılı görünümde de hata metni olmamalı (yalnız `status`)."""
        headers = auth_headers(register_and_login(client))
        govde = client.get(
            "/api/system/health/external?detailed=1", headers=headers
        ).get_json()

        for ad, durum in govde["data"]["services"].items():
            assert "error" not in durum, f"{ad} hata mesajı sızdırdı: {durum}"


class TestSystemInfo:
    """`/info` — herkese açık, yalnız statik bilgi."""

    def test_herkese_acik_200(self, anon_client):
        resp = anon_client.get("/api/system/info")
        assert resp.status_code == 200, resp.data

    def test_icerik_dogru(self, anon_client):
        veri = anon_client.get("/api/system/info").get_json()["data"]

        assert veri["name"], veri
        assert veri["version"], veri
        assert veri["python_version"], veri
        assert "endpoints" in veri, veri

    def test_gizli_bilgi_sizdirmaz(self, anon_client):
        """Yapılandırma anahtarları veya bağlantı dizeleri sızmamalı."""
        govde = anon_client.get("/api/system/info").get_data(as_text=True).lower()

        for gizli in ("secret_key", "password", "mongodb://", "redis://", "smtp"):
            assert gizli not in govde, f"'{gizli}' yanıtta görünüyor"


class TestSettingsYetki:
    """`/settings` — yalnız admin."""

    def test_kimliksiz_401(self, anon_client):
        assert anon_client.get("/api/system/settings").status_code == 401

    def test_normal_kullanici_403(self, client):
        headers = auth_headers(register_and_login(client))
        resp = client.get("/api/system/settings", headers=headers)

        assert resp.status_code == 403, resp.data
        govde = resp.get_json()
        assert govde["success"] is False, govde
        assert govde["message"] == "Yetkisiz erişim", govde

    def test_admin_erisimi_var(self, client, mongodb, app):
        """Admin rolü yükseltilmiş kullanıcı ayarları görebilmeli."""

        from tests.conftest import register_and_login_email

        token, email = register_and_login_email(client)
        with app.app_context():
            from app.database import db

            sonuc = db.users.update_one(
                {"email": email},
                {"$set": {"role": "admin"}},
            )
            assert sonuc.matched_count == 1, "kullanıcı bulunamadı (test hatası)"

        headers = auth_headers(token)
        resp = client.get("/api/system/settings", headers=headers)

        assert resp.status_code == 200, resp.data
        veri = resp.get_json()["data"]
        assert "app" in veri, veri
