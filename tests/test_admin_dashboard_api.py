"""Admin paneli API testleri: `/api/admin/overview` ve `/api/admin/stats`.

9.63'te bulunan hatanın regresyon testi
--------------------------------------
`app/admin/dashboard.py::admin_overview` kullanıcı bazlı gruplama yapıyordu:

    farms_by_user.setdefault(f.get("user_id"), [])   # anahtar = ObjectId
    ...
    farms = farms_by_user.get(uid, [])               # uid = str(uid)

Python'da `ObjectId("...") == "..."` **False** döndüğü için hiçbir
eşleşme olmuyordu. Canlı doğrulama: 1 tarla + 1 cihazı olan kullanıcı
panelde `farm_count=0, device_count=0, devices=[]` olarak görünüyordu —
yani admin paneli **her kullanıcının sıfır tarlası/cihazı varmış gibi**
gösteriyordu.

Bu dosya o davranışı kilitler: kullanıcının TÜRLA/CİHAZI gerçekten
görünmeli.
"""

import pytest

from tests.conftest import auth_headers
from tests.conftest import register_and_login_email


@pytest.fixture()
def admin(client, app):
    """Gerçek admin kullanıcısı + (headers, email) döndürür."""
    token, email = register_and_login_email(client)
    with app.app_context():
        from app.database import db

        sonuc = db.users.update_one({"email": email}, {"$set": {"role": "admin"}})
        # Sahte yeşil testleri önlemek için: rol gerçekten yükseltildi mi?
        assert sonuc.matched_count == 1, "kullanıcı bulunamadı (test hatası)"
        assert db.users.find_one({"email": email}).get("role") == "admin"

    return auth_headers(token), email


@pytest.fixture()
def normal_user(client, app):
    """Admin OLMAYAN kullanıcı."""
    token, email = register_and_login_email(client)
    return auth_headers(token), email


def _kullanicinin_verisi(app, email, farm_sayisi=2, cihaz_sayisi=3):
    """Test kullanıcısına tarla + cihaz ekler; (user_id, farmlar) döner."""
    with app.app_context():
        from app.database import db

        uid = db.users.find_one({"email": email})["_id"]
        farmlar = []
        for i in range(farm_sayisi):
            sonuc = db.farms.insert_one(
                {"user_id": uid, "name": f"Tarla {i}", "city": "Konya"}
            )
            farmlar.append(str(sonuc.inserted_id))
        for i in range(cihaz_sayisi):
            db.devices.insert_one(
                {
                    "user_id": uid,
                    "device_name": f"Sensör {i}",
                    "status": "online" if i < 2 else "offline",
                    "farm_id": farmlar[i % len(farmlar)],
                    "location": "Tarla 1",
                }
            )
        return str(uid), farmlar


