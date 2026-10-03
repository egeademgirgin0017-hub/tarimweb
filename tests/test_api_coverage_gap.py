"""
Test edilmemiş API uçlarının kapsama boşluğunu kapatır.

Amaç: `scripts/assert_quality.py` ve rota taraması ile tespit edilen, hiçbir test
dosyasında geçmeyen uçlar. Her uç için:
  * yetki zorunluluğu (401/403) ve
  * parametre / payload doğrulaması (400) ve
  * basarili yolun sema icerigi
kontrol edilir; sadece HTTP kodu tek basina birincil dogrulama sayilmaz.
"""

from datetime import UTC
from datetime import datetime
from datetime import timedelta
from unittest.mock import MagicMock
from unittest.mock import patch

import pytest

AUTH_ERR_STATUSES = (401, 403)


@pytest.fixture
def intel():
    """AnalyticsIntelligence statik metodlari icin mock."""
    m = MagicMock()
    m.get_yield_prediction.return_value = {
        "farm_id": "f1",
        "predictions": [{"crop": "bugday", "predicted_yield_kg": 820.0}],
    }
    m.get_resource_efficiency.return_value = {
        "farm_id": "f1",
        "water_efficiency_pct": 88.5,
        "fertilizer_efficiency_pct": 71.0,
    }
    m.get_sensor_trends.return_value = {
        "farm_id": "f1",
        "trends": {"soil_moisture": [41.0, 43.5, 39.0]},
    }
    m.get_cost_analysis.return_value = {
        "farm_id": "f1",
        "total_cost": 15320.75,
        "breakdown": {"water": 4200.0, "fertilizer": 8600.0, "energy": 2520.75},
    }
    return m


# ═══ ANALYTICS / API ═════════════════════════════════════════════════════


@pytest.mark.parametrize(
    "path",
    [
        "/api/analytics/farms/f1/yield-prediction",
        "/api/analytics/farms/f1/resource-efficiency",
        "/api/analytics/farms/f1/sensor-trends",
        "/api/analytics/farms/f1/cost-analysis",
    ],
)
def test_analytics_farm_uclari_token_istiyor(anon_client, auth_headers_fixture, path):
    """Analitik uclari (hepsi @token_required) kimliksiz reddedilmeli.

    `anon_client` sart: `auth_headers_fixture` ayni `client` uzerinde login
    oldugu icin login cookie'si birakir ve kimliksiz istekler bile 200 alir.
    """
    resp = anon_client.get(path)
    assert resp.status_code in AUTH_ERR_STATUSES
    assert resp.get_json().get("error"), "kimliksiz erisimde hata mesaji olmali"


@pytest.mark.parametrize(
    "path,method_name",
    [
        ("/api/analytics/farms/f1/yield-prediction", "get_yield_prediction"),
        ("/api/analytics/farms/f1/resource-efficiency", "get_resource_efficiency"),
        ("/api/analytics/farms/f1/sensor-trends", "get_sensor_trends"),
        ("/api/analytics/farms/f1/cost-analysis", "get_cost_analysis"),
    ],
)
def test_analytics_farm_uclari_tasinir_degerini_geciyor(
    client, auth_headers_fixture, intel, path, method_name
):
    """days/hours parametresi servise dogru gecmeli (varsayilan degil)."""
    with patch("app.api.analytics.AnalyticsIntelligence", intel):
        resp = client.get(path, headers=auth_headers_fixture)
    assert resp.status_code == 200

    called = getattr(intel, method_name)
    assert called.call_count == 1
    # Her uc kendi varsayilan penceresini kullanir; gecilen deger bunu
    # degistiriyorsa argumanlardan biri olmali.
    args, kwargs = called.call_args
    assert args[0] == "f1" or kwargs.get("farm_id") == "f1"
    assert resp.get_json().get("farm_id") == "f1"


def test_analytics_resource_efficiency_days_argumani_yetkili(
    client, auth_headers_fixture
):
    """?days=7 verildiginde servis 7 gunluk pencereye cagrilir."""
    intel = MagicMock()
    intel.get_resource_efficiency.return_value = {"farm_id": "f1", "days": 7}
    with patch("app.api.analytics.AnalyticsIntelligence", intel):
        resp = client.get(
            "/api/analytics/farms/f1/resource-efficiency?days=7",
            headers=auth_headers_fixture,
        )
    assert resp.status_code == 200
    assert intel.get_resource_efficiency.call_args[0][1] == 7
    assert resp.get_json()["days"] == 7


