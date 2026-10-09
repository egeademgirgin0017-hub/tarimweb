"""Özellik bayrakları (kill-switch) testleri — Faz 2.

Kapsam:
  * varsayılan durum (hiç bayrak yokken her şey AÇIK)
  * middleware yaptırımı: kapatılan özellik 503 döner, sistem ayakta kalır
  * kritik bileşenler kapatılamaz
  * en uzun önek kazanır (/api/iot/ota vs /api/iot)
  * kontrol/sağlık uçları ASLA kapatılmaz
  * güvenli mod: kritik olmayanları kapatır, kritikleri korur
  * DB erişilemezse FAIL-OPEN (sistem kapanmaz)
"""

import pytest
from pymongo.errors import PyMongoError

from tests.conftest import auth_headers
from tests.conftest import register_and_login_email

COLLECTION = "feature_flags"


def _temizle():
    """Bayrak koleksiyonunu ve önbelleği sıfırla."""
    from app.database import db_instance
    from app.services.feature_flags import feature_flags

    db_instance.db[COLLECTION].delete_many({})
    feature_flags.invalidate()


@pytest.fixture()
def bayraklar(app):
    """Her testten ÖNCE ve SONRA bayrakları temizler.

    Testler aynı MongoDB veritabanını paylaşır; temizlik olmazsa bir
    testin kapattığı özellik diğerini kırar (sıra bağımlı kırmızı).
    """
    with app.app_context():
        _temizle()
    yield
    with app.app_context():
        _temizle()


@pytest.fixture()
def admin_headers(client, app):
    """Gerçek admin kullanıcısı için Authorization header'ı.

    Not: Kontrol merkezi API'si artık SADECE "yönetici"yi kabul eder; bu
    fixture'ın "admin"i bilinçli olarak reddedilir (sınırı kanıtlayan test).
    """
    token, email = register_and_login_email(client)
    with app.app_context():
        from app.database import db

        sonuc = db.users.update_one({"email": email}, {"$set": {"role": "admin"}})
        assert sonuc.matched_count == 1, "kullanıcı bulunamadı (test hatası)"
    return auth_headers(token)


@pytest.fixture()
def yonetici_headers(client, app):
    """Gerçek yönetici (en üst rol) kullanıcısı için Authorization header'ı.

    Kontrol merkezi / kill-switch uçları yalnızca bu rolle korunur.
    """
    token, email = register_and_login_email(client)
    with app.app_context():
        from app.database import db

        sonuc = db.users.update_one({"email": email}, {"$set": {"role": "yönetici"}})
        assert sonuc.matched_count == 1, "kullanıcı bulunamadı (test hatası)"
    return auth_headers(token)


@pytest.fixture()
def user_headers(client):
    """Admin OLMAYAN kullanıcı header'ı."""
    token, _ = register_and_login_email(client)
    return auth_headers(token)


# ── Varsayılan durum ────────────────────────────────────────────────────


class TestVarsayilanDurum:
    def test_hic_bayrak_yokken_hepsi_acik(self, app, bayraklar):
        from app.services.feature_flags import feature_flags

        with app.app_context():
            features = feature_flags.describe()
        assert features, "kayıt (registry) boş olmamalı"
        assert all(f["enabled"] for f in features), "varsayılan AÇIK olmalı"

    def test_kayit_kritik_alanlari_tasir(self, app, bayraklar):
        from app.services.feature_flags import feature_flags

        with app.app_context():
            by_key = {f["key"]: f for f in feature_flags.describe()}
        for kritik in ("auth", "database", "iot_devices"):
            assert by_key[kritik]["critical"] is True, kritik

    def test_her_kayit_gerekli_alanlara_sahip(self, app, bayraklar):
        from app.services.feature_flags import feature_flags

        with app.app_context():
            features = feature_flags.describe()
        alanlar = (
            "key",
            "name",
            "desc",
            "critical",
            "enabled",
            "broken",
            "reason",
            "updated_at",
            "updated_by",
            "enforced",
        )
        for f in features:
            for alan in alanlar:
                assert alan in f, f"{f.get('key')} alanı eksik: {alan}"


# ── Middleware yaptırımı ────────────────────────────────────────────────


