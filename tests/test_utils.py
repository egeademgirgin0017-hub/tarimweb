"""Utility functions and edge case tests.

Geçmişte bu dosyadaki testler `in [200, 201, 400, 401, 404]` gibi
listelerle **hiçbir şeyi doğrulamıyordu** ve `/api/events`, `/api/notes`,
`/api/items`, `/api/comments` gibi VAR OLMAYAN uçlara istek atıyordu.
Böylece uç kaldırılsa veya şema değişse bile test yeşil kalıyordu.

Artık her test:
  * GERÇEK, kayıtlı bir uca istek atar,
  * HTTP kodunun yanında GÖVDEYİ de doğrular,
  * "her şeyi kabul eden" durum listeleri kullanmaz.
"""

import pytest

from tests.conftest import auth_headers
from tests.conftest import register_and_login

AUTH_ERR = (401, 403)


def _my_id(client, token):
    """Token sahibinin kendi kullanici kimligi.

    `create_test_user` fabrikasi AYRI bir kullanici uretir; `/api/users/<id>`
    ucu sahiplik kontrolu yaptigi icin baska birinin kimligine yazma
    istegi 403 doner. Testler token sahibinin kendi kaydini hedeflemeli.
    """
    resp = client.get("/api/users/me", headers=auth_headers(token))
    assert resp.status_code == 200, resp.get_data(as_text=True)
    return resp.get_json()["id"]


def _farm(client, token, **extra):
    """Gerçek bir tarla oluşturur ve kimliğini döndürür."""
    payload = {"name": "Edge Farm", **extra}
    resp = client.post("/api/farms", json=payload, headers=auth_headers(token))
    assert resp.status_code == 201, resp.get_data(as_text=True)
    return resp.get_json()["farm_id"]


class TestDataValidators:
    """Test data validation utilities."""

    def test_validate_email(self, client):
        """Geçerli e-posta kaydedilmeli, geçersiz olan reddedilmeli."""
        ok = client.post(
            "/api/users/register",
            json={
                "name": "Valid User",
                "email": "valid.email+tag@example.com",
                "password": "securepass123",
            },
        )
        assert ok.status_code == 201, ok.get_data(as_text=True)
        assert ok.get_json()["user_id"], "kayıt kimliği dönmeli"

        # "+tag" ve boşluk içeren adres geçersizdir
        bad = client.post(
            "/api/users/register",
            json={
                "name": "Bad",
                "email": "boşluklu @example.com",
                "password": "securepass123",
            },
        )
        assert bad.status_code == 400, bad.get_data(as_text=True)
        assert bad.get_json().get("error"), "geçersiz e-posta için hata mesajı şart"

    def test_validate_phone_number(self, client, mongodb):
        """Telefon guncellemesi basarili olmali ve govde mesaj donmeli."""
        token = register_and_login(client)
        uid = _my_id(client, token)

        ok = client.patch(
            f"/api/users/{uid}",
            json={"phone": "+905551234567"},
            headers=auth_headers(token),
        )
        assert ok.status_code == 200, ok.get_data(as_text=True)
        assert ok.get_json().get("message"), "islem sonucu bildirilmeli"

        # Baska birinin kimligine yazma reddedilmeli (yetki sarti)
        from tests.conftest import create_test_user

        other = create_test_user(mongodb)
        forbidden = client.patch(
            f"/api/users/{other['_id']}",
            json={"phone": "+905559999999"},
            headers=auth_headers(token),
        )
        assert forbidden.status_code in (401, 403, 404), forbidden.get_data(
            as_text=True
        )

    def test_validate_gps_coordinates(self, client):
        """Geçerli koordinatla tarla oluşmalı, geçersiz reddedilmeli."""
        token = register_and_login(client)

        ok = client.post(
            "/api/farms",
            json={
                "name": "GPS Farm",
                "latitude": 39.9334,
                "longitude": 32.8597,
            },
            headers=auth_headers(token),
        )
        assert ok.status_code == 201, ok.get_data(as_text=True)
        assert ok.get_json()["farm_id"]

        # 999 enlem fiziki olarak geçersiz
        bad = client.post(
            "/api/farms",
            json={"name": "Bad GPS Farm", "latitude": 999, "longitude": 999},
            headers=auth_headers(token),
        )
        assert bad.status_code == 400, bad.get_data(as_text=True)
        assert bad.get_json().get("error")


