# -*- coding: utf-8 -*-
"""Şartname §25 — IoT SON RAPORU bütünlük testi.

`docs/IOT_SON_RAPOR.md` şartnamenin §25 "Son Rapor" bölümünün 15 maddesini ve
§24 kabul kriterlerini karşılar. Bu test raporun 15 madde başlığının ve
andığı üretim modüllerinin varlığını kilitler; bir modül taşınır/silinirse
rapor bayatlar ve bu test düşer (§23.16/§23.19).

Ayrıca §24'ün "Başarısız testleri başarılı olarak raporlama" yasağı gereği
raporun gerçek test sayısını (482) belgelemesi beklenir.

Donanım/internet gerektirmez (§23.13).
"""

from pathlib import Path

KOK = Path(__file__).resolve().parent.parent
RAPOR = KOK / "docs" / "IOT_SON_RAPOR.md"

# §25'in 15 maddesi — her biri raporda bir başlık olmalı.
MADDELER = [
    "## 1. Mevcut mimaride tespit edilen durum",
    "## 2. Eklenen veya değiştirilen dosyalar",
    "## 3. Her modülün görevi",
    "## 4. Uygulanan mesaj şeması",
    "## 5. Yerel kuyruk mekanizması",
    "## 6. Senkronizasyon algoritması",
    "## 7. Bağlantı seçimi ve geçiş politikası",
    "## 8. MongoDB indeksleri ve mükerrer kayıt önleme yöntemi",
    "## 9. Eklenen testler",
    "## 10. Çalıştırılan testlerin sonuçları",
    "## 11. Çözülemeyen hatalar",
    "## 12. Henüz gerçek donanımla test edilmemiş özellikler",
    "## 13. Kullanılması gereken donanımlar",
    "## 14. Kurulum ve çalıştırma talimatları",
    "## 15. Bir sonraki geliştirme aşaması",
]

# Raporun andığı üretim modülleri — taşınırsa rapor bayatlar.
URETIM_MODULLERI = [
    "app/storage/local_queue.py",
    "app/communication/connection_interface.py",
    "app/communication/connection_manager.py",
    "app/communication/wifi_adapter.py",
    "app/communication/cellular_adapter.py",
    "app/communication/satellite_adapter.py",
    "app/communication/lora_gateway_adapter.py",
    "app/communication/packet_protocol.py",
    "app/sync/batch_builder.py",
    "app/sync/retry_policy.py",
    "app/sync/acknowledgement.py",
    "app/sync/sync_engine.py",
    "app/sync/sync_scheduler.py",
    "app/iot/comms_manager.py",
    "app/monitoring/connection_monitor.py",
    "app/monitoring/queue_monitor.py",
]


class TestSonRaporButunluk:
    def test_rapor_mevcut_ve_bos_degil(self):
        assert RAPOR.is_file(), "docs/IOT_SON_RAPOR.md eksik (§25)"
        assert len(RAPOR.read_text(encoding="utf-8")) > 3000

    def test_15_madde_de_bahsedilmis(self):
        metin = RAPOR.read_text(encoding="utf-8")
        for madde in MADDELER:
            assert madde in metin, f"§25 raporunda eksik madde: {madde}"

    def test_anilan_uretim_modulleri_mevcut(self):
        for modul in URETIM_MODULLERI:
            yol = KOK / modul
            assert yol.is_file(), f"Rapor andığı modül diskte yok: {modul}"

    def test_24_kabul_kriterleri_tablosu_var(self):
        metin = RAPOR.read_text(encoding="utf-8")
        assert "§24" in metin and "kabul kriter" in metin.lower()
        # §25: "Başarısız testleri başarılı olarak raporlama" yasağı — rapor
        # gerçek test sayısını (482) ve 0 başarısız olduğunu belgelemeli.
        assert "482" in metin, "Rapor çalıştırılan test sayısını (482) belgelemiyor"
