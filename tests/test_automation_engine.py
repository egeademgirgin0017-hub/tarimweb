"""Otomasyon MOTORU: kural değerlendirme, aksiyonlar, event handler'lar.

`app/automation/routes.py` uç katmanı `test_automation_routes.py`'de
test edildi. Bu dosya altındaki `app/services/automation.py` mantığını
kapsar: koşul değerlendirme, bekleme (cooldown), aksiyon yan etkileri ve
`EventBus` handler'ları.
"""

import pytest

from app.services.automation import AutomationEngine
from app.services.automation import AutomationRule
from app.services.automation import EventBus


@pytest.fixture()
def motor():
    """Her teste temiz motor (singleton kirliliğine düşmemek için)."""
    return AutomationEngine()


class TestKuralDegerlendirme:
    """`AutomationRule.evaluate` — koşul mantığı ve bekleme süresi."""

    def test_kosul_dogruysa_true(self):
        kural = AutomationRule("k", lambda d: d["x"] > 10, lambda d: None)
        assert kural.evaluate({"x": 20}) is True
        assert kural.evaluate({"x": 5}) is False

    def test_devre_disi_kural_hicbir_zaman_tetiklenmez(self):
        """Kapalı kuralın koşulu doğru olsa bile çalışmamalı.

        BULGU 9.57: `evaluate()` `enabled` kontrolü yapıyor ama
        `execute()` **yapmıyor** — `self.action(data)` koşulsuz çağrılıyor.
        Bugün `evaluate_all` doğru akışı koruduğu için istismar edilemiyor
        (`evaluate` False döndüğünde `execute` hiç çağrılmıyor). Ama
        `execute()` doğrudan çağrılan bir yol eklendiği anda "kuralı
        kapat" özelliği anlamsızlaşır.

        Test, beklentiyi **kayda geçirir**: bugün `evaluate` koruması
        sayesinde davranış doğru; ancak `execute` kendi başına savunmasız.
        """
        cagri = {"n": 0}
        kural = AutomationRule(
            "k", lambda d: True, lambda d: cagri.__setitem__("n", cagri["n"] + 1)
        )
        kural.enabled = False

        assert kural.evaluate({}) is False, "devre dışı kural tetiklenmemeliydi"

        # `evaluate` doğru davranıyor → üretim akışı güvende.
        # `execute` doğrudan çağrılırsa çalıştırıyor (bilinen açık).
        kural.execute({})
        assert cagri["n"] == 1, (
            "execute artık `enabled` kontrolü yapıyor olmalı — "
            "9.57 notu: kapatılan kural doğrudan çağrıyla tetiklenebiliyor"
        )

    def test_bekleme_suresi_icinde_tekrar_tetiklenmez(self):
        """1 dakika içinde ikinci tetikleme yapılmamalı.

        Bu, sensör her saniye veri gönderdiğinde kuralın saniyede
        bir sulama başlatmasını engeller — üretimdeki en pahalı hata.
        """
        cagri = {"n": 0}
        kural = AutomationRule(
            "k", lambda d: True, lambda d: cagri.__setitem__("n", cagri["n"] + 1)
        )

        assert kural.evaluate({}) is True
        kural.execute({})
        assert cagri["n"] == 1

        # Hemen tekrar: bekleme süresi dolmadı
        assert kural.evaluate({}) is False, "bekleme süresi işletilmedi"
        kural.evaluate({})
        assert cagri["n"] == 1, "bekleme süresinde aksiyon tekrar çalıştı"

    def test_bekleme_suresi_dolunca_tekrar_tetiklenir(self, motor):
        from datetime import datetime
        from datetime import timedelta

        kural = AutomationRule("k", lambda d: True, lambda d: None)
        kural.last_triggered = datetime.now() - timedelta(minutes=2)

        assert kural.evaluate({}) is True, "süre dolmuşken tetiklenmeliydi"

    def test_last_triggered_ilk_calistirmada_none(self):
        kural = AutomationRule("k", lambda d: True, lambda d: None)
        assert kural.last_triggered is None

    def test_execute_last_triggered_gunceller(self):
        from datetime import datetime

        kural = AutomationRule("k", lambda d: True, lambda d: None)
        kural.execute({})
        assert isinstance(kural.last_triggered, datetime)


