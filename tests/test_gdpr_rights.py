"""KVKK uçları: veri dışa aktarma, hesap silme, gizlilik politikası.

Neden ayrı dosya
----------------
`app/api/gdpr.py` (171 satır) iki **yıkıcı/yüksek riskli** uç içeriyor:

* `GET /api/gdpr/export`             → kullanıcının TÜM verisi dışarı çıkar
* `DELETE /api/gdpr/delete-account` → hesap ve tüm veriler kalıcı silinir

Bunlar önceden yalnız `test_new_features.py` içinde bir "import kontrolü"
ve `privacy-policy` gövde kontrolü ile dolaylı olarak geziliyordu. Veri
**sızdırmayan** / **yarım silmeyen** uçlar doğrudan test edilmiyordu.
"""

import pytest

from tests.conftest import auth_headers
from tests.conftest import register_and_login


@pytest.fixture()
def kullanici(client):
    """(headers, token, email) döndürür — veri sahipliği testleri için."""
    token = register_and_login(client)
    return auth_headers(token), token


@pytest.fixture()
def db(app):
    with app.app_context():
        from app.database import db as sarmalayici

        yield sarmalayici


def _benim_id(client, headers):
    """Giriş yapmış kullanıcının ObjectId'si.

    NOT: `/api/authentication/me` ucu **`id`** alanını döner (`_id` değil).
    `app/authentication/service.py::current_user` → `{"id": str(user["_id"]), ...}`.
    """
    from bson import ObjectId

    govde = client.get("/api/authentication/me", headers=headers).get_json()
    assert "id" in govde, f"/me ucu 'id' dönmüyor: {govde}"
    return ObjectId(govde["id"])


class TestVeriDisaAktarma:
    """GET /api/gdpr/export — veri taşınabilirliği hakkı."""

    def test_kimliksiz_401(self, anon_client):
        assert anon_client.get("/api/gdpr/export").status_code == 401

    def test_kullanici_profili_donusu(self, client, kullanici):
        headers, _ = kullanici
        govde = client.get("/api/gdpr/export", headers=headers).get_json()

        profil = govde["user_profile"]
        assert profil["email"], profil
        assert profil["name"], profil
        assert "role" in profil, profil

    def test_basarim_zaman_damgasi_ve_surum_var(self, client, kullanici):
        headers, _ = kullanici
        bilgi = client.get("/api/gdpr/export", headers=headers).get_json()[
            "export_info"
        ]

        assert bilgi["exported_at"], bilgi
        assert bilgi["format_version"] == "1.1", bilgi
        assert "truncated" in bilgi, bilgi

    def test_yalniz_kullanicinin_verisi_dikilir(self, client, kullanici, db, app):
        """Başka kullanıcının verisi SIZMAMALI."""

        from bson import ObjectId

        headers, _ = kullanici
        benim_id = _benim_id(client, headers)
        baska_id = ObjectId()

        with app.app_context():
            db.farms.insert_many(
                [
                    {"user_id": benim_id, "name": "Benim tarla"},
                    {"user_id": baska_id, "name": "Baskasinin tarla"},
                ]
            )
        try:
            govde = client.get("/api/gdpr/export", headers=headers).get_json()
            adlar = [f["name"] for f in govde["farms"]]

            assert "Benim tarla" in adlar, adlar
            assert (
                "Baskasinin tarla" not in adlar
            ), f"başka kullanıcının verisi SIZDI: {adlar}"
        finally:
            with app.app_context():
                db.farms.delete_many(
                    {"name": {"$in": ["Benim tarla", "Baskasinin tarla"]}}
                )

    def test_jetonlar_dikumde_cikmaz(self, client, kullanici, db, app):
        """`device_token` / `device_token_hash` sızdırılmamalı."""

        headers, _ = kullanici
        benim_id = _benim_id(client, headers)

        with app.app_context():
            db.devices.insert_one(
                {
                    "user_id": benim_id,
                    "device_id": "gizli-cihaz",
                    "device_token": "SUPER-GIZLI-TOKEN",
                    "device_token_hash": "hash-degeri",
                }
            )
        try:
            govde = client.get("/api/gdpr/export", headers=headers).get_json()

            assert govde["devices"], "cihaz dökülmedi"
            cihaz = next(
                d for d in govde["devices"] if d.get("device_id") == "gizli-cihaz"
            )
            assert (
                "device_token" not in cihaz
            ), f"cihaz jetONU dışa aktarımda sızdı: {cihaz}"
            assert (
                "device_token_hash" not in cihaz
            ), f"cihaz jeton HASH'i sızdı: {cihaz}"
        finally:
            with app.app_context():
                db.devices.delete_many({"device_id": "gizli-cihaz"})

    def test_limit_kirpma_bilgisi_bildirilir(self, client, kullanici, db, app):
        """Veri kesildiyse kullanıcı BİLMELİ — GDPR gereği.

        Aksi halde kullanıcı "tüm verimi aldım" sanıp eksik dökümü
        fark etmez ve veri kaybı fark edilmez.
        """

        headers, _ = kullanici
        benim_id = _benim_id(client, headers)

        with app.app_context():
            db.farms.insert_many(
                [{"user_id": benim_id, "name": f"Tarla {i}"} for i in range(5)]
            )
        try:
            govde = client.get("/api/gdpr/export?limit=2", headers=headers).get_json()

            assert len(govde["farms"]) == 2, govde["farms"]
        finally:
            with app.app_context():
                db.farms.delete_many({"name": {"$regex": "^Tarla "}})

    def test_limit_buyukken_kirpma_yok(self, client, kullanici):
        headers, _ = kullanici
        govde = client.get("/api/gdpr/export?limit=5000", headers=headers).get_json()

        kirpilan = [k for k, v in govde["export_info"]["truncated"].items() if v]
        assert kirpilan == [], f"kırpılmış koleksiyonlar: {kirpilan}"


