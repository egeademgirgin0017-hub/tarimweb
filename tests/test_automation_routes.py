"""Otomasyon uçları: kurallar (listele/oluştur/enable/disable) ve event'ler.

Kapsam notu: `app/automation/routes.py` (204 satır) daha önce yalnız
`test_new_features.py` içinde birkaç çağrıyla dolaylı olarak geziliyordu.
Burada her uç, gerçek yanıt gövdesiyle test edilir.
"""

import pytest

from tests.conftest import auth_headers
from tests.conftest import register_and_login


@pytest.fixture()
def auth(client):
    """(headers, token) döndürür."""
    token = register_and_login(client)
    return auth_headers(token), token


@pytest.fixture()
def temiz_motor(monkeypatch):
    """Otomasyon motorunu izole et: testler birbirini kirletmesin.

    `automation_engine` modül seviyesinde TEK bir örnek (singleton). Test
    içine `add_rule` ile kural eklersen kalıcı olarak kalır ve sonraki
    testler "4 varsayılan kural" sayısını bozar. Bu fixture her teste
    temiz bir motor verir ve eskisini geri yükler.
    """
    from app.services.automation import AutomationEngine

    yeni = AutomationEngine()
    monkeypatch.setattr("app.automation.routes.automation_engine", yeni, raising=False)
    return yeni


class TestKuralListeleme:
    """GET /api/automation/rules"""

    def test_varsayilan_kurallar_listelenir(self, client, auth, temiz_motor):
        headers, _ = auth
        resp = client.get("/api/automation/rules", headers=headers)

        assert resp.status_code == 200, resp.data
        govde = resp.get_json()
        adlar = [k["name"] for k in govde["rules"]]

        assert len(adlar) == 4, govde
        assert "auto_irrigation_low_moisture" in adlar, adlar
        assert "high_temperature_alert" in adlar, adlar
        assert "sensor_offline_alert" in adlar, adlar
        assert "harvest_reminder" in adlar, adlar

    def test_kural_detaylari_tam_donus(self, client, auth, temiz_motor):
        """Her kural name/enabled/last_triggered alanlarını taşımalı."""
        headers, _ = auth
        govde = client.get("/api/automation/rules", headers=headers).get_json()

        for kural in govde["rules"]:
            assert set(kural) == {"name", "enabled", "last_triggered"}, kural
            assert isinstance(kural["enabled"], bool), kural
            # Hiç tetiklenmemişse None olmalı (ISO string değil)
            assert kural["last_triggered"] is None, kural

    def test_kimliksiz_401_doner(self, client, anon_client):
        assert anon_client.get("/api/automation/rules").status_code == 401


