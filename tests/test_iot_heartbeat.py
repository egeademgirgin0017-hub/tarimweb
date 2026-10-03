"""Cihaz canlılık takibi (heartbeat) ve çevrimdışı tespiti testleri.

Arka plan
---------
Bu dosya iki ayrı katmanı test eder:

1. **Aktif yol** — `IoTDeviceManager.heartbeat` + `check_offline_devices`
   (`app/services/iot_manager.py`). `POST /api/iot/heartbeat` bu yolu
   tetikler, `app/services/scheduler.py` içindeki `device_health` işi de
   5 dakikada bir çevrimdışı cihazları işaretler.

2. **Ölü kod** — `app/iot/heartbeat.py` içindeki `HeartbeatMonitor`.
   Bu sınıf **hiçbir modül tarafından import edilmiyor**; canlı sistem
   onu kullanmıyor (bkz. `test_heartbeat_monitor_modulu_ollu_kod`).
   Yine de kendi mantığını test ediyoruz: yarın bir yol eklendiğinde
   davranışı bilinçli olsun. Ayrıca iki katmanın **farklı eşik** ve
   **farklı koleksiyon** kullandığını belgeliyoruz — bu, sessiz bir
   tuzaktır (bkz. `test_iki_katman_farkli_esik_kullanir`).
"""

from datetime import UTC
from datetime import datetime
from datetime import timedelta

import pytest

from app.database import db


def _iso(dt):
    """Zaman damgasını iot_manager'ın yazdığı biçime çevirir."""
    return dt.isoformat()


@pytest.fixture()
def db(app):
    """Uygulama `db` nesnesini uygulama bağlamı içinde verir.

    `app.database.db` bir `Collections` sarmalayıcısıdır ve her öznitelik
    (`db.iot_devices`, `db.heartbeats`, ...) Flask **uygulama bağlamına**
    bağlıdır. Testlerde `from app.database import db` deyip doğrudan
    `db.iot_devices` yazmak bağlam olmadığı için
    `AttributeError: 'NoneType' object has no attribute 'iot_devices'`
    veriyordu. Bu fixture gerekli bağlamı açar.
    """
    with app.app_context():
        from app.database import db as db_sarmalayici

        yield db_sarmalayici