class TestMiddlewareYaptirimi:
    def test_kapali_ozellik_503_dondurur(self, client, app, bayraklar):
        from app.services.feature_flags import feature_flags

        with app.app_context():
            feature_flags.set_enabled("weather", False, "test", "tester")

        resp = client.get("/api/weather/current")
        assert resp.status_code == 503, resp.status_code
        govde = resp.get_json()
        assert govde["code"] == "feature_disabled"
        assert govde["feature"] == "weather"
        assert resp.headers.get("Retry-After") == "60"

    def test_kapatma_sistemi_durdurmaz(self, client, app, bayraklar):
        """/api/weather kapalıyken sağlık ve diğer uçlar çalışmaya devam etmeli."""
        from app.services.feature_flags import feature_flags

        with app.app_context():
            feature_flags.set_enabled("weather", False, "test", "tester")

        kapali = client.get("/api/weather/current")
        assert kapali.status_code == 503
        assert kapali.get_json()["code"] == "feature_disabled"

        saglik = client.get("/health")
        assert saglik.status_code == 200
        assert isinstance(saglik.get_json(), dict)

        giris = client.get("/login")
        assert giris.status_code == 200
        assert "<html" in giris.get_data(as_text=True).lower()

    def test_kapatilan_ozellik_yeniden_acilinca_gecer(self, client, app, bayraklar):
        from app.services.feature_flags import feature_flags

        with app.app_context():
            feature_flags.set_enabled("weather", False, "test", "tester")
        assert client.get("/api/weather/current").status_code == 503

        with app.app_context():
            feature_flags.set_enabled("weather", True, "", "tester")
        assert client.get("/api/weather/current").status_code != 503

    def test_en_uzun_onek_kazanir(self, app, bayraklar):
        """`ota` kapatılınca /api/iot/ota kapanır ama /api/iot/devices kapanmaz."""
        from app.services.feature_flags import feature_flags

        with app.app_context():
            feature_flags.set_enabled("ota", False, "test", "tester")
            yol_ota = feature_flags.blocking_feature_for_path("/api/iot/ota/check")
            yol_fw = feature_flags.blocking_feature_for_path("/api/iot/firmware/abc")
            yol_cihaz = feature_flags.blocking_feature_for_path("/api/iot/devices")
        assert yol_ota == "ota"
        assert yol_fw == "ota"
        # iot_devices kritik ve daha kısa önek: etkilenmemeli.
        assert yol_cihaz is None

    def test_kontrol_ve_saglik_uclari_asla_kapatilmaz(self, app, bayraklar):
        from app.services.feature_flags import feature_flags

        with app.app_context():
            feature_flags.set_enabled("weather", False, "test", "tester")
            feature_flags.set_enabled("ota", False, "test", "tester")
            for yol in (
                "/health",
                "/metrics",
                "/admin/control",
                "/api/admin/control/features",
                "/admin/login",
            ):
                assert feature_flags.blocking_feature_for_path(yol) is None, yol

    def test_onek_eslesmesi_kelime_sinirinda(self, app, bayraklar):
        """/api/weatherfoo gibi bir yol /api/weather önekiyle eşleşmemeli.

        Burada `path_feature` (saf eşleştirme) kullanılır:
        `blocking_feature_for_path` bayrak AÇIKKEN daima None döner ve
        eşleşme mantığını gizlerdi.
        """
        from app.services.feature_flags import path_feature

        with app.app_context():
            # Kelime sınırı: /api/weatherfoo hiçbir önekle eşleşmez.
            assert path_feature("/api/weatherfoo") is None
            # Tam parent öneki genel (parent) özelliğe map olur.
            assert path_feature("/api/weather") == "weather"
            # Daha spesifik alt yol, alt işleve (sub) map olur.
            assert path_feature("/api/weather/current") == "weather:current"

    def test_eslesmeyen_yol_engellenmez(self, app, bayraklar):
        from app.services.feature_flags import feature_flags

        with app.app_context():
            feature_flags.set_enabled("weather", False, "test", "tester")
            assert feature_flags.blocking_feature_for_path("/api/farms") is None
            assert feature_flags.blocking_feature_for_path("/") is None


# ── Kritik bileşen koruması ─────────────────────────────────────────────


class TestKritikBilesen:
    def test_servis_kritik_bileseni_reddeder(self, app, bayraklar):
        from app.services.feature_flags import feature_flags

        with app.app_context():
            with pytest.raises(ValueError):
                feature_flags.set_enabled("auth", False, "test", "tester")

    def test_api_kritik_bilesende_400_dondurur(
        self, client, yonetici_headers, bayraklar
    ):
        resp = client.post(
            "/api/admin/control/features/auth",
            json={"enabled": False, "reason": "test"},
            headers=yonetici_headers,
        )
        assert resp.status_code == 400, resp.get_json()
        assert "kritik" in resp.get_json()["error"]

    def test_kritik_bilesen_kapali_gorunmez(self, app, bayraklar):
        """Kritik bileşen DB'de kapalı yazılsa bile çalışır kalmalı (savunma)."""
        from app.database import db_instance
        from app.services.feature_flags import feature_flags

        with app.app_context():
            db_instance.db[COLLECTION].update_one(
                {"key": "auth"},
                {"$set": {"key": "auth", "enabled": False}},
                upsert=True,
            )
            feature_flags.invalidate()
            assert feature_flags.is_enabled("auth") is True
            yol = feature_flags.blocking_feature_for_path("/api/authentication/login")
            assert yol is None