class TestKuralOlusturma:
    """POST /api/automation/rules"""

    def gecerli_govde(self, **ek):
        return {
            "name": "test_kural",
            "condition_type": "moisture_low",
            "threshold": 30,
            "action_type": "send_alert",
            **ek,
        }

    def test_gecerli_kural_olusturulur(self, client, auth, temiz_motor):
        headers, _ = auth
        resp = client.post(
            "/api/automation/rules", json=self.gecerli_govde(), headers=headers
        )

        assert resp.status_code == 201, resp.data
        assert resp.get_json()["message"] == "Rule 'test_kural' created"
        assert "test_kural" in [k.name for k in temiz_motor.rules]

    @pytest.mark.parametrize(
        "eksik",
        [
            {"name": None},
            {"condition_type": None},
            {"threshold": None},
        ],
    )
    def test_eksik_alanlar_400(self, client, auth, temiz_motor, eksik):
        headers, _ = auth
        govde = self.gecerli_govde(**eksik)
        resp = client.post("/api/automation/rules", json=govde, headers=headers)

        assert resp.status_code == 400, resp.data
        assert "required" in resp.get_json()["error"]
        assert len(temiz_motor.rules) == 4, "geçersiz kural eklenmemeliydi"

    def test_bos_govde_400(self, client, auth, temiz_motor):
        headers, _ = auth
        resp = client.post("/api/automation/rules", json={}, headers=headers)

        assert resp.status_code == 400
        assert resp.get_json()["error"] == "Request body required"

    def test_gecersiz_kosul_tipi_400_ve_secenekleri_sayar(
        self, client, auth, temiz_motor
    ):
        """Hata mesajı geçerli seçenekleri de listelemeli (kullanıcıyı yönlendirir)."""
        headers, _ = auth
        resp = client.post(
            "/api/automation/rules",
            json=self.gecerli_govde(condition_type="bilinmeyen"),
            headers=headers,
        )

        assert resp.status_code == 400, resp.data
        hata = resp.get_json()["error"]
        assert "Invalid condition_type" in hata, hata
        for secenek in ("moisture_low", "temperature_high", "humidity_low"):
            assert secenek in hata, f"{secenek} seçenek listesinde yok: {hata}"

    def test_gecersiz_eylem_tipi_400(self, client, auth, temiz_motor):
        headers, _ = auth
        resp = client.post(
            "/api/automation/rules",
            json=self.gecerli_govde(action_type="uydurma"),
            headers=headers,
        )

        assert resp.status_code == 400, resp.data
        hata = resp.get_json()["error"]
        assert "Invalid action_type" in hata, hata
        for secenek in ("start_irrigation", "send_alert", "send_notification"):
            assert secenek in hata, f"{secenek} seçenek listesinde yok: {hata}"

    def test_olusturulan_kural_listede_gorunur(self, client, auth, temiz_motor):
        """Yeni kural hemen listelenebilmeli (kalıcı hissi)."""
        headers, _ = auth
        client.post("/api/automation/rules", json=self.gecerli_govde(), headers=headers)

        govde = client.get("/api/automation/rules", headers=headers).get_json()
        adlar = [k["name"] for k in govde["rules"]]
        assert "test_kural" in adlar, adlar
        assert len(adlar) == 5, adlar

    def test_kimliksiz_401_doner(self, client, anon_client):
        resp = anon_client.post("/api/automation/rules", json=self.gecerli_govde())
        assert resp.status_code == 401


class TestKuralAcKapa:
    """POST /api/automation/rules/<ad>/enable|disable"""

    def test_kural_devre_disi_birakilir_ve_tekrar_etkinlestirilir(
        self, client, auth, temiz_motor
    ):
        headers, _ = auth
        ad = "auto_irrigation_low_moisture"

        resp = client.post(f"/api/automation/rules/{ad}/disable", headers=headers)
        assert resp.status_code == 200, resp.data
        assert resp.get_json()["message"] == f"Rule '{ad}' disabled"

        kural = next(k for k in temiz_motor.rules if k.name == ad)
        assert kural.enabled is False, "kural devre dışı kalmadı"

        # Liste uçsunun da devre dışı göstermesi gerekir
        govde = client.get("/api/automation/rules", headers=headers).get_json()
        listelenen = next(k for k in govde["rules"] if k["name"] == ad)
        assert listelenen["enabled"] is False, listelenen

        # Geri aç
        resp = client.post(f"/api/automation/rules/{ad}/enable", headers=headers)
        assert resp.status_code == 200
        assert kural.enabled is True, "kural yeniden etkinleşmedi"

    def test_bilinmeyen_kural_404(self, client, auth, temiz_motor):
        headers, _ = auth

        for eylem in ("enable", "disable"):
            resp = client.post(
                f"/api/automation/rules/olmayan_kural/{eylem}", headers=headers
            )
            assert resp.status_code == 404, f"{eylem}: {resp.data}"
            assert resp.get_json()["error"] == "Rule not found"

    @pytest.mark.parametrize("eylem", ["enable", "disable"])
    def test_kimliksiz_401_doner(self, client, anon_client, eylem):
        resp = anon_client.post(f"/api/automation/rules/bir_kural/{eylem}")
        assert resp.status_code == 401, f"{eylem}: {resp.status_code}"