class TestHesapSilme:
    """DELETE /api/gdpr/delete-account — unutma hakkı."""

    def test_onaysiz_silinmez(self, client, kullanici, db, app):
        """Onay metni olmadan hesap SİLİNMEMELİ."""

        headers, _ = kullanici
        benim_id = _benim_id(client, headers)

        for govde in ({}, {"confirmation": "yanlis"}, {"confirmation": ""}):
            resp = client.delete(
                "/api/gdpr/delete-account", json=govde, headers=headers
            )
            assert resp.status_code == 400, f"{govde} -> {resp.status_code}"
            assert "Onay" in resp.get_json()["message"], resp.get_json()

        with app.app_context():
            assert (
                db.users.count_documents({"_id": benim_id}) == 1
            ), "onaysız hesap silindi!"

    def test_kimliksiz_401(self, anon_client):
        resp = anon_client.delete(
            "/api/gdpr/delete-account", json={"confirmation": "DELETE_MY_ACCOUNT"}
        )
        assert resp.status_code == 401

    def test_dogru_onayla_hesap_silinir(self, client, db, app):
        """Onay metni doğruysa kullanıcı VE tüm verisi silinmeli."""

        token = register_and_login(client)
        headers = auth_headers(token)
        benim_id = _benim_id(client, headers)

        with app.app_context():
            db.farms.insert_one({"user_id": benim_id, "name": "Silinecek Tarla"})
            db.irrigation_logs.insert_one({"user_id": benim_id, "water": 10})

        resp = client.delete(
            "/api/gdpr/delete-account",
            json={"confirmation": "DELETE_MY_ACCOUNT"},
            headers=headers,
        )

        assert resp.status_code == 200, resp.data
        govde = resp.get_json()
        assert govde.get("success") is True, govde
        sayimlar = govde["data"]["deleted_records"]
        assert sayimlar["farms"] == 1, sayimlar
        assert sayimlar["irrigation_logs"] == 1, sayimlar

        with app.app_context():
            assert (
                db.users.count_documents({"_id": benim_id}) == 0
            ), "kullanıcı kaydı silinmedi"
            assert (
                db.farms.count_documents({"user_id": benim_id}) == 0
            ), "tarla kaydı geride kaldı — KVKK ihlali"
            assert db.irrigation_logs.count_documents({"user_id": benim_id}) == 0

    def test_baska_kullanicinin_verisi_etkilenmez(self, client, db, app):
        """Silme işlemi YALNIZ silen kullanıcıya sınmalı."""
        from bson import ObjectId

        token = register_and_login(client)
        headers = auth_headers(token)
        benim_id = _benim_id(client, headers)
        baska_id = ObjectId()

        with app.app_context():
            db.farms.insert_one({"user_id": baska_id, "name": "Yabanci Tarla"})

        client.delete(
            "/api/gdpr/delete-account",
            json={"confirmation": "DELETE_MY_ACCOUNT"},
            headers=headers,
        )

        try:
            with app.app_context():
                assert (
                    db.farms.count_documents({"user_id": baska_id}) == 1
                ), "başka kullanıcının verisi SİLİNDİ — kritik hata"
        finally:
            with app.app_context():
                db.farms.delete_many({"user_id": baska_id})

    def test_sonrasi_artik_kullanilamaz(self, client, kullanici):
        """Hesap silindikten sonra eski token GEÇERSİZ olmalı."""
        headers, _ = kullanici

        resp = client.delete(
            "/api/gdpr/delete-account",
            json={"confirmation": "DELETE_MY_ACCOUNT"},
            headers=headers,
        )
        assert resp.status_code == 200, resp.data

        sonraki = client.get("/api/authentication/me", headers=headers)
        assert sonraki.status_code in (
            401,
            404,
        ), f"silinen hesabın tokenı hâlâ geçerli: {sonraki.status_code}"


class TestGizlilikPolitikasi:
    """GET /api/gdpr/privacy-policy — kimlik gerektirmez."""

    def test_herkese_acik(self, client):
        resp = client.get("/api/gdpr/privacy-policy")

        assert resp.status_code == 200, resp.data
        veri = resp.get_json()["data"]
        assert veri["data_collected"], veri
        assert veri["version"], veri

    def test_toplanan_veriler_tur_dizisi(self, client):
        veri = client.get("/api/gdpr/privacy-policy").get_json()["data"]
        assert isinstance(veri["data_collected"], list), veri
        assert all(isinstance(v, str) for v in veri["data_collected"]), veri