# ── API uçları ──────────────────────────────────────────────────────────


class TestKontrolApi:
    def test_listeleme(self, client, yonetici_headers, bayraklar):
        resp = client.get("/api/admin/control/features", headers=yonetici_headers)
        assert resp.status_code == 200, resp.get_json()
        govde = resp.get_json()
        assert govde["safe_mode"] is False
        assert govde["stats"]["total"] == len(govde["features"])
        assert govde["stats"]["disabled"] == 0

    def test_admin_olmayan_403_alir(self, client, user_headers, bayraklar):
        resp = client.get("/api/admin/control/features", headers=user_headers)
        assert resp.status_code == 403

    def test_kimliksiz_401_alir(self, client, bayraklar):
        resp = client.get("/api/admin/control/features")
        assert resp.status_code in (401, 403)

    def test_sirasi_admin_bile_gecemez(self, client, admin_headers, bayraklar):
        """Sınır kanıtı: 'admin' rolü kill-switch uçlarına EREŞEMEZ.

        Kontrol merkezi yalnızca 'yönetici'ye (en üst rol) açıktır; admin
        yetkisi bu API'de yetersizdir. Bu sınır gevşerse rol hiyerarşisi bozulur.
        """
        resp = client.get("/api/admin/control/features", headers=admin_headers)
        assert resp.status_code == 403, resp.get_json()

        kapat = client.post(
            "/api/admin/control/features/weather",
            json={"enabled": False, "reason": "admin denemesi"},
            headers=admin_headers,
        )
        assert kapat.status_code == 403, kapat.get_json()

    def test_ozellik_kapatma_ve_acma(self, client, yonetici_headers, bayraklar):
        kapat = client.post(
            "/api/admin/control/features/weather",
            json={"enabled": False, "reason": "API 429 veriyor"},
            headers=yonetici_headers,
        )
        assert kapat.status_code == 200, kapat.get_json()
        assert kapat.get_json()["enabled"] is False
        assert client.get("/api/weather/current").status_code == 503

        ac = client.post(
            "/api/admin/control/features/weather",
            json={"enabled": True},
            headers=yonetici_headers,
        )
        assert ac.status_code == 200
        assert ac.get_json()["enabled"] is True

    def test_bilinmeyen_ozellik_404(self, client, yonetici_headers, bayraklar):
        resp = client.post(
            "/api/admin/control/features/yok-boyle-birsey",
            json={"enabled": False},
            headers=yonetici_headers,
        )
        assert resp.status_code == 404

    def test_enabled_alani_zorunlu(self, client, yonetici_headers, bayraklar):
        resp = client.post(
            "/api/admin/control/features/weather",
            json={"reason": "alan eksik"},
            headers=yonetici_headers,
        )
        assert resp.status_code == 400

    def test_degisiklik_denetim_kaydina_yazilir(
        self, client, yonetici_headers, bayraklar
    ):
        client.post(
            "/api/admin/control/features/weather",
            json={"enabled": False, "reason": "kanıt"},
            headers=yonetici_headers,
        )
        resp = client.get("/api/admin/control/log", headers=yonetici_headers)
        assert resp.status_code == 200, resp.get_json()
        entries = resp.get_json()["entries"]
        bulundu = any(e["key"] == "weather" and e["reason"] == "kanıt" for e in entries)
        assert bulundu, entries


# ── Güvenli mod ─────────────────────────────────────────────────────────


