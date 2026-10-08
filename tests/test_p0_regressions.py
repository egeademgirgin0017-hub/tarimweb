"""27.09 P0 kapatma kilit testleri (9.21, 9.22, 9.24, 9.25, 9.23).

Bu dosya, günlükte belgelenen her P0 için "yeniden açılamaz" test yazar.
Kural: test, düzeltilmiş davranışı **üretim yolundan** ölçer. Sadece HTTP kodu
veya "import edilebiliyor" kontrolü yeterli değildir (9.26 / P0-15).
"""

import ast
import inspect
from datetime import UTC
from datetime import datetime

import pytest
from bson import ObjectId

from tests.conftest import auth_headers
from tests.conftest import login_and_token
from tests.conftest import register_and_login
from tests.conftest import register_user
from tests.conftest import uuid_suffix


@pytest.fixture()
def admin_ctx(client, mongodb):
    """Gerçek admin kullanıcı + token (denetim ucu admin istiyor)."""
    email = f"p0-{uuid_suffix()}@ciftci.com"
    register_user(client, email=email)
    token = login_and_token(client, email=email)
    mongodb.users.update_one(
        {"email": email}, {"$set": {"role": "admin", "is_admin": True}}
    )
    return {"client": client, "mongodb": mongodb, "headers": auth_headers(token)}


# ---------------------------------------------------------------------------
# P0-9 — denetim ucu gerçek logla 500 atıyordu
# ---------------------------------------------------------------------------


class TestP09AuditEndpoint:
    """`GET /api/admin/audit` gerçek login logunu 200 + içerikle dönmeli."""

    def test_objectid_user_id_json_serializable(self, admin_ctx):
        """`AuditLogger.log` user_id'yi ObjectId yazar; route çevirmeliydi.

        Önceki hâlde `TypeError: Object of type ObjectId is not JSON
        serializable` → 500. Kilit ölçütü: gerçek log görünür.
        """
        client, mongodb, headers = (
            admin_ctx["client"],
            admin_ctx["mongodb"],
            admin_ctx["headers"],
        )
        oid = mongodb.users.find_one({"email": {"$exists": True}})["_id"]
        mongodb.audit_logs.insert_one(
            {
                "action": "user_login",
                "user_id": oid,  # ObjectId — üretimde bu yazılır
                "resource_type": "device",
                "resource_id": oid,  # ObjectId
                "timestamp": datetime.now(),
                "details": {"ip": "127.0.0.1"},
            }
        )
        resp = client.get("/api/admin/audit?action=user_login", headers=headers)
        assert resp.status_code == 200, resp.get_data(as_text=True)
        log = resp.get_json()["logs"][0]
        # ObjectId'ler STRING olmalı (aksi hâlde 500)
        assert isinstance(log["_id"], str)
        assert log["user_id"] == str(oid)
        assert isinstance(log["resource_id"], str)

    def test_user_id_filtresi_objectid_ile_eslesir(self, admin_ctx):
        """`?user_id=<oid>` string yazıyordu → 200 + total=0 (sessiz boş)."""
        client, mongodb, headers = (
            admin_ctx["client"],
            admin_ctx["mongodb"],
            admin_ctx["headers"],
        )
        # İzole sayım için benzersiz eylem etiketi kullanılır; veritabanı
        # testler arası paylaşıldığı için "total == 1" yerine eyleme özel
        # kayıt sayısı ölçülür.
        action = f"p0_filter_{uuid_suffix()}"
        oid = mongodb.users.find_one({})["_id"]
        mongodb.audit_logs.insert_one(
            {"action": action, "user_id": oid, "timestamp": datetime.now()}
        )
        # Aynı kullanıcıya ait başka (filtre dışı) kayıtlar var: bunlar
        # sonucu 1'in üstüne çıkarmamalı → eylem filtresi birlikte kullanılır.
        resp = client.get(
            f"/api/admin/audit?user_id={oid}&action={action}", headers=headers
        )
        assert resp.status_code == 200
        body = resp.get_json()
        assert body["total"] == 1, "ObjectId filtresi eşleşmedi"
        assert body["logs"][0]["user_id"] == str(oid)

    def test_user_id_filtresi_yabanci_kullaniciyi_almaz(self, admin_ctx):
        """Filtre gerçekten filtreliyor: başka kullanıcının kaydı gelmemeli."""
        client, mongodb, headers = (
            admin_ctx["client"],
            admin_ctx["mongodb"],
            admin_ctx["headers"],
        )
        action = f"p0_yabanci_{uuid_suffix()}"
        mongodb.audit_logs.insert_one(
            {
                "action": action,
                "user_id": mongodb.users.find_one({})["_id"],
                "timestamp": datetime.now(),
            }
        )
        resp = client.get(
            f"/api/admin/audit?action={action}&user_id=000000000000000000000000",
            headers=headers,
        )
        assert resp.status_code == 200
        assert resp.get_json()["total"] == 0

    @pytest.mark.parametrize("param", ["limit", "skip"])
    def test_bozuk_sayisal_parametre_400(self, admin_ctx, param):
        """`?limit=abc` / `?skip=xyz` → 500 ValueError; 400 olmalı."""
        resp = admin_ctx["client"].get(
            f"/api/admin/audit?{param}=abc", headers=admin_ctx["headers"]
        )
        assert resp.status_code == 400, resp.get_data(as_text=True)

    def test_limit_ust_sinirla_kirpilir(self, admin_ctx):
        resp = admin_ctx["client"].get(
            "/api/admin/audit?limit=99999", headers=admin_ctx["headers"]
        )
        assert resp.status_code == 200
        assert resp.get_json()["limit"] == 500