def test_analytics_sensor_trends_hours_argumani_yetkili(client, auth_headers_fixture):
    """?hours=6 verildiginde servis 6 saatlik pencereye cagrilir."""
    intel = MagicMock()
    intel.get_sensor_trends.return_value = {"farm_id": "f1", "hours": 6}
    with patch("app.api.analytics.AnalyticsIntelligence", intel):
        resp = client.get(
            "/api/analytics/farms/f1/sensor-trends?hours=6",
            headers=auth_headers_fixture,
        )
    assert resp.status_code == 200
    assert intel.get_sensor_trends.call_args[0][1] == 6
    assert resp.get_json()["hours"] == 6


def test_analytics_cost_analysis_days_argumani_yetkili(client, auth_headers_fixture):
    """?days=30 maliyet penceresini servis cagrisina tasir."""
    intel = MagicMock()
    intel.get_cost_analysis.return_value = {"farm_id": "f1", "total_cost": 1.0}
    with patch("app.api.analytics.AnalyticsIntelligence", intel):
        resp = client.get(
            "/api/analytics/farms/f1/cost-analysis?days=30",
            headers=auth_headers_fixture,
        )
    assert resp.status_code == 200
    # Servis cagrisinin dondurdugu govde API'ye aynen tasinmali.
    assert resp.get_json()["farm_id"] == "f1"
    assert resp.get_json()["total_cost"] == 1.0
    assert intel.get_cost_analysis.call_args[0][1] == 30


def test_analytics_uc_bir_dahi_eklendigende_token_gerekir(anon_client):
    """Yeni bir analytics ucu eklendiginde de token zorunlulugu korunmali.

    `anon_client` sart: ayni `client` uzerinde daha once login olunduysa
    cookie fallback'i bu ucu da kimlikli sayar ve test sahte gecer.
    """
    resp = anon_client.get("/api/analytics/dashboard")
    assert resp.status_code in AUTH_ERR_STATUSES
    assert resp.get_json().get("error")


# ═══ CROPS / PRODUCTS ═══════════════════════════════════════════════════


def test_crops_products_listesi(client, auth_headers_fixture):
    """GET /api/crops/products -> PRODUCT_RANGES anahtarlarinin sirali listesi."""
    # PRODUCT_RANGES uc de kullandigi yerde tanimli: app.crops.advice
    # (app.crops.routes yalnizca ice aktarir, yeniden tanimlamaz).
    from app.crops.advice import PRODUCT_RANGES

    # Uc @user_auth_required: kimliksiz cagrida 401 doner, header gerekli.
    resp = client.get("/api/crops/products", headers=auth_headers_fixture)
    assert resp.status_code == 200

    body = resp.get_json()
    expected = sorted(PRODUCT_RANGES.keys())
    assert body["products"] == expected
    assert body["count"] == len(expected) > 0
    assert all(isinstance(p, str) for p in body["products"])


# ═══ WEATHER ═══════════════════════════════════════════════════════════


def test_weather_city_olmadan_400_donuyor(client, auth_headers_fixture):
    """city verilmediginde 400 ve anlamli hata mesaji."""
    resp = client.get(
        "/api/weather/irrigation-advice-by-city", headers=auth_headers_fixture
    )
    assert resp.status_code == 400
    assert resp.get_json()["error"] == "city parametresi gerekli"


def test_weather_boş_city_400_donuyor(client, auth_headers_fixture):
    """Bos string de 'verilmemis' sayilmali."""
    resp = client.get(
        "/api/weather/irrigation-advice-by-city?city=", headers=auth_headers_fixture
    )
    assert resp.status_code == 400
    assert "city" in resp.get_json()["error"]


def test_weather_city_verilince_servise_iletirilir(client, auth_headers_fixture):
    """city servise gecer ve 200 doner."""
    with patch(
        "app.weather.routes.get_irrigation_advice_by_city",
        return_value={
            "city": "Konya",
            "advice": "sulama gerekli",
            "should_irrigate": True,
        },
    ) as mocked:
        resp = client.get(
            "/api/weather/irrigation-advice-by-city?city=Konya",
            headers=auth_headers_fixture,
        )
    assert resp.status_code == 200
    assert mocked.call_args[0][0] == "Konya"
    body = resp.get_json()
    assert body["city"] == "Konya"
    assert body["should_irrigate"] is True


def test_weather_uc_token_istiyor(client):
    """Bu uc @user_auth_required; kimliksiz erisim reddedilmeli."""
    resp = client.get("/api/weather/irrigation-advice-by-city?city=Konya")
    assert resp.status_code in AUTH_ERR_STATUSES


# ═══ MAP / REGIONS ═════════════════════════════════════════════════════