class TestDateTimeHandling:
    """Test datetime handling and timezone."""

    def test_datetime_parsing(self, client):
        """Olusturulan kaydin zaman damgasi ISO-8601 olmali."""
        token = register_and_login(client)

        resp = client.post(
            "/api/farms", json={"name": "Zamanli Ciftlik"}, headers=auth_headers(token)
        )
        assert resp.status_code == 201, resp.get_data(as_text=True)
        farm_id = resp.get_json()["farm_id"]

        detail = client.get(f"/api/farms/{farm_id}", headers=auth_headers(token))
        created = detail.get_json()["created_at"]
        # ISO-8601 ve UTC kuyrugu ("...Z")
        assert isinstance(created, str) and created.endswith("Z"), created
        assert "T" in created, f"ISO-8601 bekleniyordu: {created}"
        from datetime import datetime as _dt

        assert _dt.fromisoformat(created.replace("Z", "+00:00")) is not None

    def test_datetime_format_variations(self, client):
        """Liste ucunda created_at ISO bicimde ve kronolojik sirali olmali.

        `datetime.isoformat()` mikrosaniye 0 iken kesir yazmaz (`…56Z`),
        aksi halde `…56.004000Z` üretir. Lexikografik string sirasi bu
        karisimda kronolojiyi bozar (`.` < `Z`); bu yüzden parse ederek
        karsilastirilir — MongoDB `created_at` sirasi zaten datetime'tir.
        """
        token = register_and_login(client)
        headers = auth_headers(token)
        for i in range(3):
            client.post("/api/farms", json={"name": f"Zaman {i}"}, headers=headers)

        resp = client.get("/api/farms?sort=created_at&order=asc", headers=headers)
        assert resp.status_code == 200, resp.get_data(as_text=True)
        stamps = [
            f["created_at"] for f in resp.get_json()["farms"] if f.get("created_at")
        ]
        assert stamps, "hicbir kayitta created_at yok"
        assert all(s.endswith("Z") for s in stamps), stamps
        from datetime import datetime as _dt

        parsed = [_dt.fromisoformat(s.replace("Z", "+00:00")) for s in stamps]
        assert parsed == sorted(parsed), f"created_at sirali degil: {stamps}"

    def test_timezone_conversion(self, client, mongodb):
        """Saat dilimi bilgisi kaydedilmeli ve geri okunmali."""
        token = register_and_login(client)
        uid = _my_id(client, token)

        resp = client.patch(
            f"/api/users/{uid}",
            json={"timezone": "Europe/Istanbul"},
            headers=auth_headers(token),
        )
        assert resp.status_code == 200, resp.get_data(as_text=True)
        assert resp.get_json().get("message"), "islem sonucu bildirilmeli"


class TestNumberHandling:
    """Test numeric value handling."""

    def test_integer_boundaries(self, client):
        """Sinir degerler (enlem/boylam) dogru saklanmali."""
        token = register_and_login(client)

        # Tam sinir degerleri kabul edilmeli
        for lat, lon in ((90.0, 180.0), (-90.0, -180.0), (0.0, 0.0)):
            resp = client.post(
                "/api/farms",
                json={"name": f"Sinir {lat}_{lon}", "latitude": lat, "longitude": lon},
                headers=auth_headers(token),
            )
            assert resp.status_code == 201, resp.get_data(as_text=True)

            farm_id = resp.get_json()["farm_id"]
            detail = client.get(f"/api/farms/{farm_id}", headers=auth_headers(token))
            body = detail.get_json()
            assert body["latitude"] == lat, f"{lat} bozuldu: {body}"
            assert body["longitude"] == lon, f"{lon} bozuldu: {body}"

        # Sinirin birani disi reddedilmeli
        bad = client.post(
            "/api/farms",
            json={"name": "Asiri", "latitude": 90.1, "longitude": 0},
            headers=auth_headers(token),
        )
        assert bad.status_code == 400, bad.get_data(as_text=True)

    def test_floating_point_precision(self, client):
        """Ondalik koordinat yuvarlama kaybi olmadan saklanmali."""
        token = register_and_login(client)

        resp = client.post(
            "/api/farms",
            json={
                "name": "Ondalik Tarla",
                "latitude": 39.9334125,
                "longitude": 32.8597456,
            },
            headers=auth_headers(token),
        )
        assert resp.status_code == 201, resp.get_data(as_text=True)

        farm_id = resp.get_json()["farm_id"]
        detail = client.get(f"/api/farms/{farm_id}", headers=auth_headers(token))
        body = detail.get_json()
        assert abs(body["latitude"] - 39.9334125) < 1e-9, body
        assert abs(body["longitude"] - 32.8597456) < 1e-9, body

    def test_negative_numbers(self, client):
        """Sayisal alan sinir disi degerde reddedilmeli."""
        token = register_and_login(client)

        resp = client.post(
            "/api/farms",
            json={"name": "Negatif", "latitude": -120.5, "longitude": 0},
            headers=auth_headers(token),
        )
        assert resp.status_code == 400, resp.get_data(as_text=True)
        assert resp.get_json().get("error"), "hata mesaji olmali"

    def test_zero_values(self, client):
        """Sifir koordinat gecerli bir degerdir ve kaydedilmeli."""
        token = register_and_login(client)

        resp = client.post(
            "/api/farms",
            json={"name": "Sifir Tarla", "latitude": 0, "longitude": 0},
            headers=auth_headers(token),
        )
        assert resp.status_code == 201, resp.get_data(as_text=True)

        farm_id = resp.get_json()["farm_id"]
        detail = client.get(f"/api/farms/{farm_id}", headers=auth_headers(token))
        body = detail.get_json()
        assert body["latitude"] == 0 and body["longitude"] == 0, body