# ---------------------------------------------------------------------------
# P0-10 — otomasyon motoru hiçbir üretim yolundan tetiklenmiyordu
# ---------------------------------------------------------------------------


class TestP10AutomationIsWired:
    """`sensor_data_received` gerçek cihaz yayınında emit EDİLMELİ.

    Önceki hâlde handler kümesi {sensor_data_received, irrigation_completed,
    weather_updated} ile emit kümesi {irrigation_triggered, alert_sent,
    irrigation_postponed} kesişimi BOŞTU → 12 kuralın hiçbiri çalışmıyordu.
    """

    def test_iot_yolu_sensor_data_received_emit_ediyor(self):
        """Kabul kriteri: `EventBus.emit("sensor_data_received", …)` var mı?"""
        import inspect
        import pathlib

        from app.iot import routes as iot_routes

        # app.iot/routes.py -> app/iot/routes/ paketine bolundu; `inspect.getsource`
        # artik yalnizca __init__.py'yi (uc sonda bos re-export) gorur ve emit'i
        # kacirir. Kapsam paketin TUM modulleri olarak okunur, boylece bolme
        # sonrasi bolunen dosyaya kacan emit yine yakalanir.
        pkg_dir = pathlib.Path(inspect.getsourcefile(iot_routes)).parent
        source = "\n".join(
            path.read_text(encoding="utf-8") for path in sorted(pkg_dir.glob("*.py"))
        )
        assert (
            "sensor_data_received" in source
        ), "IoT yolu sensor_data_received emit etmiyor — motor bağlantısız"

    def _cihaz_kur(self, client, mongodb, etiket):
        from app.core.security import hash_device_token

        email = f"p0-iot-{uuid_suffix()}@ciftci.com"
        register_user(client, email=email)
        headers = auth_headers(login_and_token(client, email=email))
        user_id = str(mongodb.users.find_one({"email": email})["_id"])
        farm_id = str(
            mongodb.farms.insert_one(
                {"user_id": user_id, "name": etiket, "city": "Konya"}
            ).inserted_id
        )
        token = f"tok-{uuid_suffix()}"
        device_id = f"ESP-{uuid_suffix()}"
        mongodb.devices.insert_one(
            {
                "user_id": user_id,
                "farm_id": farm_id,
                "device_id": device_id,
                "device_name": "P0 Sensör",
                "device_token_hash": hash_device_token(token),
                "authorized": True,
                "status": "online",
            }
        )
        return {
            "headers": headers,
            "token": token,
            "device_id": device_id,
            "user_id": user_id,
            "farm_id": farm_id,
        }

    def test_gercek_cihaz_yayini_kurali_tetikler(self, client, mongodb):
        """Düşük nem → `auto_irrigation_low_moisture` → `irrigation_logs` kaydı."""
        ctx = self._cihaz_kur(client, mongodb, "P0 Düşük Nem")
        before = mongodb.irrigation_logs.count_documents({})
        resp = client.post(
            "/api/iot/data",
            json={
                "device_id": ctx["device_id"],
                "readings": [{"type": "soil_moisture", "value": 12.0}],
            },
            headers={"device-token": ctx["token"]},
        )
        assert resp.status_code == 200, resp.get_data(as_text=True)
        assert (
            mongodb.irrigation_logs.count_documents({}) == before + 1
        ), "gerçek cihaz yayını kuralı tetiklemedi — motor hâlâ bağlantısız"
        kayit = mongodb.irrigation_logs.find_one({"trigger_reason": "Toprak nem düşük"})
        assert kayit is not None
        # Kayıt gerçek okuyucularla hizalı olmalı (9.22 üçüncü katman):
        # `user_id` (GDPR/analitik) + `timestamp` (energy_optimizer `.hour`).
        assert kayit["user_id"] == ctx["user_id"]
        assert isinstance(kayit["timestamp"], datetime)
        assert kayit["farm_id"] == ctx["farm_id"]

    def test_normal_okuma_kural_tetiklemez(self, client, mongodb):
        """Yüksek nem → sulama kuralı tetiklenmemeli (yanlış pozitif yok)."""
        ctx = self._cihaz_kur(client, mongodb, "P0 Normal Nem")
        before = mongodb.irrigation_logs.count_documents({})
        resp = client.post(
            "/api/iot/data",
            json={
                "device_id": ctx["device_id"],
                "readings": [{"type": "soil_moisture", "value": 70.0}],
            },
            headers={"device-token": ctx["token"]},
        )
        assert resp.status_code == 200
        assert mongodb.irrigation_logs.count_documents({}) == before