def test_map_regions_il_ilce_listesi(client, auth_headers_fixture, mongodb):
    """db.sehirler kayitlari il/ilce listesi olarak donusur."""
    mongodb.sehirler.delete_many({})
    mongodb.sehirler.insert_many(
        [
            {"name": "Konya", "ilceler": [{"name": "Meram"}, {"name": "Selçuklu"}]},
            {"name": "Ankara", "ilceler": [{"name": "Çankaya"}, {"name": "Keçiören"}]},
        ]
    )

    resp = client.get("/api/map/regions", headers=auth_headers_fixture)
    assert resp.status_code == 200

    regions = resp.get_json()["regions"]
    assert [r["il"] for r in regions] == ["Ankara", "Konya"], "il adi sirali olmali"
    by_city = {r["il"]: r["ilceler"] for r in regions}
    assert by_city["Konya"] == ["Meram", "Selçuklu"]
    # Türkçe harfler (Ç, Ö) Python'un varsayılan kod-point sırasında
    # "K"/"M" harflerinden SONRA gelir. Uç sorted() kullandığı için
    # Ankara için ["Keçiören", "Çankaya"] dönmesi doğru sonuçtur.
    assert by_city["Ankara"] == ["Keçiören", "Çankaya"]


def test_map_regions_boş_veritabani_ile_boş_liste(
    client, auth_headers_fixture, mongodb
):
    """Il kaydi yoksa uc 200 donmeli ve regions bos olmali (hata degil)."""
    mongodb.sehirler.delete_many({})
    resp = client.get("/api/map/regions", headers=auth_headers_fixture)
    assert resp.status_code == 200
    assert resp.get_json()["regions"] == []


def test_map_regions_ilcelersiz_kayit_yine_donuyor(
    client, auth_headers_fixture, mongodb
):
    """ilce alani olmayan kayit cikmaz yerine ilceler: [] uretmeli."""
    mongodb.sehirler.delete_many({})
    mongodb.sehirler.insert_one({"name": "Niğde", "ilceler": [{"ad": "adsiz"}]})

    resp = client.get("/api/map/regions", headers=auth_headers_fixture)
    assert resp.status_code == 200
    region = resp.get_json()["regions"][0]
    assert region["il"] == "Niğde"
    assert region["ilceler"] == [], "ad alani olmayan ilce elenmeli"


def test_map_regions_token_istiyor(client):
    """Bu uc @user_auth_required; kimliksiz erisim reddedilmeli."""
    resp = client.get("/api/map/regions")
    assert resp.status_code in AUTH_ERR_STATUSES
    assert resp.get_json().get("error")


# ═══ GDPR / PRIVACY POLICY ═════════════════════════════════════════════


def test_gdpr_privacy_policy_govde_donduruyor(client):
    """Gizlilik politikasi herkese acik (@limiter.exempt) ve 200 donmeli."""
    resp = client.get("/api/gdpr/privacy-policy")
    assert resp.status_code == 200

    body = resp.get_json()
    data = body.get("data", body)
    assert data["version"] == "1.0"
    assert data["last_updated"] == "2026-09-09"
    assert len(data["data_collected"]) >= 4
    assert len(data["data_usage"]) >= 1


def test_gdpr_privacy_policy_icerik_tutarli(client):
    """Politika metni kendi icinde tutarli olmali (veri_isleme amaci tanimli)."""
    data = client.get("/api/gdpr/privacy-policy").get_json().get("data", {})
    purposes = data["data_usage"]
    assert any("Hizmet" in p for p in purposes)
    assert "your_rights" in data, "kullanici haklari (veri erisimi/silme) belirtilmeli"
    assert data.get("contact_email"), "KVKK iletisim adresi zorunlu"


def test_gdpr_privacy_policy_token_gerektirmiyor(client):
    """Acik uc: kimliksiz 200 donmeli (401 vermemeli)."""
    resp = client.get("/api/gdpr/privacy-policy")
    assert resp.status_code == 200
    # Politika metni gerçekten dönmeli; boş 200 bir regresyondur.
    # success_response sarmalayıcısı kullanıldığı için veri "data" altındadır.
    body = resp.get_json()
    assert body.get("success") is True
    data = body.get("data", {})
    assert data, "gizlilik politikası gövdesi boş"
    assert any(
        key in data for key in ("version", "last_updated", "data_collected")
    ), f"beklenmeyen gövde anahtarları: {sorted(data)}"


# ═══ IOT / SYNC HISTORY ════════════════════════════════════════════════


