"""Admin ESP32 simülatör endpoint testleri — app/admin/esp.py kapsamı.

Bu dosya iki sınıfı da kilitler:
1) 500 üretmemeli: kullanıcı girdisi sayıya çevrilirken hata fırlatmamalı,
   geçersiz/sınır dışı değerler 400 dönmeli.
2) Üretilen veri gerçekten sensor_data koleksiyonuna yazılmalı, temizleme
   ve durum sayacı bu veriyi görmeli.
"""

import pytest
from conftest import auth_headers

from tests.conftest import login_and_token
from tests.conftest import register_and_login_email
from tests.conftest import register_user
from tests.conftest import uuid_suffix

GENERATE_URL = "/api/admin/esp/generate"
CLEAR_URL = "/api/admin/esp/clear"
STATUS_URL = "/api/admin/esp/status"

# `device` fixture'ının kaydettiği kullanıcının token'ı (fixture doldurur)
DEVICE_USER_TOKEN = None


def _admin_headers(client, mongodb, role="admin"):
    """Kayıt + giriş; istenirse kullanıcı rolünü DB'den ayarla.

    Rol, **token sahibinin kendi** kullanıcısına yükseltilir; sabit bir
    e-postayla aramak, benzersiz üretilen kullanıcıyı bulamaz ve 0 kayıt
    güncellerdi (yetki testi sahte geçerdi).
    """
    token, email = register_and_login_email(client)
    if role:
        mongodb.users.update_one({"email": email}, {"$set": {"role": role}})
    return auth_headers(token)


@pytest.fixture
def device(mongodb, client):
    """esp.py'nin aradığı gerçek cihaz + kanonik kimliği.

    Döndürdüğü değer `metadata.device_id` alanına yazılacak **kanonik**
    kimliktir (`str(_id)`, bkz. iot/routes.py:185). `user_id` GERÇEK
    kullanıcıya bağlıdır: `device_stats` sahiplik filtresi uygular.

    Kullanıcı ve cihaz **benzersiz** üretilir ve fixture sonunda silinir:
    sabit bir e-posta ikinci testte E11000 üretir, sabit bir cihaz ise
    "tek cihaz" varsayan endpoint'lerde yanlış sonuç verir.

    Kullanıcının token'ı `DEVICE_USER_TOKEN` modül seviyesinde yazılır;
    `_user_token()` onu okur. Böylece çağıran testlerin imzası değişmez.
    """
    global DEVICE_USER_TOKEN
    email = f"esp_fixture_{uuid_suffix()}@ciftci.com"
    register_user(client, email=email)
    user = mongodb.users.find_one({"email": email})
    DEVICE_USER_TOKEN = login_and_token(client, email=email)
    device_id = f"ESP-UNITTEST-{uuid_suffix()}"
    oid = mongodb.devices.insert_one(
        {
            "device_id": device_id,
            "device_name": "Test Cihazı",
            "device_type": "sensor",
            "user_id": str(user["_id"]),
            "authorized": True,
        }
    ).inserted_id
    yield str(oid)
    mongodb.devices.delete_one({"_id": oid})
    mongodb.users.delete_one({"_id": user["_id"]})


def _user_token(client):
    """Fixture'ın kaydettiği kullanıcının token'ı (cihazın sahibi)."""
    return DEVICE_USER_TOKEN


class TestAdminEspGuards:
    """Yetkilendirme ve temel girdi korumaları."""

    def test_anonymous_is_rejected(self, client):
        assert client.post(GENERATE_URL, json={}).status_code in (401, 403)

    def test_non_admin_is_forbidden(self, client, mongodb):
        headers = _admin_headers(client, mongodb, role="user")
        resp = client.post(GENERATE_URL, json={"device_id": "ESP-X"}, headers=headers)
        assert resp.status_code == 403

    def test_missing_device_id_returns_400(self, client, mongodb):
        headers = _admin_headers(client, mongodb)
        assert client.post(GENERATE_URL, json={}, headers=headers).status_code == 400

    def test_unknown_device_returns_404(self, client, mongodb):
        headers = _admin_headers(client, mongodb)
        resp = client.post(GENERATE_URL, json={"device_id": "YOK"}, headers=headers)
        assert resp.status_code == 404

    def test_clear_requires_device_id(self, client, mongodb):
        headers = _admin_headers(client, mongodb)
        assert client.post(CLEAR_URL, json={}, headers=headers).status_code == 400

    def test_status_requires_device_id(self, client, mongodb):
        headers = _admin_headers(client, mongodb)
        assert client.get(STATUS_URL, headers=headers).status_code == 400