class TestOverviewVeriGosterimi:
    """9.63 regresyonu: kullanıcının tarla/cihazı GÖRÜNMELİ."""

    def test_kullanicinin_tarlasi_gorunur(self, client, admin, app):
        """9.63: farm_count 0 degil, gercek sayi olmali."""
        headers, email = admin
        _uid, _farmlar = _kullanicinin_verisi(app, email, farm_sayisi=2)

        resp = client.get("/api/admin/overview", headers=headers)
        assert resp.status_code == 200, resp.data

        kullanici = next(
            (u for u in resp.get_json()["users"] if u["email"] == email), None
        )
        assert kullanici is not None, "kullanıcı panelde hiç yok"
        assert (
            kullanici["farm_count"] == 2
        ), f"9.63 regresyonu: 2 tarla var ama {kullanici['farm_count']} görünüyor"
        assert len(kullanici["farms"]) == 2, kullanici["farms"]
        assert {f["name"] for f in kullanici["farms"]} == {"Tarla 0", "Tarla 1"}

    def test_kullanicinin_cihazi_gorunur(self, client, admin, app):
        """9.63: device_count 0 degil, gercek sayi olmali."""
        headers, email = admin
        _kullanicinin_verisi(app, email, cihaz_sayisi=3)

        kullanici = next(
            u
            for u in client.get("/api/admin/overview", headers=headers).get_json()[
                "users"
            ]
            if u["email"] == email
        )

        assert (
            kullanici["device_count"] == 3
        ), f"9.63 regresyonu: 3 cihaz var ama {kullanici['device_count']} görünüyor"
        assert len(kullanici["devices"]) == 3, kullanici["devices"]

    def test_online_cihaz_sayimi_dogru(self, client, admin, app):
        """`online_devices` yalnız status=online olanları saymalı."""
        headers, email = admin
        # _kullanicinin_verisi: ilk 2 cihaz online, 3.'sü offline
        _kullanicinin_verisi(app, email, cihaz_sayisi=3)

        kullanici = next(
            u
            for u in client.get("/api/admin/overview", headers=headers).get_json()[
                "users"
            ]
            if u["email"] == email
        )

        assert kullanici["online_devices"] == 2, kullanici
        durumlar = {d["status"] for d in kullanici["devices"]}
        assert durumlar == {"online", "offline"}, durumlar

    def test_cihaz_tarla_adiyle_eslesir(self, client, admin, app):
        """9.63'te `farm_name_by_id` de string/ObjectId karisimiydi.

        Cihazın `farm_id`'si string olarak saklaniyor; eslesme de
        `str(...)` ile yapiliyor. Bu testi kilitler.
        """
        headers, email = admin
        _uid, farmlar = _kullanicinin_verisi(app, email, cihaz_sayisi=1)

        kullanici = next(
            u
            for u in client.get("/api/admin/overview", headers=headers).get_json()[
                "users"
            ]
            if u["email"] == email
        )

        cihaz = kullanici["devices"][0]
        assert (
            cihaz["farm"] is not None
        ), f"cihazın tarlası eşleşmedi (9.63 sınıfı hata): {cihaz}"
        # Uç kasıtlı olarak tarla **adını** döndürüyor
        # (`farm_name_by_id`: id -> name). Panelde okunabilir olması
        # için doğru tasarım; test de buna göre yazıldı.
        assert cihaz["farm"] == "Tarla 0", cihaz["farm"]

    def test_verisiz_kullanici_sifir_gorunur(self, client, app):
        """Tarlası/cihazı olmayan kullanıcı 0 görmeli (bu DOĞRU davranış)."""
        token, email = register_and_login_email(client)
        with app.app_context():
            from app.database import db

            db.users.update_one({"email": email}, {"$set": {"role": "admin"}})

        headers = auth_headers(token)
        kullanici = next(
            u
            for u in client.get("/api/admin/overview", headers=headers).get_json()[
                "users"
            ]
            if u["email"] == email
        )

        # Buradaki 0 GERÇEK: gerçekten verisi yok.
        assert kullanici["farm_count"] == 0
        assert kullanici["device_count"] == 0
        assert kullanici["farms"] == []

    def test_birden_fazla_kullanici_ayri_listelenir(
        self, client, admin, app, normal_user
    ):
        """Her kullanıcı KENDİ verisini görmeli, veriler karışmamalı."""
        admin_headers, admin_email = admin
        user_headers, user_email = normal_user

        _kullanicinin_verisi(app, admin_email, farm_sayisi=1, cihaz_sayisi=1)
        with app.app_context():
            from app.database import db

            uid = db.users.find_one({"email": user_email})["_id"]
            db.farms.insert_one({"user_id": uid, "name": "Baska Tarla"})

        govde = client.get("/api/admin/overview", headers=admin_headers).get_json()
        by_email = {u["email"]: u for u in govde["users"]}

        assert by_email[admin_email]["farm_count"] == 1, by_email[admin_email]
        assert by_email[user_email]["farm_count"] == 1, by_email[user_email]
        # İsimleri farklı olmalı — karışma yok
        assert by_email[admin_email]["farms"][0]["name"] == "Tarla 0"
        assert by_email[user_email]["farms"][0]["name"] == "Baska Tarla"

    def test_istatistik_sayaci_uyumlu(self, client, admin, app):
        """`count` alanı gerçekten dönen kullanıcı sayısı olmalı."""
        headers, email = admin
        _kullanicinin_verisi(app, email)

        resp = client.get("/api/admin/overview", headers=headers)
        govde = resp.get_json()

        assert govde["count"] == len(govde["users"]), govde["count"]
        assert govde["count"] >= 1, govde


class TestOverviewYetki:
    """Yetki kontrolleri."""

    def test_kimliksiz_401(self, anon_client):
        assert anon_client.get("/api/admin/overview").status_code == 401

    def test_normal_kullanici_403(self, client, normal_user):
        headers, _ = normal_user
        resp = client.get("/api/admin/overview", headers=headers)

        assert resp.status_code == 403, resp.data
        assert resp.get_json()["error"] == "Yetkisiz erişim"

    def test_stats_kimliksiz_401(self, anon_client):
        assert anon_client.get("/api/admin/stats").status_code == 401

    def test_stats_normal_kullanici_403(self, client, normal_user):
        headers, _ = normal_user
        resp = client.get("/api/admin/stats", headers=headers)
        assert resp.status_code == 403, resp.data


class TestStats:
    """`/api/admin/stats` — platform sayaçları."""

    def test_admin_tum_sayaclari_gorur(self, client, admin, app):
        headers, email = admin
        _uid, _f = _kullanicinin_verisi(app, email, farm_sayisi=2, cihaz_sayisi=3)

        resp = client.get("/api/admin/stats", headers=headers)
        assert resp.status_code == 200, resp.data

        istatistik = resp.get_json()
        for alan in (
            "total_users",
            "total_farms",
            "total_devices",
            "total_readings",
            "total_crops",
            "total_valves",
            "total_notifications",
            "online_devices",
        ):
            assert alan in istatistik, f"{alan} eksik: {list(istatistik)}"
            assert isinstance(istatistik[alan], int), f"{alan} int değil"

    def test_sayaclar_gercek_veriyi_yansitir(self, client, admin, app):
        """9.63 dersi: sadece alan var diye yetmez, DEGER dogru olmali."""
        headers, email = admin
        with app.app_context():
            from app.database import db

            onceki_cevaz = db.devices.count_documents({"status": "online"})

        _kullanicinin_verisi(app, email, cihaz_sayisi=2)  # ikisi de online

        istatistik = client.get("/api/admin/stats", headers=headers).get_json()
        assert istatistik["online_devices"] == onceki_cevaz + 2, (
            f"online cihaz sayısı yanlış: {istatistik['online_devices']} "
            f"(beklenen {onceki_cevaz + 2})"
        )
        assert istatistik["total_devices"] >= 2, istatistik