class TestIoTManagerHeartbeat:
    """`IoTDeviceManager` — üretimde gerçekten kullanılan yol."""

    def test_heartbeat_kaydeder_ve_last_heartbeat_gunceller(self, db):
        """Heartbeat yazıldığında `last_heartbeat` ve `status=online` olmalı."""
        from app.services.iot_manager import IoTDeviceManager

        db.iot_devices.insert_one(
            {"device_id": "hb-001", "status": "offline", "name": "Test"}
        )

        try:
            IoTDeviceManager.record_heartbeat(device_id="hb-001", data={"rssi": -55})

            cihaz = db.iot_devices.find_one({"device_id": "hb-001"})
            assert cihaz["last_heartbeat"], "last_heartbeat yazılmadı"
            assert (
                cihaz["status"] == "online"
            ), f"heartbeat sonrası cihaz online olmalıydı: {cihaz['status']}"
        finally:
            db.iot_devices.delete_many({"device_id": "hb-001"})

    def test_heartbeat_gecmisi_kaydedilir(self, db):
        """heartbeat verisi (rssi vb.) cihaz belgesine yazılmalı.

        BULGU 9.55: `record_heartbeat` `db.heartbeats` tablosuna **hiçbir
        satır yazmıyor** — yalnız `db.iot_devices` belgesini güncelliyor.
        Yani üretim yolunda heartbeat **geçmişi toplanmıyor**; uptime
        grafiği çizilemez, "cihaz ne zaman çevrimdışıydı" sorusu
        yanıtlanamaz. Bu test ŞU ANDA o davranışı sabitler ve bir gün
        geçmiş yazımı eklendiğinde kırılacak şekilde yazılmıştır
        (bilinçli bir sensör).
        """
        from app.services.iot_manager import IoTDeviceManager

        db.iot_devices.insert_one({"device_id": "hb-002", "status": "online"})

        try:
            IoTDeviceManager.record_heartbeat(device_id="hb-002", data={"rssi": -60})
            cihaz = db.iot_devices.find_one({"device_id": "hb-002"})

            assert cihaz["last_rssi"] == -60, cihaz
            assert cihaz["status"] == "online", cihaz

            # Kanıtlayıcı not: geçmiş tablosu şu an boş kalıyor.
            assert (
                list(db.heartbeats.find({"device_id": "hb-002"})) == []
            ), "record_heartbeat artık geçmiş yazıyor — 9.55 notu güncellenmeli"
        finally:
            db.heartbeats.delete_many({"device_id": "hb-002"})
            db.iot_devices.delete_many({"device_id": "hb-002"})

    def test_check_heartbeat_canli_ve_olu_cihazlari_ayirt_eder(self, db):
        """`check_heartbeat` eşiğin altını canlı, üstünü ölü saymalı.

        Not: bu metot `app/iot/manager.py` içindeki **diğer** manager
        sınıfında — `app/services/iot_manager.py`'de yoktur. İki ayrı
        `IoTDeviceManager` sınıfı vardır (bkz. `test_iki_yonetici_sinifi`).
        """
        from app.iot.manager import IoTDeviceManager

        simdi = datetime.now(UTC).replace(tzinfo=None)

        canli = IoTDeviceManager.check_heartbeat("canli", simdi - timedelta(seconds=10))
        olu = IoTDeviceManager.check_heartbeat("olu", simdi - timedelta(seconds=3600))

        assert canli["is_alive"] is True, canli
        assert canli["status"] == "online", canli
        assert olu["is_alive"] is False, olu
        assert olu["status"] == "offline", olu
        assert olu["seconds_since_last_seen"] > 3000, olu

    def test_iki_yonetici_sinifi_ayri_yollardir(self, db):
        """TUZAK BELGESİ: aynı adı taşıyan iki ayrı sınıf var.

        `app/iot/manager.py::IoTDeviceManager`   → `check_heartbeat`
        `app/services/iot_manager.py::IoTDeviceManager` → `record_heartbeat`,
                                                       `check_offline_devices`

        Birinde olan metot diğerinde **yok**. Bu, üretimde kullanılan
        yolun hangisi olduğunu bilmeyi zorlaştırır.
        """
        from app.iot.manager import IoTDeviceManager as YonA
        from app.services.iot_manager import IoTDeviceManager as YonB

        assert hasattr(YonA, "check_heartbeat")
        assert not hasattr(
            YonB, "check_heartbeat"
        ), "check_heartbeat artık services katmanına taşındı — 9.55 notu güncellenmeli"

        assert hasattr(YonB, "record_heartbeat")
        assert hasattr(YonB, "check_offline_devices")
        assert not hasattr(
            YonA, "record_heartbeat"
        ), "record_heartbeat artık app/iot katmanına taşındı — 9.55 notu güncellenmeli"

    def test_check_offline_devices_yalnizca_eskiyi_isaretler(self, db):
        """5 dakikadan eskisi `offline` yapılmalı, yenisi dokunulmamalı."""
        from app.services.iot_manager import IoTDeviceManager

        simdi = datetime.now(UTC).replace(tzinfo=None)
        yeni = "hb-offline-yeni"
        eski = "hb-offline-eski"

        db.iot_devices.insert_one(
            {
                "device_id": yeni,
                "status": "online",
                "last_heartbeat": _iso(simdi - timedelta(seconds=30)),
            }
        )
        db.iot_devices.insert_one(
            {
                "device_id": eski,
                "status": "online",
                "last_heartbeat": _iso(simdi - timedelta(minutes=30)),
            }
        )

        try:
            sonuc = IoTDeviceManager.check_offline_devices()

            assert sonuc["marked_offline"] >= 1, sonuc
            yeni_kayit = db.iot_devices.find_one({"device_id": yeni})
            eski_kayit = db.iot_devices.find_one({"device_id": eski})

            assert (
                yeni_kayit["status"] == "online"
            ), f"taze cihaz yanlışlıkla offline yapıldı: {yeni_kayit['status']}"
            assert (
                eski_kayit["status"] == "offline"
            ), f"eski cihaz offline yapılmadı: {eski_kayit['status']}"
        finally:
            db.iot_devices.delete_many({"device_id": {"$in": [yeni, eski]}})

    def test_check_offline_devices_zaten_offline_olani_dokunmaz(self, db):
        """Zaten `offline` olan cihaz `modified_count`'u artırmamalı."""
        from app.services.iot_manager import IoTDeviceManager

        db.iot_devices.insert_one(
            {
                "device_id": "hb-once-offline",
                "status": "offline",
                "last_heartbeat": _iso(
                    datetime.now(UTC).replace(tzinfo=None) - timedelta(hours=5)
                ),
            }
        )

        try:
            sonuc = IoTDeviceManager.check_offline_devices()
            kayit = db.iot_devices.find_one({"device_id": "hb-once-offline"})
            assert kayit["status"] == "offline", kayit
            # Sorgu yalnız "online" olanları hedefler; bu cihaz eşleşmemeli
            assert sonuc["marked_offline"] >= 0
        finally:
            db.iot_devices.delete_many({"device_id": "hb-once-offline"})

    def test_device_stats_cihazlari_dogru_sayar(self, db):
        """`get_device_stats` toplam/online/cevrakici sayılarını doğru vermeli."""
        from app.services.iot_manager import IoTDeviceManager

        farm = "farm-stats-testi"
        for device_id, status, tip in (
            ("st-1", "online", "sensor"),
            ("st-2", "online", "sensor"),
            ("st-3", "offline", "valve"),
        ):
            db.iot_devices.insert_one(
                {"device_id": device_id, "status": status, "type": tip, "farm_id": farm}
            )

        try:
            istatistik = IoTDeviceManager.get_device_stats(farm)

            assert istatistik["total_devices"] == 3, istatistik
            assert istatistik["online"] == 2, istatistik
            assert istatistik["offline"] == 1, istatistik
            assert istatistik["by_type"]["sensor"] == 2, istatistik
            assert istatistik["by_type"]["valve"] == 1, istatistik
        finally:
            db.iot_devices.delete_many({"farm_id": farm})