class TestGuvenliMod:
    def test_guvenli_mod_kritik_olmayanlari_kapatir(
        self, client, yonetici_headers, bayraklar
    ):
        resp = client.post(
            "/api/admin/control/safe-mode",
            json={"enabled": True},
            headers=yonetici_headers,
        )
        assert resp.status_code == 200, resp.get_json()
        assert resp.get_json()["safe_mode"] is True
        assert client.get("/api/weather/current").status_code == 503

    def test_guvenli_mod_kritikleri_korur(
        self, client, app, yonetici_headers, bayraklar
    ):
        client.post(
            "/api/admin/control/safe-mode",
            json={"enabled": True},
            headers=yonetici_headers,
        )
        from app.services.feature_flags import feature_flags

        with app.app_context():
            for kritik in ("auth", "database", "iot_devices"):
                assert feature_flags.is_enabled(kritik) is True, kritik

    def test_guvenli_mod_kapatilinca_geri_acilir(
        self, client, app, yonetici_headers, bayraklar
    ):
        client.post(
            "/api/admin/control/safe-mode",
            json={"enabled": True},
            headers=yonetici_headers,
        )
        client.post(
            "/api/admin/control/safe-mode",
            json={"enabled": False},
            headers=yonetici_headers,
        )
        from app.services.feature_flags import feature_flags

        with app.app_context():
            assert feature_flags.safe_mode() is False
            assert all(f["enabled"] for f in feature_flags.describe())


# ── Fail-open (DB erişilemezse) ─────────────────────────────────────────


class TestFailOpen:
    def test_db_hatasinda_ozellikler_acik_kalir(self, app, bayraklar, monkeypatch):
        """Kill-switch'in kendisi kesinti üretmemeli: okunamazsa AÇIK varsay."""
        from app.services import feature_flags as mod

        class _BoomDB:
            def __getitem__(self, key):
                raise PyMongoError("baglanti yok")

        class _BoomInstance:
            db = _BoomDB()

        monkeypatch.setattr(mod, "db_instance", _BoomInstance())
        mod.feature_flags.invalidate()

        with app.app_context():
            assert mod.feature_flags.is_enabled("weather") is True
            assert all(f["enabled"] for f in mod.feature_flags.describe())
            assert mod.feature_flags.safe_mode() is False


# ── Alt işlevler (sub-features) hiyerarşisi ─────────────────────────────