# ---------------------------------------------------------------------------
# P0-12 — NoSQL injection 500 + sessizce yok sayılan filtre
# ---------------------------------------------------------------------------


class TestP12InjectionAndFilters:
    """`{"$ne": null}` gövdesi 500 değil 400 dönmeli."""

    @pytest.mark.parametrize(
        "payload",
        [
            {"email": {"$ne": None}, "password": {"$ne": None}},
            {"email": {"$gt": ""}, "password": "x"},
            {"email": {"$regex": ".*"}, "password": "x"},
            {"email": ["a@b.com"], "password": "x"},
        ],
    )
    def test_nosql_govdesi_400(self, client, payload):
        resp = client.post("/api/authentication/login", json=payload)
        assert resp.status_code == 400, resp.get_data(as_text=True)
        assert "error" in resp.get_json()

    def test_crops_farm_id_filtresi_uygulanir(self, client, mongodb):
        """`?farm_id=` yok sayılıyordu: tüm ekinler dönüyordu."""
        email = f"p0-crops-{uuid_suffix()}@ciftci.com"
        register_user(client, email=email)
        headers = auth_headers(login_and_token(client, email=email))
        user_id = str(mongodb.users.find_one({"email": email})["_id"])
        farm_ids = [
            str(
                mongodb.farms.insert_one(
                    {"user_id": user_id, "name": name, "city": "Konya"}
                ).inserted_id
            )
            for name in ("Tarla A", "Tarla B")
        ]
        mongodb.crops.insert_one(
            {"user_id": user_id, "farm_id": farm_ids[0], "crop_name": "Buğday"}
        )
        mongodb.crops.insert_one(
            {"user_id": user_id, "farm_id": farm_ids[1], "crop_name": "Arpa"}
        )
        assert client.get("/api/crops", headers=headers).get_json()["count"] == 2
        body = client.get(
            f"/api/crops?farm_id={farm_ids[0]}", headers=headers
        ).get_json()
        assert body["count"] == 1, "filtre uygulanmadı"
        assert body["crops"][0]["crop_name"] == "Buğday"

    def test_crops_bilinmeyen_tarla_404(self, client):
        email = f"p0-crops2-{uuid_suffix()}@ciftci.com"
        register_user(client, email=email)
        headers = auth_headers(login_and_token(client, email=email))
        resp = client.get(
            "/api/crops?farm_id=000000000000000000000000", headers=headers
        )
        assert resp.status_code == 404