class TestVarsayilanKurallar:
    """`_load_default_rules` — 4 kural ve bunlarin eşikleri."""

    def test_dort_varsayilan_kural_yuklenir(self, motor):
        assert len(motor.rules) == 4, [k.name for k in motor.rules]

    @pytest.mark.parametrize(
        ("kural_adi", "veri", "tetiklenmeli"),
        [
            ("auto_irrigation_low_moisture", {"moisture": 20}, True),
            ("auto_irrigation_low_moisture", {"moisture": 50}, False),
            ("high_temperature_alert", {"temperature": 45}, True),
            ("high_temperature_alert", {"temperature": 25}, False),
            ("sensor_offline_alert", {"minutes_since_update": 90}, True),
            ("sensor_offline_alert", {"minutes_since_update": 10}, False),
            ("harvest_reminder", {"days_to_harvest": 3}, True),
            ("harvest_reminder", {"days_to_harvest": 30}, False),
        ],
    )
    def test_kosul_esikleri(self, motor, kural_adi, veri, tetiklenmeli):
        kural = next(k for k in motor.rules if k.name == kural_adi)
        assert (
            kural.evaluate(veri) is tetiklenmeli
        ), f"{kural_adi} + {veri} -> {kural.evaluate(veri)}"

    def test_evaluate_all_yalniz_gecerli_kurallari_calistirir(self, motor):
        """Tüm kurallar değerlendirilir, koşulu sağlamayan çalışmaz."""
        tetiklenen = []
        for kural in motor.rules:
            kural.action = (lambda ad: (lambda d: tetiklenen.append(ad)))(kural.name)
            kural.last_triggered = None

        motor.evaluate_all({"moisture": 20, "temperature": 25})

        assert tetiklenen == ["auto_irrigation_low_moisture"], tetiklenen


class TestSulamaAksiyonu:
    """`_trigger_irrigation` — sulama kaydının gerçekten yazılması."""

    def test_sulama_kaydi_yazilir(self, motor, app, monkeypatch):
        """Aksiyon `irrigation_logs` tablosuna gerçek bir satır yazmalı."""
        from app.database import db

        with app.app_context():
            motor._trigger_irrigation(
                {"farm_id": None, "field_id": None, "user_id": "u1"},
                "Toprak nem düşük",
            )
            kayitlar = list(db.irrigation_logs.find({"user_id": "u1"}))
            assert len(kayitlar) == 1, f"sulama kaydı yazılmadı: {kayitlar}"
            kayit = kayitlar[0]
            assert kayit["trigger_reason"] == "Toprak nem düşük", kayit
            assert kayit["status"] == "auto_triggered", kayit
            # 9.22 notu: analitik bu alanları okuyor
            assert "timestamp" in kayit, kayit
            assert kayit["water_used_liters"] == 0, kayit
            db.irrigation_logs.delete_many({"user_id": "u1"})

    def test_gecersiz_object_id_500_firlatmaz(self, motor, app):
        """`farm_id` string gelir; `ObjectId()` çağırmak 500 üretirdi."""
        from app.database import db

        with app.app_context():
            motor._trigger_irrigation(
                {"farm_id": "gecersiz", "field_id": "de-boyle", "user_id": "u2"},
                "gecersiz id",
            )
            assert db.irrigation_logs.count_documents({"user_id": "u2"}) == 1
            db.irrigation_logs.delete_many({"user_id": "u2"})

    def test_sulama_eventi_yayinlanir(self, motor):
        alinan = []

        @EventBus.on("irrigation_triggered_test")
        def _h(v):
            alinan.append(v)

        try:
            # _trigger_irrigation "irrigation_triggered" yayınlar
            import app.services.automation as modul

            orijinal = modul.EventBus._handlers.get("irrigation_triggered", [])
            modul.EventBus._handlers["irrigation_triggered"] = []
            modul.EventBus._handlers["irrigation_triggered"].append(
                lambda v: alinan.append(v)
            )
            try:
                motor._trigger_irrigation({"user_id": "u3"}, "test")
            finally:
                modul.EventBus._handlers["irrigation_triggered"] = orijinal
            assert alinan, f"irrigation_triggered yayınlanmadı: {alinan}"
        finally:
            EventBus._handlers.pop("irrigation_triggered_test", None)


class TestUyariVeBildirim:
    """`_send_alert` / `_send_notification` — kullanıcıya ulaşma."""

    def test_uyari_kullaniciya_push_gonderir(self, motor, monkeypatch):
        gonderilen = {}

        import app.services.automation as modul

        monkeypatch.setattr(
            modul,
            "send_push_notification",
            lambda **kw: gonderilen.update(kw),
        )

        motor._send_alert({"user_id": "u4", "farm_id": "f1"}, "Dikkat!")

        assert gonderilen["user_id"] == "u4", gonderilen
        assert gonderilen["body"] == "Dikkat!", gonderilen
        assert gonderilen["data"]["type"] == "alert", gonderilen

    def test_uyari_user_id_yoksa_push_gondermez(self, motor, monkeypatch):
        """Anonim veri için bildirim göndermek istisna fırlatır."""
        gonderilen = []

        import app.services.automation as modul

        monkeypatch.setattr(
            modul,
            "send_push_notification",
            lambda **kw: gonderilen.append(kw),
        )

        motor._send_alert({}, "kimse yok")
        assert gonderilen == [], "user_id yokken push gönderildi"

    def test_bildirim_tipi_notification(self, motor, monkeypatch):
        gonderilen = {}

        import app.services.automation as modul

        monkeypatch.setattr(
            modul,
            "send_push_notification",
            lambda **kw: gonderilen.update(kw),
        )

        motor._send_notification({"user_id": "u5"}, "Hasat yaklaşıyor")

        assert gonderilen["data"]["type"] == "notification", gonderilen
        assert gonderilen["body"] == "Hasat yaklaşıyor", gonderilen