class TestAltIslevler:
    """Genel -> alt işlev kapatma davranışı.

    İstek: genel kartlar aynı kalır; her genelin alt işlevleri ayrı ayrı
    kapatılıp açılabilir. Parent kapalıysa tüm alt işlevleri de kapalıdır.
    """

    def test_kayit_alt_islevleri_tasir(self, app, bayraklar):
        from app.services.feature_flags import ALL_KEYS
        from app.services.feature_flags import FEATURE_KEYS
        from app.services.feature_flags import SUB_BY_KEY
        from app.services.feature_flags import SUB_FEATURES

        assert SUB_FEATURES, "alt islev kaydi bos olmamali"
        # Her alt işlevin parent'ı geçerli bir genel anahtar olmalı.
        for sub in SUB_FEATURES:
            assert sub["parent"] in FEATURE_KEYS, sub
            assert sub["key"] in SUB_BY_KEY
            assert ":" in sub["key"], sub
        # ALL_KEYS = parent + sub
        assert len(ALL_KEYS) == len(FEATURE_KEYS) + len(SUB_FEATURES)

    def test_describe_alt_islevleri_icerir(self, app, bayraklar):
        from app.services.feature_flags import feature_flags

        with app.app_context():
            feats = feature_flags.describe()
        weather = next(f for f in feats if f["key"] == "weather")
        assert weather["has_subs"] is True
        assert weather["subs"], "weather alt islevleri bos"
        for sub in weather["subs"]:
            for alan in ("key", "name", "desc", "enabled", "prefixes", "parent"):
                assert alan in sub, sub

    def test_varsayilan_hepsi_acik(self, app, bayraklar):
        from app.services.feature_flags import feature_flags

        with app.app_context():
            feats = feature_flags.describe()
            for f in feats:
                assert f["enabled"] is True, f["key"]
                for sub in f["subs"]:
                    assert sub["enabled"] is True, sub["key"]

    def test_alt_islev_kapatinca_sadece_o_kapanir(self, app, bayraklar):
        """/api/weather/forecast kapanır ama /api/weather/current çalışır."""
        from app.services.feature_flags import feature_flags

        with app.app_context():
            feature_flags.set_enabled("weather:forecast", False, "test", "tester")
            assert (
                feature_flags.blocking_feature_for_path("/api/weather/forecast")
                == "weather:forecast"
            )
            assert (
                feature_flags.blocking_feature_for_path("/api/weather/current") is None
            )
            assert feature_flags.is_enabled("weather:forecast") is False
            assert feature_flags.is_enabled("weather:current") is True
            assert feature_flags.is_enabled("weather") is True

    def test_parent_kapaliyken_tum_alt_islevler_kapanir(self, app, bayraklar):
        """Genel 'weather' kapanınca alt işlevler de kapalı sayılır."""
        from app.services.feature_flags import feature_flags

        with app.app_context():
            feature_flags.set_enabled("weather", False, "test", "tester")
            assert feature_flags.is_enabled("weather") is False
            assert feature_flags.is_enabled("weather:current") is False
            assert feature_flags.is_enabled("weather:forecast") is False
            # Yol engellenir; engelleyen anahtar PARENT'tır (üst sebep).
            assert (
                feature_flags.blocking_feature_for_path("/api/weather/current")
                == "weather"
            )
            assert (
                feature_flags.blocking_feature_for_path("/api/weather/forecast")
                == "weather"
            )

    def test_parent_kapaliyken_alt_islev_acilmaz(self, app, bayraklar):
        """Parent kapalıyken alt işlevi açılsa bile yol kapalı kalır."""
        from app.services.feature_flags import feature_flags

        with app.app_context():
            feature_flags.set_enabled("weather", False, "test", "tester")
            feature_flags.set_enabled("weather:current", True, "test", "tester")
            assert feature_flags.is_enabled("weather:current") is False
            assert (
                feature_flags.blocking_feature_for_path("/api/weather/current")
                == "weather"
            )

    def test_kritik_parentin_alt_islevi_kapatilamaz(self, app, bayraklar):
        """auth/iot_devices kritik; alt işlevleri de kapatılamaz."""
        from app.services.feature_flags import feature_flags

        with app.app_context():
            for subkey in ("auth:login", "auth:register", "iot:telemetry"):
                with pytest.raises(ValueError):
                    feature_flags.set_enabled(subkey, False)
                assert feature_flags.is_enabled(subkey) is True
                assert (
                    feature_flags.blocking_feature_for_path("/api/authentication/login")
                    is None
                )

    def test_alt_islev_yeniden_acilinca_gecer(self, app, bayraklar):
        from app.services.feature_flags import feature_flags

        with app.app_context():
            feature_flags.set_enabled("weather:forecast", False, "t", "tester")
            assert (
                feature_flags.blocking_feature_for_path("/api/weather/forecast")
                == "weather:forecast"
            )
            feature_flags.set_enabled("weather:forecast", True, "", "tester")
            assert (
                feature_flags.blocking_feature_for_path("/api/weather/forecast") is None
            )

    def test_guvenli_mod_alt_islevleri_de_kapatir(
        self, client, app, yonetici_headers, bayraklar
    ):
        """Güvenli mod açılınca kritik OLMAYAN alt işlevler de kapanır."""
        from app.services.feature_flags import feature_flags

        client.post(
            "/api/admin/control/safe-mode",
            json={"enabled": True},
            headers=yonetici_headers,
        )
        with app.app_context():
            assert feature_flags.is_enabled("weather:current") is False
            assert feature_flags.is_enabled("auth:login") is True
            assert feature_flags.is_enabled("iot:telemetry") is True


class TestAltIslevApi:
    """Kontrol merkezi API'si alt işlev anahtarlarını kabul eder."""

    def test_api_alt_islev_kapatir(self, client, yonetici_headers, bayraklar):
        kapat = client.post(
            "/api/admin/control/features/weather:forecast",
            json={"enabled": False, "reason": "api test"},
            headers=yonetici_headers,
        )
        assert kapat.status_code == 200, kapat.get_json()
        assert kapat.get_json()["enabled"] is False
        assert client.get("/api/weather/forecast").status_code == 503
        # Kardeş alt işlev çalışır.
        assert client.get("/api/weather/current").status_code != 503

    def test_api_bilinmeyen_alt_islev_404(self, client, yonetici_headers, bayraklar):
        resp = client.post(
            "/api/admin/control/features/weather:yok",
            json={"enabled": False},
            headers=yonetici_headers,
        )
        assert resp.status_code == 404

    def test_api_kritik_alt_islev_400(self, client, yonetici_headers, bayraklar):
        resp = client.post(
            "/api/admin/control/features/auth:login",
            json={"enabled": False},
            headers=yonetici_headers,
        )
        assert resp.status_code == 400
        assert "kritik" in resp.get_json()["error"]

    def test_listeleme_alt_islev_sayisini_doner(
        self, client, yonetici_headers, bayraklar
    ):
        resp = client.get("/api/admin/control/features", headers=yonetici_headers)
        assert resp.status_code == 200, resp.get_json()
        feats = resp.get_json()["features"]
        weather = next(f for f in feats if f["key"] == "weather")
        assert "subs" in weather
        assert weather["subs"]
        subkeys = {s["key"] for s in weather["subs"]}
        assert "weather:current" in subkeys