# ---------------------------------------------------------------------------
# P0-8 / P0-11 — boş gövde dürüst olmalı
# ---------------------------------------------------------------------------


class TestP08EmptyExportIsHonest:
    """Kayıt yoksa `X-Data-Rows: 0` — arayüz boş dosya indirmesin."""

    @pytest.fixture()
    def user_ctx(self, client):
        email = f"p0-exp-{uuid_suffix()}@ciftci.com"
        register_user(client, email=email)
        return {
            "client": client,
            "headers": auth_headers(login_and_token(client, email=email)),
        }

    @pytest.mark.parametrize(
        "path",
        [
            "/api/excel/sensors",
            "/api/excel/farms",
            "/api/excel/devices",
            "/api/excel/irrigation",
            "/api/excel/all",
        ],
    )
    def test_bos_excel_sifir_satir_bildirir(self, user_ctx, path):
        resp = user_ctx["client"].get(path, headers=user_ctx["headers"])
        assert resp.status_code == 200
        assert resp.headers["X-Data-Rows"] == "0", path

    def test_bos_rapor_pdf_sifir_satir_bildirir(self, user_ctx):
        for path in ("/api/reports/weekly", "/api/reports/monthly"):
            resp = user_ctx["client"].get(path, headers=user_ctx["headers"])
            assert resp.status_code == 200
            assert resp.headers["X-Data-Rows"] == "0", path

    def test_ayarlar_sayfasi_bos_indirmeyi_engelliyor(self):
        """P0-11 kilidi: düğme `X-Data-Rows: 0` gövdesini reddetmeli."""
        from pathlib import Path

        html = (
            Path(__file__).resolve().parents[1]
            / "frontend"
            / "templates"
            / "ayarlar.html"
        ).read_text(encoding="utf-8")
        assert "X-Data-Rows" in html, "arayüz veri satırı sayısını kontrol etmiyor"
        assert "Number(rows) === 0" in html, "boş gövde reddedilmiyor"


# ---------------------------------------------------------------------------
# P1 — Cascade: tarla silinince bağlı kayıtlar kalıyordu
# ---------------------------------------------------------------------------