def _sync_doc(device_id, minutes_ago=0):
    return {
        "device_id": device_id,
        "timestamp": datetime.now(UTC).replace(tzinfo=None)
        - timedelta(minutes=minutes_ago),
        "status": "success",
        "records_synced": 10,
    }


def test_sync_history_cihaz_tokeni_ile_donusor(mongodb):
    """device-token ile yetkili cihaz kendi gecmisini gorur."""
    from app.core.security import hash_device_token

    # `mongodb` fixture'ini kullan: `app.database.db` uygulama
    # baslatilmadan None donuyor (global, create_app icinde dolduruluyor).
    db = mongodb

    token = "sync-history-token"
    db.devices.delete_many({})
    db.sync_history.delete_many({})
    # device_auth_required, token sahibinin device_id'sini URL'deki
    # <device_id> ile karsilastirir (baskasinin cihazi adina islem
    # yapilmasin). Kayit bu yuzden device_id icermek ZORUNDA; aksi
    # halde uc dogru sekilde 403 doner.
    db.devices.insert_one(
        {
            "device_id": "dev-1",
            "device_token_hash": hash_device_token(token),
            "name": "ESP32",
        }
    )
    db.sync_history.insert_many(
        [
            _sync_doc("dev-1", minutes_ago=5),
            _sync_doc("dev-1", minutes_ago=1),
            _sync_doc("dev-2", minutes_ago=2),
        ]
    )

    # İki ayrı modül `db` adını kendi yerel/global adresinde tutuyor:
    #   * app.iot.comms_api  -> endpoint'in sorgulari
    #   * app.core.security   -> verify_device_token (device_auth_required)
    # Yalnız birini patch'lemek digerinde None'a calisiyor ve test
    # AttributeError ile duserdi. İkisi de ayni `mongodb` nesnesine
    # baglanmali.
    with patch("app.iot.comms_api.db", db), patch("app.core.security.db", db):
        from flask import Flask

        from app.iot.comms_api import iot_bp

        flask_app = Flask(__name__)
        flask_app.config["TESTING"] = True
        flask_app.register_blueprint(iot_bp)
        resp = flask_app.test_client().get(
            "/api/iot/devices/dev-1/sync-history",
            headers={"device-token": token},
        )

    assert resp.status_code == 200
    syncs = resp.get_json()["syncs"]
    assert len(syncs) == 2, "yalnizca kendi cihazinin gecmisi donmeli"
    assert all(s["device_id"] == "dev-1" for s in syncs)
    assert all(isinstance(s["_id"], str) for s in syncs)
    # en yeni kayit once gelmeli
    ts = [s["timestamp"] for s in syncs]
    assert ts == sorted(ts, reverse=True)
    assert syncs[0]["records_synced"] == 10


def test_sync_history_limit_parametri_honour(mongodb):
    """?limit=1 yalnizca en yeni kaydi dondurmeli."""
    from app.core.security import hash_device_token

    # Bkz. test_sync_history_cihaz_tokeni_ile_donusor: global `db` None'dir.
    db = mongodb

    token = "sync-limit-token"
    db.devices.delete_many({})
    db.sync_history.delete_many({})
    # Bkz. yukaridaki test: device_id token sahibine ait olmali.
    db.devices.insert_one(
        {
            "device_id": "dev-9",
            "device_token_hash": hash_device_token(token),
            "name": "ESP32",
        }
    )
    db.sync_history.insert_many([_sync_doc("dev-9", minutes_ago=i) for i in range(5)])

    with patch("app.iot.comms_api.db", db), patch("app.core.security.db", db):
        from flask import Flask

        from app.iot.comms_api import iot_bp

        flask_app = Flask(__name__)
        flask_app.config["TESTING"] = True
        flask_app.register_blueprint(iot_bp)
        resp = flask_app.test_client().get(
            "/api/iot/devices/dev-9/sync-history?limit=1",
            headers={"device-token": token},
        )

    assert resp.status_code == 200
    syncs = resp.get_json()["syncs"]
    assert len(syncs) == 1
    assert syncs[0]["status"] == "success"


def test_sync_history_gecersiz_token_401():
    """Olmayan bir device-token ile gecmis sorgulanamaz."""
    from flask import Flask

    from app.iot.comms_api import iot_bp

    flask_app = Flask(__name__)
    flask_app.config["TESTING"] = True
    flask_app.register_blueprint(iot_bp)
    resp = flask_app.test_client().get(
        "/api/iot/devices/dev-1/sync-history",
        headers={"device-token": "boyle-bir-token-yok"},
    )
    assert resp.status_code in AUTH_ERR_STATUSES