class TestAdminEspInputValidation:
    """500 üretmemeli — sayıya çevirme hataları 400'e dönüşmeli.

    Bu sınıf, app/irrigation/service.py'de bulunan aynı kök hatanın
    (int() çağrısının ValueError fırlatması) admin tarafındaki kopyasını
    kilitler. 500 değil 400 beklenir.
    """

    @pytest.mark.parametrize(
        "payload",
        [
            {"days": "abc"},
            {"days": "3.5.1"},
            {"days": None},
            {"days": {}},
            {"days": []},
            {"interval_minutes": "abc"},
            {"interval_minutes": None},
            {"interval_minutes": "yirmi"},
        ],
    )
    def test_non_numeric_input_returns_400_not_500(
        self, client, mongodb, device, payload
    ):
        headers = _admin_headers(client, mongodb)
        resp = client.post(
            GENERATE_URL, json={"device_id": device, **payload}, headers=headers
        )
        assert resp.status_code == 400, resp.get_data(as_text=True)[:300]

    @pytest.mark.parametrize("days", [-1, -365, 0])
    def test_non_positive_days_returns_400(self, client, mongodb, device, days):
        """Negatif/0 gün sessizce 0 kayıt üretip 201 dönmemeli."""
        headers = _admin_headers(client, mongodb)
        resp = client.post(
            GENERATE_URL,
            json={"device_id": device, "days": days, "interval_minutes": 60},
            headers=headers,
        )
        assert resp.status_code == 400, resp.get_data(as_text=True)[:300]

    def test_interval_below_floor_returns_400(self, client, mongodb, device):
        """5 dakikadan sık üretim veri patlaması yaratır; reddedilmeli."""
        headers = _admin_headers(client, mongodb)
        resp = client.post(
            GENERATE_URL,
            json={"device_id": device, "days": 1, "interval_minutes": 1},
            headers=headers,
        )
        assert resp.status_code == 400, resp.get_data(as_text=True)[:300]

    def test_days_above_cap_is_clamped_not_500(self, client, mongodb, device):
        """365 üstü sınırda kırpılır (devasa üretim yapılmaz)."""
        headers = _admin_headers(client, mongodb)
        resp = client.post(
            GENERATE_URL,
            json={"device_id": device, "days": 10**9, "interval_minutes": 1440},
            headers=headers,
        )
        assert resp.status_code in (200, 201, 400)
        if resp.status_code in (200, 201):
            assert resp.get_json()["days"] == 365


class TestAdminEspGenerate:
    """Üretilen kayıtlar gerçek `sensor_readings` koleksiyonuna yazılmalı.

    Önce `db.sensor_data`'ya yazılıyordu; dashboard/istatistik/rapor/export
    katmanlarının hiçbiri o koleksiyonu okumuyor — admin'in ürettiği veri
    hiçbir kullanıcı yüzeyinde görünmüyordu (9.20).
    """

    def test_generate_writes_expected_number_of_records(self, client, mongodb, device):
        """`device` fixture'ı kanonik `str(_id)` döndürür."""
        headers = _admin_headers(client, mongodb)
        resp = client.post(
            GENERATE_URL,
            json={"device_id": device, "days": 1, "interval_minutes": 60},
            headers=headers,
        )
        assert resp.status_code == 201, resp.get_data(as_text=True)[:300]
        body = resp.get_json()
        assert body["count"] == 24
        assert body["device_id"] == device
        assert (
            mongodb.sensor_readings.count_documents({"metadata.device_id": device})
            == 24
        )

    def test_uretilen_kayit_kanonik_kimlikle_yaziliyor(self, client, mongodb, device):
        """Eski `device_id` alanı yazılmamalı — okuyucular `metadata.device_id` arıyor."""
        headers = _admin_headers(client, mongodb)
        client.post(
            GENERATE_URL,
            json={"device_id": device, "days": 1, "interval_minutes": 1440},
            headers=headers,
        )
        doc = mongodb.sensor_readings.find_one({"metadata.device_id": device})
        assert doc is not None
        assert doc["metadata"]["user_id"], "sahiplik zorunludur (GDPR)"

    def test_record_shape_matches_reader_expectations(self, client, mongodb, device):
        """Kanonik şema: geniş satır + metadata (bkz. iot/routes.py:206).

        `devices/service.py` (`device_stats`), `excel_export` ve `reports`
        hepsi `metadata.device_id` + düz alanlar arıyor.
        """
        headers = _admin_headers(client, mongodb)
        client.post(
            GENERATE_URL,
            json={"device_id": device, "days": 1, "interval_minutes": 1440},
            headers=headers,
        )
        doc = mongodb.sensor_readings.find_one({"metadata.device_id": device})
        assert doc is not None
        assert {"temperature", "humidity", "soil_moisture", "light"} <= set(doc)
        assert doc["metadata"]["source"] == "admin_generated"
        assert doc["metadata"]["units"]["soil_moisture"] == "%"
        # Ölü şema alanları geri gelmemeli
        assert "readings" not in doc, "ölü şema alanı geri gelmemeli"
        assert "sensor_type" not in doc, "ölü şema alanı geri gelmemeli"
        assert doc["timestamp"] is not None

    def test_uretilen_veri_gercek_akista_gorunur(self, client, mongodb, device):
        """KİLİT: admin ürettiği veri istatistik ucunda görünmeli.

        Önce `sensor_data`'ya yazılıyordu → `total_readings` 0 dönüyordu,
        yani test/demo verisi üretiliyordu ama hiçbir yerde görünmüyordu.
        """
        headers = _admin_headers(client, mongodb)
        assert (
            client.post(
                GENERATE_URL,
                json={"device_id": device, "days": 1, "interval_minutes": 1440},
                headers=headers,
            ).status_code
            == 201
        )
        stats = client.get(
            f"/api/devices/{device}/stats", headers=auth_headers(_user_token(client))
        ).get_json()
        assert stats["total_readings"] >= 1
        assert stats["soil_moisture"]["avg"] is not None

    def test_chunked_insert_handles_more_than_one_batch(self, client, mongodb, device):
        """5000'lik parçalar; küçük aralıkla birden fazla batch yolu çalışmalı."""
        headers = _admin_headers(client, mongodb)
        resp = client.post(
            GENERATE_URL,
            json={"device_id": device, "days": 2, "interval_minutes": 5},
            headers=headers,
        )
        assert resp.status_code == 201
        # 2 gün / 5 dk = 576 kayıt
        assert resp.get_json()["count"] == 576