class TestFarmDeleteCascade:
    """`DELETE /api/farms/{id}` bağlı kayıtları da temizlemeli.

    Önceden yalnız `farms` siliniyordu; `crops`/`irrigation` `farm_id`'siyle
    birlikte ölü kayıt olarak kalıyor, kullanıcı "çiftliğim temiz" sanıyordu
    (9.24 açık 2 — veri bütünlüğü).
    """

    @pytest.fixture()
    def farm_ctx(self, client, mongodb):
        email = f"p0-cascade-{uuid_suffix()}@ciftci.com"
        register_user(client, email=email)
        headers = auth_headers(login_and_token(client, email=email))
        user_id = str(mongodb.users.find_one({"email": email})["_id"])
        farm_id = str(
            mongodb.farms.insert_one(
                {"user_id": user_id, "name": "Silinecek Tarla", "city": "Konya"}
            ).inserted_id
        )
        mongodb.crops.insert_one(
            {"user_id": user_id, "farm_id": farm_id, "crop_name": "Buğday"}
        )
        mongodb.fields.insert_one(
            {"user_id": user_id, "farm_id": farm_id, "name": "Kuzey"}
        )
        mongodb.irrigation.insert_one(
            {"user_id": user_id, "farm_id": farm_id, "name": "Vana 1"}
        )
        mongodb.irrigation_schedules.insert_one(
            {"user_id": user_id, "farm_id": farm_id, "name": "Plan 1"}
        )
        return {
            "client": client,
            "mongodb": mongodb,
            "headers": headers,
            "farm_id": farm_id,
            "user_id": user_id,
        }

    def test_bagli_kayitlar_silinir(self, farm_ctx):
        resp = farm_ctx["client"].delete(
            f"/api/farms/{farm_ctx['farm_id']}", headers=farm_ctx["headers"]
        )
        assert resp.status_code == 200, resp.get_data(as_text=True)
        mongodb, farm_id = farm_ctx["mongodb"], farm_ctx["farm_id"]
        for collection in ("crops", "fields", "irrigation", "irrigation_schedules"):
            assert (
                mongodb[collection].count_documents({"farm_id": farm_id}) == 0
            ), f"{collection} kaydı kaldı — ölü kayıt"
        assert mongodb.farms.count_documents({"_id": ObjectId(farm_id)}) == 0

    def test_sayim_govdeye_yansir(self, farm_ctx):
        """Kullanıcı neyin silindiğini görmeli (şeffaflık)."""
        resp = farm_ctx["client"].delete(
            f"/api/farms/{farm_ctx['farm_id']}", headers=farm_ctx["headers"]
        )
        body = resp.get_json()
        assert body["cascade"]["crops"] == 1
        assert body["cascade"]["fields"] == 1
        assert body["cascade"]["irrigation"] == 1
        assert body["cascade"]["irrigation_schedules"] == 1

    def test_cihazlar_silinmez_bagi_cozulur(self, farm_ctx):
        """Cihaz kullanıcının envanterindedir; silinmez, yalnız bağı çözülür."""
        mongodb = farm_ctx["mongodb"]
        device_id = mongodb.devices.insert_one(
            {
                "user_id": farm_ctx["user_id"],
                "farm_id": farm_ctx["farm_id"],
                "device_name": "Kuyu Sensörü",
                "status": "offline",
            }
        ).inserted_id
        farm_ctx["client"].delete(
            f"/api/farms/{farm_ctx['farm_id']}", headers=farm_ctx["headers"]
        )
        cihaz = mongodb.devices.find_one({"_id": device_id})
        assert cihaz is not None, "cihaz silinmemeli"
        assert cihaz["farm_id"] is None, "tarla bağı çözülmeli"
        assert cihaz["field_id"] is None

    def test_baska_kullanicinin_tarlasi_etkilenmez(self, farm_ctx):
        """Cascade yalnız silinen tarla bağlı kayıtları temizlemeli."""
        mongodb = farm_ctx["mongodb"]
        other_farm = str(
            mongodb.farms.insert_one(
                {"user_id": "baska-kullanici", "name": "Başka Tarla"}
            ).inserted_id
        )
        mongodb.crops.insert_one(
            {"user_id": "baska-kullanici", "farm_id": other_farm, "crop_name": "Arpa"}
        )
        farm_ctx["client"].delete(
            f"/api/farms/{farm_ctx['farm_id']}", headers=farm_ctx["headers"]
        )
        assert (
            mongodb.crops.count_documents({"farm_id": other_farm}) == 1
        ), "başka kullanıcının verisi silinmemeli"

    def test_yabanci_tarla_404_ve_veri_bozulmaz(self, farm_ctx):
        resp = farm_ctx["client"].delete(
            "/api/farms/000000000000000000000000", headers=farm_ctx["headers"]
        )
        assert resp.status_code == 404
        mongodb, farm_id = farm_ctx["mongodb"], farm_ctx["farm_id"]
        assert mongodb.crops.count_documents({"farm_id": farm_id}) == 1


# ---------------------------------------------------------------------------
# P1 — analytics service artık ölü değil (route'a bağlandı)
# ---------------------------------------------------------------------------