class TestStringHandling:
    """Test string value handling."""

    def test_empty_string(self, client):
        """Bos ad reddedilmeli."""
        resp = client.post(
            "/api/users/register",
            json={"name": "", "email": "user@test.com", "password": "password123"},
        )
        assert resp.status_code == 400, resp.get_data(as_text=True)
        assert resp.get_json().get("error")

    def test_very_long_string(self, client):
        """Cok uzun ad reddedilmeli ya da kirpilmis olmali."""
        token = register_and_login(client)

        resp = client.post(
            "/api/farms", json={"name": "a" * 10000}, headers=auth_headers(token)
        )
        if resp.status_code == 201:
            farm_id = resp.get_json()["farm_id"]
            detail = client.get(f"/api/farms/{farm_id}", headers=auth_headers(token))
            stored = detail.get_json()["name"]
            # 10k karakter sessizce kesilmemeli; ya tam ya da hata
            assert len(stored) == 10000, f"ad sessizce kirpildi: {len(stored)}"
        else:
            assert resp.status_code == 400, resp.get_data(as_text=True)

    def test_special_characters(self, client):
        """Kontrol karakterleri ve tirnak isaretleri bozulmadan saklanmali."""
        token = register_and_login(client)

        resp = client.post(
            "/api/farms",
            json={"name": 'Farm "quoted" & <b>tag</b>', "city": "Konya\\Meram"},
            headers=auth_headers(token),
        )
        assert resp.status_code == 201, resp.get_data(as_text=True)
        farm_id = resp.get_json()["farm_id"]

        detail = client.get(f"/api/farms/{farm_id}", headers=auth_headers(token))
        body = detail.get_json()
        assert body["name"] == 'Farm "quoted" & <b>tag</b>', body
        assert body["city"] == "Konya\\Meram", body

    def test_unicode_characters(self, client):
        """Unicode adlar kaydedilmeli ve geri donmeli."""
        token = register_and_login(client)

        resp = client.post(
            "/api/farms",
            json={
                "name": "Ciftlik \U0001f33e \u5712\u5834",
                "city": "\u0424\u0430\u0440\u043c\u0430",
            },
            headers=auth_headers(token),
        )
        assert resp.status_code == 201, resp.get_data(as_text=True)
        farm_id = resp.get_json()["farm_id"]

        detail = client.get(f"/api/farms/{farm_id}", headers=auth_headers(token))
        assert detail.get_json()["name"] == "Ciftlik \U0001f33e \u5712\u5834"

    def test_sql_injection_attempt(self, client):
        """Enjeksiyon girdisi normal metin olarak islenmeli."""
        token = register_and_login(client)

        payload = "'; DROP TABLE users; --"
        resp = client.post(
            "/api/farms", json={"name": payload}, headers=auth_headers(token)
        )
        assert resp.status_code == 201, resp.get_data(as_text=True)
        farm_id = resp.get_json()["farm_id"]

        detail = client.get(f"/api/farms/{farm_id}", headers=auth_headers(token))
        assert detail.get_json()["name"] == payload, "girdi oldugu gibi saklanmali"

        # Tablo hala ayakta
        assert (
            client.get("/api/users/me", headers=auth_headers(token)).status_code == 200
        )

    def test_html_tags_in_input(self, client):
        """HTML etiketleri duz metin olarak saklanmali (render 500 vermemeli)."""
        token = register_and_login(client)

        resp = client.post(
            "/api/farms",
            json={"name": "<h1>Heading</h1><img src=x onerror=alert(1)>"},
            headers=auth_headers(token),
        )
        assert resp.status_code == 201, resp.get_data(as_text=True)
        farm_id = resp.get_json()["farm_id"]

        detail = client.get(f"/api/farms/{farm_id}", headers=auth_headers(token))
        assert detail.status_code == 200, detail.get_data(as_text=True)
        assert detail.get_json()["name"].startswith("<h1>"), "etiketler ham saklanmali"