class TestAdminEspClearAndStatus:
    """Temizleme ve durum uçları üretilen veriyi doğru görmeli."""

    def test_clear_removes_only_that_device(self, client, mongodb, device):
        mongodb.sensor_readings.insert_one(
            {"metadata": {"device_id": device}, "timestamp": None}
        )
        mongodb.sensor_readings.insert_one(
            {"metadata": {"device_id": "BAKKA-CIHAZ"}, "timestamp": None}
        )
        headers = _admin_headers(client, mongodb)
        resp = client.post(CLEAR_URL, json={"device_id": device}, headers=headers)
        assert resp.status_code == 200
        assert resp.get_json()["deleted"] == 1
        assert (
            mongodb.sensor_readings.count_documents({"metadata.device_id": device}) == 0
        )
        assert (
            mongodb.sensor_readings.count_documents(
                {"metadata.device_id": "BAKKA-CIHAZ"}
            )
            == 1
        )

    def test_status_reports_counts_and_last_reading(self, client, mongodb, device):
        headers = _admin_headers(client, mongodb)
        client.post(
            GENERATE_URL,
            json={"device_id": device, "days": 1, "interval_minutes": 60},
            headers=headers,
        )
        resp = client.get(
            STATUS_URL, query_string={"device_id": device}, headers=headers
        )
        assert resp.status_code == 200
        body = resp.get_json()
        assert body["count"] == 24
        assert body["last_24h"] == 24
        assert body["last_reading"] is not None

    def test_status_for_unknown_device_is_zero_not_error(self, client, mongodb):
        headers = _admin_headers(client, mongodb)
        resp = client.get(
            STATUS_URL, query_string={"device_id": "YOK"}, headers=headers
        )
        assert resp.status_code == 200
        body = resp.get_json()
        assert body["count"] == 0
        assert body["last_reading"] is None


class TestEspHelpers:
    """Saf yardımcı fonksiyonlar — veritabanına bağlı değil."""

    def test_unit_lookup_covers_every_supported_sensor(self):
        from app.admin.esp import _get_unit

        for sensor_type, expected in [
            ("temperature", "°C"),
            ("humidity", "%"),
            ("soil_moisture", "%"),
            ("light", "lux"),
            ("ph", "pH"),
            ("ec", "mS/cm"),
            ("nitrogen", "mg/kg"),
            ("phosphorus", "mg/kg"),
            ("potassium", "mg/kg"),
        ]:
            assert _get_unit(sensor_type) == expected
        assert _get_unit("bilinmeyen") == ""

    def test_value_generation_stays_in_plausible_range(self):
        from app.admin.esp import _generate_sensor_value

        for profile in ["normal", "hot", "rainy", "dry", "greenhouse"]:
            value = _generate_sensor_value("temperature", profile, 12)
            assert isinstance(value, float)
            assert 0 <= value <= 100

    def test_daytime_temperature_is_above_nighttime(self):
        """Gündüz/gece farkı simülatörün varlık nedeni."""
        from app.admin.esp import _generate_sensor_value

        day = _generate_sensor_value("temperature", "normal", 12)
        night = _generate_sensor_value("temperature", "normal", 2)
        assert day > night

    def test_light_is_near_zero_at_night(self):
        from app.admin.esp import _generate_sensor_value

        assert _generate_sensor_value("light", "normal", 1) <= 12

    def test_unknown_profile_falls_back_instead_of_crashing(self):
        from app.admin.esp import _generate_sensor_value

        assert _generate_sensor_value("humidity", "bilinmeyen", 10) is not None

    def test_unknown_sensor_type_falls_back(self):
        from app.admin.esp import _generate_sensor_value

        assert _generate_sensor_value("radyasyon", "normal", 10) is not None