class TestAnalyticsServiceIsReachable:
    """`AnalyticsService` hiçbir route'tan erişilemiyordu (ölü service).

    `users/services.py` ile aynı sınıf tuzak: import edilip yanlış şemayla
    çağrılma riski. Artık `/api/analytics/activity` ve
    `/api/analytics/farm/<id>` uçlarına bağlı.
    """

    @pytest.fixture()
    def ctx(self, client, mongodb):
        email = f"p0-analytics-{uuid_suffix()}@ciftci.com"
        register_user(client, email=email)
        headers = auth_headers(login_and_token(client, email=email))
        user_id = mongodb.users.find_one({"email": email})["_id"]
        farm_id = str(
            mongodb.farms.insert_one(
                {"user_id": str(user_id), "name": "Analiz Tarlası", "city": "Konya"}
            ).inserted_id
        )
        return {
            "client": client,
            "mongodb": mongodb,
            "headers": headers,
            "user_id": user_id,
            "farm_id": farm_id,
        }

    def test_uretimde_route_referansi_var(self):
        """AST kilidi: service en az bir route'tan import edilmeli."""
        import inspect

        from app import routes as app_routes

        source = inspect.getsource(app_routes)
        # Blueprint kaydı + route dosyası import ediliyor olmalı
        assert "analytics" in source, "analytics blueprint kayıtlı değil"
        analytics_src = inspect.getsource(
            __import__("app.analytics", fromlist=["__init__"])
        )
        assert (
            "AnalyticsService" in analytics_src
        ), "ölü service hâlâ route'a bağlanmamış"

    def test_activity_ucu_objectid_kaydi_goruyor(self, ctx):
        """KİLİT: `AuditLogger` ObjectId yazıyor; filtre de ObjectId aramalı.

        Önce filtre string yazıyordu → ObjectId kayıtları **hiç** sayılmıyordu.
        Giriş sırasında zaten bir `user_login` kaydı oluştuğu için taban
        değer ölçülüp yeni kayıtla **fark** assert edilir.
        """
        mongodb = ctx["mongodb"]
        path = "/api/analytics/activity"
        before = ctx["client"].get(path, headers=ctx["headers"]).get_json()
        mongodb.audit_logs.insert_one(
            {
                "action": "p0_benzersiz",
                "user_id": ctx["user_id"],  # ObjectId — üretimde bu yazılır
                "timestamp": datetime.now(),
            }
        )
        after = ctx["client"].get(path, headers=ctx["headers"]).get_json()
        assert (
            after["total_actions"] == before["total_actions"] + 1
        ), "ObjectId audit kaydı sayılmadı"
        # Sıralama eşitlikte belirsiz olabilir; varlığı kontrol et.
        assert any(
            t["_id"] == "p0_benzersiz" for t in after["top_actions"]
        ), "ObjectId audit kaydı top_actions içinde yok"

    def test_farm_analitik_ucu_veri_donuyor(self, ctx):
        resp = ctx["client"].get(
            f"/api/analytics/farm/{ctx['farm_id']}", headers=ctx["headers"]
        )
        assert resp.status_code == 200, resp.get_data(as_text=True)
        body = resp.get_json()
        assert body["farm_name"] == "Analiz Tarlası"
        # Üç bölüm de üretilmeli (metric=all)
        assert set(body) >= {"sensors", "irrigation", "yield"}

    def test_farm_analitik_yabanci_tarla_404(self, ctx):
        other = str(
            ctx["mongodb"]
            .farms.insert_one({"user_id": "baskasi", "name": "Başkasının Tarlası"})
            .inserted_id
        )
        resp = ctx["client"].get(f"/api/analytics/farm/{other}", headers=ctx["headers"])
        assert resp.status_code == 404, "çok kiracılı sızıntı olurdu"

    def test_gecersiz_metric_400(self, ctx):
        resp = ctx["client"].get(
            f"/api/analytics/farm/{ctx['farm_id']}?metric=sql",
            headers=ctx["headers"],
        )
        assert resp.status_code == 400

    def test_uc_giris_korumasi(self, app, ctx):
        """**Ölçülen davranış:** `user_auth_required` JWT'yi bearer **veya
        cookie** üzerinden kabul ediyor (core/security.py). `ctx` test
        client'ı giriş sırasında kalan JWT cookie'sini taşıyor; bu yüzden
        aynı client ile "anonim" istek 200 dönüyor. Bu, mevcut tüm korumalı
        uçlar için de geçerli — yeni bir açık değil.

        Gerçek ölçüm: **hiç giriş yapmamış** bir client reddedilmeli.
        """
        anonymous = app.test_client()
        for path in (
            "/api/analytics/activity",
            f"/api/analytics/farm/{ctx['farm_id']}",
        ):
            resp = anonymous.get(path)
            assert resp.status_code in (401, 403), f"{path} -> {resp.status_code}"


# ---------------------------------------------------------------------------
# P0-16 — arama: ikinci (ölü) modül + kaçışsız regex (ReDoS) + bozuk limit
# ---------------------------------------------------------------------------