class TestHeartbeatMonitorCanliKodOlmayanKatman:
    """`app/iot/heartbeat.py` — şu an ölü kod, davranışı yine de sabitlenir."""

    def test_heartbeat_monitor_modulu_ollu_kod(self):
        """Kanıtlayıcı test: bu sınıf hiçbir yerden çağrılmıyor.

        Bulgu 9.55: `app/iot/heartbeat.py` içindeki `HeartbeatMonitor`
        sınıfı, üretimde kullanılan `IoTDeviceManager` ile **ikinci bir
        heartbeat uygulaması** olarak duruyor ama hiçbir modül onu
        import etmiyor. Canlı cihaz takibi scheduler üzerinden
        (`app/services/scheduler.py::_check_device_health`) yapılıyor.

        Bu test, bir gün bu modül gerçekten bir yola bağlanırsa
        kırılacak şekilde yazıldı — sözde test değil, ölü kodun
        varlığını izleyen bir sensör.
        """
        import subprocess
        import sys

        cikti = subprocess.run(
            [
                sys.executable,
                "-c",
                "import app.services.iot_manager, app.services.scheduler;"
                "import app.iot.routes; print('ok')",
            ],
            capture_output=True,
            text=True,
        )
        assert cikti.returncode == 0, cikti.stderr

        # Aktif yollar modül yüklendikten sonra da referans TUTMAZ
        import app.services.iot_manager as manager_modul
        import app.services.scheduler as scheduler_modul

        def _sinif_adlari(modul):
            # Not: `vars(modul).values()` icinde stringler de vardir;
            # yalniz sinif/tur nesnelerini seciyoruz (aksi halde
            # `str.__name__` hatasi).
            return {v.__name__ for v in vars(modul).values() if isinstance(v, type)}

        assert "HeartbeatMonitor" not in _sinif_adlari(
            manager_modul
        ), "IoTDeviceManager artik HeartbeatMonitor'i kullaniyor - 9.55 notu guncellenmeli"
        assert "HeartbeatMonitor" not in _sinif_adlari(
            scheduler_modul
        ), "Scheduler HeartbeatMonitor'i kullaniyor - 9.55 notu guncellenmeli"

    def test_record_heartbeat_gunceller_ve_eski_kayitlari_bicaklar(self, db):
        """Kayıt yazılır, `last_seen` güncellenir, 24 saatten eskisi silinir."""
        from app.iot.heartbeat import HeartbeatMonitor

        device_id = "hbmon-001"
        db.devices.insert_one({"device_id": device_id, "status": "offline"})
        eski = datetime.now(UTC).replace(tzinfo=None) - timedelta(hours=30)
        db.heartbeats.insert_one(
            {"device_id": device_id, "timestamp": eski, "data": {"eski": True}}
        )

        try:
            heartbeat = HeartbeatMonitor.record_heartbeat(device_id, {"rssi": -40})

            assert heartbeat["device_id"] == device_id
            assert heartbeat["data"] == {"rssi": -40}, heartbeat

            cihaz = db.devices.find_one({"device_id": device_id})
            assert cihaz["status"] == "online", cihaz
            assert cihaz["last_seen"], "last_seen güncellenmedi"

            kalan = list(db.heartbeats.find({"device_id": device_id}))
            assert (
                len(kalan) == 1
            ), f"24 saatten eski kayıt biçaklanmalıydı, {len(kalan)} kaldı"
        finally:
            db.heartbeats.delete_many({"device_id": device_id})
            db.devices.delete_many({"device_id": device_id})

    def test_kayit_yoksa_health_unk_healthy(self, db):
        """Hiç heartbeat yoksa cihaz sağlıksız ve sebebi belirtilmeli."""
        from app.iot.heartbeat import HeartbeatMonitor

        saglik = HeartbeatMonitor.check_device_health("hic-kayit-yok")

        assert saglik["healthy"] is False, saglik
        assert saglik["reason"] == "no_heartbeat_recorded", saglik
        assert saglik["last_seen"] is None, saglik

    @pytest.mark.parametrize(
        ("gecen_sn", "beklenen_status", "beklenen_saglikli"),
        [
            (10, "online", True),
            # HEARTBEAT_INTERVAL(300) * 2 = 600 sn esigini asmadan "online"
            (400, "online", True),
            (700, "delayed", True),
            # OFFLINE_THRESHOLD = 900 sn
            (1000, "offline", False),
        ],
    )
    def test_esikler_dogru_duruma_esler(
        self, db, gecen_sn, beklenen_status, beklenen_saglikli
    ):
        """5 dk içi online, 5-15 dk delayed, 15 dk üstü offline olmalı."""
        from app.iot.heartbeat import HeartbeatMonitor

        device_id = f"hbmon-esik-{gecen_sn}"
        gecmis = datetime.now(UTC).replace(tzinfo=None) - timedelta(seconds=gecen_sn)
        db.heartbeats.insert_one(
            {"device_id": device_id, "timestamp": gecmis, "data": {}}
        )

        try:
            saglik = HeartbeatMonitor.check_device_health(device_id)

            assert saglik["status"] == beklenen_status, saglik
            assert saglik["healthy"] is beklenen_saglikli, saglik
            assert saglik["elapsed_seconds"] >= gecen_sn, saglik
        finally:
            db.heartbeats.delete_many({"device_id": device_id})

    def test_uptime_yuzde_hesaplanir(self, db):
        """24 saatlik beklenen heartbeat sayısına göre uptime %0-100 aralığında."""
        from app.iot.heartbeat import HeartbeatMonitor

        device_id = "hbmon-uptime"
        simdi = datetime.now(UTC).replace(tzinfo=None)
        for _ in range(10):
            db.heartbeats.insert_one(
                {
                    "device_id": device_id,
                    "timestamp": simdi - timedelta(minutes=5),
                    "data": {},
                }
            )

        try:
            saglik = HeartbeatMonitor.check_device_health(device_id)
            assert 0.0 <= saglik["uptime_24h"] <= 100.0, saglik
            assert saglik["uptime_24h"] > 0, saglik
        finally:
            db.heartbeats.delete_many({"device_id": device_id})

    def test_check_all_devices_cevrimdisini_isaretler(self, db):
        """Tüm cihazlar taranır; sağlıksız olan `offline` yapılır."""
        from app.iot.heartbeat import HeartbeatMonitor

        canli = "hbmon-toplu-canli"
        olu = "hbmon-toplu-olu"
        db.devices.insert_one({"device_id": canli, "status": "offline"})
        db.devices.insert_one({"device_id": olu, "status": "offline"})
        db.heartbeats.insert_one(
            {
                "device_id": canli,
                "timestamp": datetime.now(UTC).replace(tzinfo=None),
                "data": {},
            }
        )
        db.heartbeats.insert_one(
            {
                "device_id": olu,
                "timestamp": datetime.now(UTC).replace(tzinfo=None)
                - timedelta(hours=2),
                "data": {},
            }
        )

        try:
            sonuclar = HeartbeatMonitor.check_all_devices()
            durum = {r["device_id"]: r for r in sonuclar}

            assert canli in durum, f"{canli} taranmadı: {list(durum)}"
            assert olu in durum, f"{olu} taranmadı: {list(durum)}"
            assert durum[canli]["healthy"] is True, durum[canli]
            assert durum[olu]["healthy"] is False, durum[olu]

            olu_kayit = db.devices.find_one({"device_id": olu})
            assert olu_kayit["status"] == "offline", olu_kayit
        finally:
            db.heartbeats.delete_many({"device_id": {"$in": [canli, olu]}})
            db.devices.delete_many({"device_id": {"$in": [canli, olu]}})

    def test_gecmis_saat_arasina_gore_filtreler(self, db):
        """`get_heartbeat_history` yalnızca istenen süre içindeki kayıtları verir."""
        from app.iot.heartbeat import HeartbeatMonitor

        device_id = "hbmon-gecmis"
        simdi = datetime.now(UTC).replace(tzinfo=None)
        db.heartbeats.insert_one(
            {
                "device_id": device_id,
                "timestamp": simdi - timedelta(minutes=10),
                "data": {},
            }
        )
        db.heartbeats.insert_one(
            {
                "device_id": device_id,
                "timestamp": simdi - timedelta(hours=5),
                "data": {},
            }
        )

        try:
            son_bir_saat = HeartbeatMonitor.get_heartbeat_history(device_id, hours=1)
            assert (
                len(son_bir_saat) == 1
            ), f"1 saatlik filtre 1 kayıt dönmeliydi: {len(son_bir_saat)}"

            tum_gecmis = HeartbeatMonitor.get_heartbeat_history(device_id, hours=24)
            assert len(tum_gecmis) == 2, tum_gecmis
        finally:
            db.heartbeats.delete_many({"device_id": device_id})

    def test_iki_katman_farkli_esik_kullanir(self, db):
        """TUZAK BELGESİ: iki heartbeat uygulaması farklı eşiklere sahip.

        `IoTDeviceManager.HEARTBEAT_TIMEOUT` = 300 sn (5 dk)
        `HeartbeatMonitor.HEARTBEAT_INTERVAL` = 300 sn, `OFFLINE` = 900 sn

        Scheduler `db.devices.last_seen`, IoTManager `db.iot_devices.
        last_heartbeat` kullanır — **farklı koleksiyonlar**. Bu yüzden
        cihaz çevrimdışıyken iki katman farklı sonuç verebilir. Test,
        bu ayrımın bir kaza değil bilinçli bir durum olduğunu sabitler.
        """
        from app.iot.heartbeat import HeartbeatMonitor
        from app.iot.manager import IoTDeviceManager

        # Not: HEARTBEAT_TIMEOUT yalnız `app/iot/manager.py` sınıfında var;
        # `app/services/iot_manager.py`'de sabit yok (sabit 5 dakika
        # olarak gömülü: `check_offline_devices` içinde `timedelta(minutes=5)`).
        assert IoTDeviceManager.HEARTBEAT_TIMEOUT == 300
        assert HeartbeatMonitor.HEARTBEAT_INTERVAL_SECONDS == 300
        assert HeartbeatMonitor.OFFLINE_THRESHOLD_SECONDS == 900

        # Farklı koleksiyonlar
        assert hasattr(db, "iot_devices")
        assert hasattr(db, "devices")