class TestEventUclari:
    """POST /api/automation/events ve GET /api/automation/events/history"""

    def test_event_yayinlanir_ve_handler_cagrilir(self, client, auth, monkeypatch):
        """EventBus.emit gerçekten handler'lara ulaşmalı."""
        headers, _ = auth
        alinan = {}

        from app.services.automation import EventBus

        @EventBus.on("test_event_9_55")
        def handler(veri):
            alinan["veri"] = veri

        try:
            resp = client.post(
                "/api/automation/events",
                json={"event": "test_event_9_55", "data": {"moisture": 20}},
                headers=headers,
            )

            assert resp.status_code == 200, resp.data
            assert resp.get_json()["message"] == "Event 'test_event_9_55' emitted"
            assert alinan["veri"] == {"moisture": 20}, f"handler veri almadı: {alinan}"
        finally:
            EventBus._handlers.pop("test_event_9_55", None)

    def test_bilinmeyen_event_patlamaz(self, client, auth):
        """Handler'ı olmayan event 200 dönmeli (sessizce yutulmalı)."""
        headers, _ = auth
        resp = client.post(
            "/api/automation/events",
            json={"event": "kimse_dinlemiyor_9_55", "data": {}},
            headers=headers,
        )

        assert resp.status_code == 200, resp.data
        assert "kimse_dinlemiyor_9_55" in resp.get_json()["message"]

    def test_event_adi_eksik_400(self, client, auth):
        headers, _ = auth
        resp = client.post("/api/automation/events", json={"data": {}}, headers=headers)

        assert resp.status_code == 400, resp.data
        assert resp.get_json()["error"] == "event is required"

    def test_event_govdesi_bos_400(self, client, auth):
        headers, _ = auth
        resp = client.post("/api/automation/events", json={}, headers=headers)

        assert resp.status_code == 400
        assert resp.get_json()["error"] == "Request body required"

    def test_gecmis_kullanicinin_audit_kayitlarini_doner(self, client, auth, app):
        """Event geçmişi audit log'larından okunur ve kullanıcıya özeldir."""
        from bson import ObjectId

        from app.database import db

        headers, _ = auth
        with app.app_context():
            benim_id = ObjectId()
            db.audit_logs.insert_one(
                {
                    "user_id": benim_id,
                    "action": "automation_rule_created",
                    "timestamp": __import__("datetime").datetime.now(),
                }
            )
            db.audit_logs.insert_one(
                {
                    "user_id": ObjectId(),
                    "action": "automation_rule_created",
                    "timestamp": __import__("datetime").datetime.now(),
                }
            )

        try:
            govde = client.get(
                "/api/automation/events/history", headers=headers
            ).get_json()
            assert isinstance(govde["events"], list), govde

            # Başka bir kullanıcının kaydı SIZMAZ
            assert all(
                str(e["user_id"]) != str(benim_id) for e in govde["events"]
            ), "başka kullanıcının kaydı sızdı"
            # ObjectId string'e çevrilmiş olmalı (JSON serileştirme)
            for event in govde["events"]:
                assert isinstance(event["_id"], str), event
                assert isinstance(event["user_id"], str), event
        finally:
            with app.app_context():
                db.audit_logs.delete_many({"user_id": benim_id})

    def test_gecmis_limit_parametresi_honlanir(self, client, auth):
        headers, _ = auth
        resp = client.get("/api/automation/events/history?limit=5", headers=headers)

        assert resp.status_code == 200, resp.data
        assert len(resp.get_json()["events"]) <= 5, "limit uygulanmadı"

    @pytest.mark.parametrize("uc", ["/events", "/events/history"])
    def test_kimliksiz_401_doner(self, client, anon_client, uc):
        yontem = anon_client.post if uc == "/events" else anon_client.get
        resp = yontem(f"/api/automation{uc}", json={})
        assert resp.status_code == 401, f"{uc}: {resp.status_code}"