class TestSearchSchemaAndSafety:
    """`app/search/` — üç hata 9.31'de düzeltildi.

    1. **İki arama modülü vardı.** `engine.py` ikinci bir blueprint
       tanımlıyordu ama **hiçbir yerde kaydedilmemişti** — yani
       `/api/search/all` ucu **404** veriyordu. Kalan iki test yalnız
       "import edilebiliyor" kontrolüydü (9.26'nın sahte yeşili).
       `engine.py` silindi; tek kaynak `app.search.search_bp`.
    2. **Kullanıcı metni doğrudan `$regex`'e** konuyordu: geçersiz regex
       500, zararlı desen (ReDoS) sorguyu kilitler.
    3. `?limit=abc` `int()` hatasıyla **500** veriyordu.
    """

    @pytest.fixture()
    def ctx(self, client, mongodb):
        from tests.conftest import auth_headers
        from tests.conftest import login_and_token
        from tests.conftest import register_user
        from tests.conftest import uuid_suffix

        email = f"p016-{uuid_suffix()}@ciftci.com"
        register_user(client, email=email)
        token = login_and_token(client, email=email)
        user_id = str(mongodb.users.find_one({"email": email})["_id"])
        return {
            "client": client,
            "mongodb": mongodb,
            "headers": auth_headers(token),
            "user_id": user_id,
        }

    def test_olu_modul_silindi(self):
        """`app.search.engine` ikinci arama modülüydü; geri gelmemeli."""
        import importlib

        with pytest.raises(ModuleNotFoundError):
            importlib.import_module("app.search.engine")

    def test_arama_ucu_kayitli(self, app):
        from app.search import search_bp

        assert any(
            search_bp.name == bp.name for bp in app.blueprints.values()
        ), "arama blueprint'i uygulamaya kaydedilmemiş"

    def test_mahmul_arama_calisiyor(self, ctx):
        """KİLİT: `crop_name` ile yazılan ekin aramada BULUNMALI."""
        farm_id = str(
            ctx["mongodb"]
            .farms.insert_one({"user_id": ctx["user_id"], "name": "Arama Çiftliği"})
            .inserted_id
        )
        ctx["mongodb"].crops.insert_one(
            {
                "user_id": ctx["user_id"],
                "farm_id": farm_id,
                "crop_name": "Buğday",
                "status": "Planlandı",
            }
        )
        resp = ctx["client"].get(
            "/api/search", query_string={"q": "Buğday"}, headers=ctx["headers"]
        )
        assert resp.status_code == 200, resp.get_data(as_text=True)
        body = resp.get_json()
        assert body["count"] == 1, f"mahmul bulunamadı: {body}"
        assert body["results"]["crops"][0]["name"] == "Buğday"

    def test_gecersiz_regex_500_dondurmez(self, ctx):
        """Gecersiz regex sorgu 500 yapmamali; govde tutarli kalmali."""
        for payload in ("[", "(", "a(b", "\\"):
            for path in ("/api/search", "/api/search/suggest"):
                resp = ctx["client"].get(
                    path, query_string={"q": payload}, headers=ctx["headers"]
                )
                assert (
                    resp.status_code == 200
                ), f"{path} {payload!r} -> {resp.status_code}"
                assert resp.get_json() is not None, f"{path} {payload!r} bos govde"

    def test_redos_girdisi_guvenli(self, ctx):
        """Kötü niyetli desen mongos'u kilitlememeli (ReDoS koruması)."""
        resp = ctx["client"].get(
            "/api/search", query_string={"q": "(a+)+$"}, headers=ctx["headers"]
        )
        assert resp.status_code == 200
        assert resp.get_json()["count"] == 0

    def test_bozuk_limit_500_dondurmez(self, ctx):
        """Bozuk limit 500 vermemeli; guvenli varsayilana donmeli."""
        for payload in ("abc", "", "999", "-5", "1.5"):
            resp = ctx["client"].get(
                "/api/search",
                query_string={"q": "a", "limit": payload},
                headers=ctx["headers"],
            )
            assert resp.status_code == 200, f"limit={payload!r} -> {resp.status_code}"
            body = resp.get_json()
            assert "results" in body, f"limit={payload!r} govdesi bozuk: {body}"

    def test_bos_sorgu_200_bos_sonuc(self, ctx):
        resp = ctx["client"].get("/api/search", headers=ctx["headers"])
        assert resp.status_code == 200
        assert resp.get_json()["count"] == 0

    def test_yabanci_kullanici_verisi_gorunmez(self, ctx):
        """Arama **sahiplik filtresi** uygulamalı."""
        ctx["mongodb"].farms.insert_one({"user_id": "baskasi", "name": "Gizli Çiftlik"})
        for path in ("/api/search", "/api/search/suggest"):
            resp = ctx["client"].get(
                path, query_string={"q": "Gizli"}, headers=ctx["headers"]
            )
            assert resp.get_json().get("count", 0) == 0, path