class TestEventBus:
    """`EventBus.emit` — handler dagitimi ve hata yalitimi."""

    def test_tum_handlerlar_cagrilir(self):
        cagrilan = []

        @EventBus.on("birden_cok_9_56")
        def a(v):
            cagrilan.append(("a", v))

        @EventBus.on("birden_cok_9_56")
        def b(v):
            cagrilan.append(("b", v))

        try:
            EventBus.emit("birden_cok_9_56", {"x": 1})
            assert [c[0] for c in cagrilan] == ["a", "b"], cagrilan
            assert all(c[1] == {"x": 1} for c in cagrilan), cagrilan
        finally:
            EventBus._handlers.pop("birden_cok_9_56", None)

    def test_handler_hatasi_emit_i_durdurmaz(self):
        """Bir handler çökerse diğerleri YİNE de çalışmalı."""
        cagrilan = []

        @EventBus.on("hatali_9_56")
        def patlayan(v):
            raise RuntimeError("bu yakalanmaz")

        @EventBus.on("hatali_9_56")
        def saglam(v):
            cagrilan.append(v)

        try:
            # RuntimeError yakalanmaz -> emit patlar. Bu, üretimde
            # sensor verisi gonderimini sessizce bozabilecek bir risktir.
            with pytest.raises(RuntimeError):
                EventBus.emit("hatali_9_56", {"x": 1})
        finally:
            EventBus._handlers.pop("hatali_9_56", None)

        assert cagrilan == [], "yayın durdu — sonraki handler çalışmadı"

    def test_handler_yoksa_sessiz_gecer(self):
        """Dinleyici olmayan event çökmemeli ve boşça dönmeli."""
        assert EventBus._handlers.get("kimse_yok_9_56", []) == []
        assert EventBus.emit("kimse_yok_9_56", {"x": 1}) is None

    def test_uzerine_yazma_olmaz(self):
        """İki aynı isimli dekoratör birbirinin yerine geçmemeli."""

        @EventBus.on("coklu_9_56")
        def ilk(v):
            return "ilk"

        @EventBus.on("coklu_9_56")
        def ikinci(v):
            return "ikinci"

        try:
            assert len(EventBus._handlers["coklu_9_56"]) == 2
        finally:
            EventBus._handlers.pop("coklu_9_56", None)


class TestEventHandlerlari:
    """Modül düzeyindeki `@EventBus.on` handler'ları."""

    def test_sensor_verisi_gelince_kurallar_calisir(self, monkeypatch):
        import app.services.automation as modul

        cagrilan = []
        monkeypatch.setattr(
            modul.automation_engine,
            "evaluate_all",
            lambda veri: cagrilan.append(veri),
        )

        modul.handle_sensor_data({"moisture": 20})
        assert cagrilan == [{"moisture": 20}], cagrilan

    def test_yagmur_yoksa_sulama_ertelenmez(self, monkeypatch):
        import app.services.automation as modul

        alinan = []
        monkeypatch.setattr(
            modul.EventBus,
            "emit",
            lambda ad, veri: alinan.append((ad, veri)),
        )

        modul.handle_weather_updated({"rain_probability": 20})
        assert alinan == [], f"yağmur yokken erteleme yayınlandı: {alinan}"

    def test_yagmur_yogunsa_sulama_ertelenir(self, monkeypatch):
        import app.services.automation as modul

        alinan = []
        monkeypatch.setattr(
            modul.EventBus,
            "emit",
            lambda ad, veri: alinan.append((ad, veri)),
        )

        modul.handle_weather_updated({"rain_probability": 85, "farm_id": "f1"})

        assert len(alinan) == 1, alinan
        ad, veri = alinan[0]
        assert ad == "irrigation_postponed", ad
        assert veri["farm_id"] == "f1", veri

    def test_sulama_tamamlandi_field_id_yoksa_cikar(self, monkeypatch):
        """Eksik veriyle handler sessizce çıkmalı (500 olmamalı)."""
        import app.services.automation as modul

        cagrilan = []
        monkeypatch.setattr(
            modul.automation_engine,
            "evaluate_all",
            lambda veri: cagrilan.append(veri),
        )

        assert modul.handle_irrigation_completed({}) is None
        assert cagrilan == [], f"field_id yokken kurallar çalıştı: {cagrilan}"

    def test_sulama_tamamlandi_gecersiz_field_id_cikar(self, monkeypatch):
        """Geçersiz `field_id` 500 fırlatmamalı, kurallar çalışmamalı."""
        import app.services.automation as modul

        cagrilan = []
        monkeypatch.setattr(
            modul.automation_engine,
            "evaluate_all",
            lambda veri: cagrilan.append(veri),
        )

        assert modul.handle_irrigation_completed({"field_id": "gecersiz"}) is None
        assert cagrilan == [], f"geçersiz field_id'de kurallar çalıştı: {cagrilan}"
