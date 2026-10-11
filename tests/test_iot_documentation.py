# -*- coding: utf-8 -*-
"""Şartname Aşama 10 — IoT dokümantasyonu bütünlük testi.

Kod kalite kuralı §23.16/§23.19 gereği `docs/IOT_COMMUNICATION.md` sistemin
gerçek durumunu yansıtmalıdır. Bu test dokümanın andığı modül/test/env yollarının
varlığını kilitler; bir dosya taşınır veya silinirse dokümanla birlikte test
düşer ve belge bayatlayamaz.

Donanım/internet gerektirmez (§23.13).
"""

from pathlib import Path

KOK = Path(__file__).resolve().parent.parent
DOKUMAN = KOK / "docs" / "IOT_COMMUNICATION.md"

# Şartname §16 modül tablosunun andığı üretim dosyaları.
URETIM_MODULLERI = [
    "app/communication/connection_interface.py",
    "app/communication/connection_manager.py",
    "app/communication/lora_gateway_adapter.py",
    "app/communication/wifi_adapter.py",
    "app/communication/cellular_adapter.py",
    "app/communication/satellite_adapter.py",
    "app/communication/packet_protocol.py",
    "app/storage/local_queue.py",
    "app/sync/batch_builder.py",
    "app/sync/sync_engine.py",
    "app/sync/acknowledgement.py",
    "app/sync/sync_scheduler.py",
    "app/iot/comms_manager.py",
    "app/iot/routes/sensor.py",
    "app/monitoring/connection_monitor.py",
    "app/monitoring/queue_monitor.py",
]

# Dokümanın §4 test talimatlarında andığı test dosyaları.
TEST_DOSYALARI = [
    "tests/test_iot_message_model.py",
    "tests/test_iot_clock_scenario.py",
    "tests/test_iot_comms.py",
    "tests/test_iot_local_queue.py",
    "tests/test_iot_manager_services.py",
    "tests/test_iot_sync_reliability.py",
    "tests/test_iot_sync_engine.py",
    "tests/test_iot_file_layout.py",
    "tests/test_sync_scheduler.py",
    "tests/test_sync_acknowledgement.py",
    "tests/test_communication_failover.py",
    "tests/test_monitoring.py",
    "tests/test_lot_system.py",
    "tests/test_bulk_modules.py",
]


class TestIoTDokumaniButunluk:
    def test_dokuman_mevcut_ve_bos_degil(self):
        assert DOKUMAN.is_file(), "docs/IOT_COMMUNICATION.md eksik (Aşama 10)"
        assert len(DOKUMAN.read_text(encoding="utf-8")) > 2000

    def test_dokuman_16_modul_yolunu_andigi_gercek_dosyalar(self):
        """§16 modül tablosundaki her yol diskte gerçekten var."""
        eksik = [y for y in URETIM_MODULLERI if not (KOK / y).is_file()]
        assert not eksik, f"dokümanda andığı üretim modülleri yok: {eksik}"

    def test_dokuman_test_yollari_gercek(self):
        """§4 test talimatlarındaki her dosya diskte gerçekten var."""
        eksik = [y for y in TEST_DOSYALARI if not (KOK / y).is_file()]
        assert not eksik, f"dokümanda andığı test dosyaları yok: {eksik}"

    def test_dokumanin_andigi_yollar_metinde_geciyor(self):
        """Belge metni gerçekten bu yolları andığı için kilit anlamlı."""
        metin = DOKUMAN.read_text(encoding="utf-8")
        for yol in URETIM_MODULLERI + TEST_DOSYALARI:
            assert (
                Path(yol).name in metin
            ), f"doküman {Path(yol).name} yolunu andığı hâlde metinde yok"

    def test_dokuman_guvenli_taraf_kuralini_belirtir(self):
        """§21/§23.19: donanım/doğrulanmamış işlev sınırlaması belgede yer alır."""
        metin = DOKUMAN.read_text(encoding="utf-8")
        assert "Bilinen sınırlamalar" in metin
        assert "test adaptörü" in metin.lower()
        assert "gerçek donanım" in metin.lower()

    def test_dokuman_sartname_bolumlerini_karsilar(self):
        """Aşama 10'nun 7 gereksinimi belgede başlık olarak mevcut."""
        metin = DOKUMAN.read_text(encoding="utf-8")
        for baslik in [
            "Mimari",  # 1) mimariyi belgele
            "Kurulum",  # 2) kurulum talimatları
            "ortam değişkenleri",  # 3) ortam değişkenleri
            "Testleri çalıştırma",  # 4) test talimatları
            "donanım gereksinimleri",  # 5) gerçek donanım gereksinimleri
            "sınırlamalar",  # 6) bilinen sınırlamalar
            "Docker",  # 7) docker yapılandırması uyumu
        ]:
            assert (
                baslik.lower() in metin.lower()
            ), f"Aşama 10 gereksinimi eksik: {baslik}"