_HASH_SENTINEL = "HASH_SIZDI"
_HASH_YOLLARI = ("list_devices", "get_device", "update_device", "list_farm_devices")


@pytest.fixture()
def device_ctx(client, mongodb):
    """Sahiplik zinciri gerçek şemayla kurulur (farms.user_id)."""
    headers = auth_headers(register_and_login(client))
    user_id = str(mongodb.users.find_one({})["_id"])
    farm_id = str(
        mongodb.farms.insert_one(
            {
                "user_id": user_id,
                "name": "P0 Çiftliği",
                "city": "Konya",
                "created_at": datetime.now(UTC).replace(tzinfo=None),
            }
        ).inserted_id
    )
    device = mongodb.devices.insert_one(
        {
            "user_id": user_id,
            "farm_id": farm_id,
            "device_id": f"ESP-{uuid_suffix()}",
            "device_name": "P0 Cihaz",
            "device_token_hash": _HASH_SENTINEL,
            "status": "offline",
            "last_seen": None,
            "created_at": datetime.now(UTC).replace(tzinfo=None),
        }
    ).inserted_id
    return {
        "client": client,
        "mongodb": mongodb,
        "headers": headers,
        "device_id": str(device),
        "farm_id": farm_id,
    }


class TestP13DeviceTokenHashNeverLeaks:
    """`device_token_hash` = kimlik doğrulama anahtarı; hiçbir uçta görünmemeli.

    `core/security.py:162` bu değeri `find_one` sorgu anahtarı olarak
    kullanıyor; sızması cihaz takdine yeter.
    """

    def _assert_clean(self, payload):
        assert _HASH_SENTINEL not in str(payload), "HASH_SIZDI"

    def test_liste_govdesi_hash_icermez(self, device_ctx):
        resp = device_ctx["client"].get("/api/devices", headers=device_ctx["headers"])
        assert resp.status_code == 200
        self._assert_clean(resp.get_data(as_text=True))

    def test_detay_govdesi_hash_icermez(self, device_ctx):
        resp = device_ctx["client"].get(
            f"/api/devices/{device_ctx['device_id']}", headers=device_ctx["headers"]
        )
        assert resp.status_code == 200
        self._assert_clean(resp.get_data(as_text=True))

    def test_guncelleme_govdesi_hash_icermez(self, device_ctx):
        resp = device_ctx["client"].patch(
            f"/api/devices/{device_ctx['device_id']}",
            json={"device_name": "Yeni Ad"},
            headers=device_ctx["headers"],
        )
        assert resp.status_code == 200
        self._assert_clean(resp.get_data(as_text=True))

    def test_tarla_cihaz_listesi_hash_icermez(self, device_ctx):
        resp = device_ctx["client"].get(
            f"/api/farms/{device_ctx['farm_id']}/devices",
            headers=device_ctx["headers"],
        )
        assert resp.status_code == 200
        self._assert_clean(resp.get_data(as_text=True))

    def test_ast_kilidi_her_yol_hash_temizlemeli(self):
        """Dört yoldan biri temizlenip diğerleri unutulursa yakalar."""
        from app.devices import service

        tree = ast.parse(inspect.getsource(service))
        offenders = [
            node.name
            for node in ast.walk(tree)
            if isinstance(node, ast.FunctionDef)
            and node.name in _HASH_YOLLARI
            and "device_token_hash" not in ast.dump(node)
        ]
        assert not offenders, f"bu yollar hash'i temizlemiyor: {offenders}"