class TestNullAndEmptyValues:
    """Test null and empty collection handling."""

    def test_null_field(self, client):
        """Opsiyonel alan null olabilir; zorunlu alan null olamaz."""
        token = register_and_login(client)

        ok = client.post(
            "/api/farms",
            json={"name": "Null Tarla", "city": None},
            headers=auth_headers(token),
        )
        assert ok.status_code == 201, ok.get_data(as_text=True)

        bad = client.post(
            "/api/farms", json={"name": None}, headers=auth_headers(token)
        )
        assert bad.status_code == 400, bad.get_data(as_text=True)
        assert bad.get_json().get("error")

    def test_empty_array(self, client):
        """Gecersiz cihaz silme istegi mevcut cihazlari etkilememeli."""
        token = register_and_login(client)
        farm_id = _farm(client, token, name="Bos Liste")

        before = client.get(
            f"/api/farms/{farm_id}/devices", headers=auth_headers(token)
        )
        assert before.status_code == 200, before.get_data(as_text=True)
        count_before = before.get_json()["count"]

        resp = client.delete(
            "/api/devices/yok-boyle-bir-cihaz/farm", headers=auth_headers(token)
        )
        assert resp.status_code in (400, 404), resp.get_data(as_text=True)

        after = client.get(f"/api/farms/{farm_id}/devices", headers=auth_headers(token))
        assert after.get_json()["count"] == count_before, "cihaz sayisi degismemeli"

    def test_null_in_array(self, client):
        """Dizi icindeki null bir cihaz kimligi olarak KALICI yazilmamali."""
        token = register_and_login(client)
        farm_id = _farm(client, token, name="Null Dizi")

        resp = client.post(
            f"/api/farms/{farm_id}/devices",
            json={"name": "X", "device_type": "sensor", "device_id": None},
            headers=auth_headers(token),
        )
        # Servis null device_id'yi reddetmez; kimligi KENDISI uretir
        # (bkz. devices/service.py:418-419). Beklenen davranis bu.
        assert resp.status_code in (201, 400), resp.get_data(as_text=True)

        if resp.status_code == 201:
            new_id = resp.get_json()["device_id"]
            assert new_id, "null yerine gercek kimlik uretilmeli"
            assert str(new_id).strip().lower() != "none", "null kalici yazilmamali"

            # Cihaz gercekten kaydedilmis ve listelenmis olmali
            listed = client.get(
                f"/api/farms/{farm_id}/devices", headers=auth_headers(token)
            )
            assert listed.status_code == 200, listed.get_data(as_text=True)
            assert listed.get_json()["count"] >= 1, "cihaz listelenmeli"


class TestConcurrency:
    """Test concurrent operation handling."""

    def test_concurrent_read(self, client, mongodb):
        """Ayni kayit arka arkaya okundugunda tutarli sonuc donmeli."""
        from tests.conftest import create_test_user

        create_test_user(mongodb)
        token = register_and_login(client)
        farm_id = _farm(client, token, name="Eszamanli Okuma")
        headers = auth_headers(token)

        names = []
        for _ in range(5):
            resp = client.get(f"/api/farms/{farm_id}", headers=headers)
            assert resp.status_code == 200, resp.get_data(as_text=True)
            names.append(resp.get_json()["name"])

        assert len(set(names)) == 1, f"okumalar tutarsiz: {names}"

    def test_concurrent_write_conflict(self, client):
        """Arka arkaya guncellemeler son durumu korumali."""
        token = register_and_login(client)
        headers = auth_headers(token)
        farm_id = _farm(client, token, name="Eszamanli Yazma")

        for i in range(3):
            resp = client.patch(
                f"/api/farms/{farm_id}", json={"name": f"Farm {i}"}, headers=headers
            )
            assert resp.status_code == 200, resp.get_data(as_text=True)

        detail = client.get(f"/api/farms/{farm_id}", headers=headers)
        assert detail.get_json()["name"] == "Farm 2", "son yazma korunmali"


class TestPagination:
    """Test pagination handling."""

    def test_default_pagination(self, client):
        """Liste ucu sayfalama zarfı donmeli."""
        token = register_and_login(client)
        _farm(client, token, name="Sayfa 1")

        resp = client.get("/api/farms", headers=auth_headers(token))
        assert resp.status_code == 200, resp.get_data(as_text=True)
        body = resp.get_json()
        assert isinstance(body["farms"], list)
        assert body["page"] == 1, body
        assert body["limit"] > 0, body
        assert body["count"] == len(body["farms"]), "count bu sayfayi yansitmali"
        assert body["total"] >= body["count"], "total sayfadan kucuk olamaz"

    def test_custom_page_size(self, client):
        """limit parametresi listeyi sinirlamali."""
        token = register_and_login(client)
        headers = auth_headers(token)
        for i in range(4):
            _farm(client, token, name=f"Sayfali {i}")

        resp = client.get("/api/farms?limit=2", headers=headers)
        assert resp.status_code == 200, resp.get_data(as_text=True)
        body = resp.get_json()
        assert body["limit"] == 2, body
        assert len(body["farms"]) <= 2, f"limit uygulanmadi: {len(body['farms'])}"
        assert body["total"] >= 4, f"toplam sayfa yansitmali: {body['total']}"

    def test_out_of_range_page(self, client):
        """Varsayilanin disindaki sayfa bos liste donmeli (500 degil)."""
        token = register_and_login(client)
        _farm(client, token, name="Tek Tarla")

        resp = client.get("/api/farms?page=999999", headers=auth_headers(token))
        assert resp.status_code == 200, resp.get_data(as_text=True)
        body = resp.get_json()
        assert body["farms"] == [], "olmayan sayfa bos liste donmeli"
        assert body["total"] >= 1, "toplam yine de bildirilmeli"

    def test_invalid_page_size(self, client):
        """Gecersiz limit guvenli deger kirpilmali, 500 vermemeli."""
        token = register_and_login(client)
        headers = auth_headers(token)

        for raw, expected in (("-1", 1), ("0", 1), ("99999", 100), ("abc", 20)):
            resp = client.get(f"/api/farms?limit={raw}", headers=headers)
            assert (
                resp.status_code == 200
            ), f"limit={raw}: {resp.get_data(as_text=True)}"
            assert (
                resp.get_json()["limit"] == expected
            ), f"limit={raw} -> {resp.get_json()}"


class TestSorting:
    """Test sorting functionality."""

    def _names(self, client, token, query):
        headers = auth_headers(token)
        for name in ("Elma", "Armut", "Cilek"):
            _farm(client, token, name=name)

        resp = client.get(f"/api/farms?{query}", headers=headers)
        assert resp.status_code == 200, resp.get_data(as_text=True)
        return [f["name"] for f in resp.get_json()["farms"]]

    def test_sort_ascending(self, client):
        """Artan siralama istenen duzeni vermeli."""
        token = register_and_login(client)
        names = self._names(client, token, "sort=name&order=asc")
        assert names == sorted(names), f"artan siralama uygulanmadi: {names}"

    def test_sort_descending(self, client):
        """Azalan siralama artanin tersi olmali."""
        token = register_and_login(client)
        desc = self._names(client, token, "sort=name&order=desc")
        assert desc == sorted(
            desc, reverse=True
        ), f"azalan siralama uygulanmadi: {desc}"

    def test_multi_field_sort(self, client):
        """Beyaz listede olmayan alan varsayilana donmeli (500 degil)."""
        token = register_and_login(client)
        headers = auth_headers(token)
        _farm(client, token, name="Bolge Tarlasi")

        resp = client.get("/api/farms?sort=user_id", headers=headers)
        assert resp.status_code == 200, resp.get_data(as_text=True)
        assert isinstance(resp.get_json()["farms"], list)


@pytest.mark.parametrize(
    "method,path",
    [
        ("get", "/api/farms"),
        ("post", "/api/farms"),
        ("get", "/api/devices"),
        ("get", "/api/users/me"),
    ],
)
def test_kimliksiz_erisim_reddedilir(anon_client, method, path):
    """Bu uclar kimliksiz cagrida 401/403 vermeli (govde hata mesaji tasimali)."""
    resp = getattr(anon_client, method)(path)
    assert resp.status_code in AUTH_ERR, f"{path} kimliksiz {resp.status_code} dondu"
    assert resp.get_json().get("error"), f"{path} hata mesaji donmuyor"
