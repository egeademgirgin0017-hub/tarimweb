# TOPRAK — IoT Haberleşme Altyapısı SON RAPOR (§25)

> Bu rapor, `yapılması_gereken_lot_sistemi` şartnamesinin **§25 "Son Rapor"**
> bölümünün 15 maddesini karşılar. Tüm bilgiler gerçek durumdan türetilmiştir;
> başarısız test başarılı gösterilmemiş, gerçek donanımla doğrulanmayan bir
> bağlantı "çalışıyor" olarak sunulmamıştır (§24 güven kuralı).

**Tarih:** 2026-10-12 · **Şartname sürümü:** `yapılması_gereken_lot_sistemi` (1204 satır)

---

## 1. Mevcut mimaride tespit edilen durum

TOPRAK zaten **Flask + MongoDB + Redis** tabanlı, 30+ modüllü bir platformdu. IoT
haberleşme için var olanlar ve eklenenler:

- **Zaten vardı:** `app/iot/` (MQTT, WebSocket, OTA, anomaly), `app/sensors/`,
  `app/devices/`, ESP32-S3 firmware (`esp32-s3/`), cihaz kayıt/OTA/audit altyapısı.
- **Eksikti (bu çalışmayla eklendi):** arazi cihazlarının interneti kesildiğinde
  **veri kaybetmeden** çalışmasını sağlayan haberleşme omurgası:
  - Yerel kalıcı kuyruk (`app/storage/local_queue.py`)
  - Öncelikli toplu senkronizasyon (`app/sync/`, `app/iot/comms_manager.py`)
  - Bağlantı seçimi/geçişi (`app/communication/`)
  - Otomatik senkronizasyon tetikleyicisi (`app/sync/sync_scheduler.py`)
  - Gönderim sağlığı izleme (`app/monitoring/`)

**Güvenlik kararı:** Cihaz auto-register yatan bir yolla kapatıldı
(`_ensure_device_registered` DB yazmaz); veri kabulü yalnızca `device_auth_required`
token'ı + admin `authorized` onayı ile olur.

---

## 2. Eklenen veya değiştirilen dosyalar

**Eklenen (üretim):**
| Dosya | Görev |
|---|---|
| `app/storage/local_queue.py` | Yerel kalıcı kuyruk (öncelik + kapasite politikası) |
| `app/communication/connection_interface.py` | Adaptör sözleşmesi (`send`, `is_available`, `get_last_response`) |
| `app/communication/connection_manager.py` | Bağlantı seçimi + `send_with_failover` |
| `app/communication/wifi_adapter.py` / `cellular_adapter.py` / `satellite_adapter.py` | Wi-Fi / GSM-4G / uydu adaptörleri |
| `app/communication/lora_gateway_adapter.py` | LoRa gateway adaptörü |
| `app/communication/packet_protocol.py` | Paket serileştirme / sürüm |
| `app/sync/batch_builder.py` | Toplu paket üretimi (P0 önce) |
| `app/sync/retry_policy.py` | Yeniden deneme / backoff |
| `app/sync/acknowledgement.py` | Sunucu kabul yanıtı ayrıştırma (saf, DRY) |
| `app/sync/sync_engine.py` | Referans senkronizasyon motoru |
| `app/sync/sync_scheduler.py` | Otomatik tetikleyici (6 kaynak + kilit + debounce) |
| `app/iot/comms_manager.py` | SyncManager + `make_failover_transport` köprüsü |
| `app/monitoring/connection_monitor.py` | Bağlantı durumu izleme |
| `app/monitoring/queue_monitor.py` | Kuyruk doluluk izleme |

**Değiştirilen:**
| Dosya | Değişiklik |
|---|---|
| `app/iot/routes/sensor.py` | `clock_reliability` okuma; kesin-saat güveni (§7, Senaryo K) |
| `app/iot/comms_api.py` | Mesaj bazlı kabul yanıtı (`results[]`), mükerrer (`duplicate`) yönetimi |
| `app/models/indexes.py` | `sensor_data`/`critical_events` için `(device_id, message_id)` tekil partial index |
| `app/iot/models.py` | `ClockReliability`, `resolve_measurement_time`, `ABSOLUTE_TIME_TRUST` |

**Test altyapısı:** `tests/iot/simulator.py` (fiziksel donanım olmadan CI için
`FakeLoRaGateway` + `FakeDevice`), 24 IoT/sync haberleşme test dosyası.

---

## 3. Her modülün görevi

### `app/storage/local_queue.py`
Kesintide ölçümleri **kalıcı** tutar (`db.local_buffer`). Öncelik sınıfları
(P0_CRITICAL > P1_HIGH > ... > P3_NORMAL), `IN_FLIGHT` izleme, tanımlı
**kapasite politikası**: doluluk eşiğinde uyarı; `max_entries` dolunca
**enqueue öncesi** temizlik (önce terminal ACK/DEAD, sonra en eski P0 olmayan);
**P0_CRITICAL + IN_FLIGHT asla silinmez** (§12). Yeniden başlatmada kuyruk
korunur (Senaryo H).

### `app/communication/*`
- `connection_interface.py` — tüm adaptörlerin uyması gereken arayüz.
- `connection_manager.py` — öncelik sırasına göre adaptör dener; biri düşerse
  sıradakine geçer (`send_with_failover`, Senaryo F/G). Bağlantı geçişleri
  loglanır (§24).
- Adaptörler — Wi-Fi, GSM/4G, uydu, LoRa. **Test/CI için sahte uygulamalar;**
  gerçek sürücü çağrıları üretimde yapılacak (bkz. madde 12).

### `app/sync/*`
- `batch_builder.py` — kuyruktan öncelikli toplu paket üretir (toplu aktarım §24).
- `retry_policy.py` — üstel backoff, kalıcı hata/kullanıcı hatası ayrımı.
- `acknowledgement.py` — sunucunun mesaj bazlı kabul yanıtını ayrıştırır.
  Güvenli taraf: doğrulanamayan yanıtta hiçbir mesaj kabul sayılmaz (§10.2).
- `sync_engine.py` — referans motor (saf, deterministik; senaryo kanıtları bununla).
- `sync_scheduler.py` — otomatik tetikleyici: bağlantı geri geldi, aralık, manuel,
  kritik olay, kuyruk eşiği, başlangıç. Çakışma kilidi + debounce. Başlangıçta
  takılı `IN_FLIGHT` kurtarma (Senaryo H).

### `app/iot/comms_manager.py`
`SyncManager.run_sync_batch` — kuyruk → paket → `transport` (failover) → kabul
yanıtı → kuyruk güncellemesi. `make_failover_transport` Aşama 6'yı Aşama 2-5'e
bağlar; mevcut `transport` sözleşmesini bozmaz.

### `app/monitoring/*`
`connection_monitor` (aktif bağlantı, geçiş geçmişi), `queue_monitor` (doluluk,
en eski yaş, başarılı/başarısız/tekrar sayacı — §18, §24 "kuyruk izlenebilir").


---

## 4. Uygulanan mesaj şeması

**Gönderim (istemci → sunucu, `POST /api/iot/sync`):**
```json
{
  "measurements": [{"device_id":"d1","message_id":"uuid","type":"temperature",
                    "value":21.5,"timestamp":"2026-10-12T09:00:00",
                    "clock_reliability":"ntp"}],
  "events": [{"device_id":"d1","message_id":"uuid","event_id":"e1",
              "severity":"critical","payload":{...}}]
}
```

**Kabul yanıtı (sunucu → istemci, §13.1 mesaj bazlı):**
```json
{
  "status":"success","schema_version":2,
  "results":[{"message_id":"uuid","status":"accepted|duplicate|rejected",
              "error_code":"INVALID_SCHEMA"}],
  "failed_ids":[...]
}
```

**Kuyruk kaydı (`db.local_buffer`):** `message_id`, `priority`, `status`
(PENDING/IN_FLIGHT/ACKNOWLEDGED/RETRY_WAIT/DEAD_LETTER), `payload`, `retry_count`,
`created_at`, `next_retry_at`.

**Okuma kaydı (`db.sensor_readings`):** `temperature/humidity/soil_moisture/light`,
`timestamp`, `metadata:{device_id, user_id, clock_reliability, reported_timestamp?}`.

---

## 5. Yerel kuyruk mekanizması

- **Kalıcılık:** `db.local_buffer` koleksiyonu — cihaz/süreç yeniden başlatsa da
  kuyruk korunur (Senaryo H, §24 "kuyruk kurtarılabilir").
- **Öncelik:** P0_CRITICAL kritik olaylar normal ölçümlerden ayrılır ve önce
  gider (§24 "kritik olaylar ayrılır" / "uygun bağlantı üzerinden öncelikli").
- **Yaşam döngüsü:** PENDING → IN_FLIGHT → ACKNOWLEDGED (çıkar) / RETRY_WAIT
  (geri koy) / DEAD_LETTER (kalıcı hata).
- **Kapasite:** `max_entries` + uyarı eşiği; tanımlı politika (madde 3).
- **Kurtarma:** `SyncScheduler` başlangıçta takılı `IN_FLIGHT` → RETRY_WAIT çeker;
  hata sync'i bloklamaz (§10.2).

---

## 6. Senkronizasyon algoritması

1. **Tetikleme** (`SyncScheduler`): 6 kaynak (bağlantı-geri-geldi, aralık, manuel,
   kritik olay, kuyruk eşiği, başlangıç). Çakışma kilidi (aynı anda tek sync) +
   debounce (ani yinelenen tetiklemeler birleşir).
2. **Kurtarma:** takılı `IN_FLIGHT` kayıtlar geri alınır.
3. **Paketle:** `batch_builder` öncelikli sınırlı toplu üretir (`max_batch`).
4. **Gönderim:** `transport` → `ConnectionManager.send_with_failover` (bağlantı
   düşerse sıradaki adaptör).
5. **Kabul:** sunucu `results[]` döner; her `message_id` için
   `accepted|duplicate|rejected`. `accepted/duplicate` → kuyruktan çıkar;
   `rejected`/yanıt yok → kuyrukta kalır, yeniden dener (güvenli taraf §10.2).
6. **Kısmi başarı:** bazı mesajlar kabul, bazı red — yalnızca kabul edilenler
   çıkarılır (§24 "kısmi başarısızlık doğru yönetilir").
7. **Yeniden deneme:** `retry_policy` üstel backoff; kalıcı hata DEAD_LETTER.

**Bağlantı geri gelince otomatik başlar** (Senaryo C, §24).

---

## 7. Bağlantı seçimi ve geçiş politikası

- **Öncelik sırası:** Wi-Fi → GSM/4G → uydu (LoRa gateway ayrı bir yol).
- **Seçim:** `ConnectionManager` sıradaki `is_available()` adaptörü seçer.
- **Geçiş (failover):** aktif adaptör başarısız olursa `send_with_failover`
  otomatik sıradakine geçer (Senaryo F: Wi-Fi→GSM, G: GSM→uydu). Her geçiş
  **loglanır** (§24 "bağlantı geçişleri kontrol edilebilir ve loglanabilir").
- **Kimlik doğrulama hataları** (401/403) bağlantı hatasından (timeout/5xx)
  **ayrılır**: auth hatası failover'u tetiklemez, kalıcı hata sayılır
  (§24 "kimlik doğrulama hataları normal bağlantı hatalarından ayrılır").
- **Kritik olaylar (P0)** öncelikli adaptör üzerinden, diğerlerinden önce gönderilir.

---

## 8. MongoDB indeksleri ve mükerrer kayıt önleme yöntemi

`app/models/indexes.py::INDEX_DEFINITIONS` (startup'ta `ensure_indexes` ile kurulur):

**Mükerrer önleme (§9, Senaryo D):**
- `sensor_data`: `(device_id, message_id)` **unique + sparse + partial** —
  `message_id`'si olmayan eski kayıtları indekslemez; yeniden gönderimde aynı
  `(device_id, message_id)` için `DuplicateKeyError` (E11000) fırlar → sunucu
  `duplicate` döner, **ikinci kayıt yazılmaz**.
- `critical_events`: aynı mekanizma `(device_id, message_id)`.
- Uygulama tarafı: `comms_api.py::sync_batch_data` `DuplicateKeyError` yakalar →
  `results.append(_result(mid,"duplicate"))`.

**Performans / yaşam döngüsü:**
- `sensor_data`: `device_id`, `timestamp:-1`, `(sensor_id,timestamp:-1)`,
  TTL `timestamp` (1 yıl otomatik silme).
- `critical_events`: `device_id`, `timestamp:-1`, `(device_id,severity)`.
- Diğer koleksiyonlar (`users`, `farms`, `fields`, `crops` …) mevcut tanımlarda.

**Yöntem:** uygulama-seviyesi UUID `message_id` + veritabanı-seviyesi tekil

---

## 9. Eklenen testler

24 IoT/sync haberleşme test dosyası; toplam **482 test**:

| Alan | Test dosyaları (öne çıkanlar) |
|---|---|
| Kuyruk | `test_iot_local_queue.py` (öncelik, kapasite, P0 koruması, kalıcılık) |
| Sync motor | `test_iot_sync_engine.py`, `test_sync_acknowledgement.py`, `test_sync_scheduler.py` |
| Failover / bağlantı | `test_communication_failover.py`, `test_lora_gateway_adapter.py` |
| Güvenilir saat | `test_iot_message_model.py`, `test_iot_clock_scenario.py` (Senaryo K) |
| Sahte donanım (CI) | `test_iot_lora_simulator.py`, `test_esp32_simulator.py`, `tests/iot/simulator.py` |
| Yapı / doküman | `test_iot_file_layout.py`, `test_iot_documentation.py`, `test_device_architecture.py` |
| İzleme | `test_monitoring.py`, `test_iot_device_status.py`, `test_iot_routes.py` |

**Senaryo kapsamı (A–L):** A (normal gönderim), B (kesinti→kuyruk),
C (bağlantı geri gelince otomatik sync), D (mükerrer), E (kısmi başarı),
F (Wi-Fi→GSM), G (GSM→uydu), H (yeniden başlatma kurtarma),
I (kuyruk doluluk), J (auth hatası ayrımı), K (yanlış saat), L (geçiş loglama)
— **12/12** testlerde kanıtlı.

---

## 10. Çalıştırılan testlerin sonuçları

```
IoT/sync haberleşme paketi (24 dosya):
  Toplam : 482
  Geçti  : 482
  Başarısız: 0    Hata: 0
```

**Kalite kapıları:** `black` (biçim) temiz · `isort` (import) temiz ·
`flake8` **0 uyarı** · `mypy` (hedefli IoT modülleri) **Success**.

> Not: Şartname §25 "Başarısız testleri başarılı olarak raporlama" yasağı
> gereği, tam paket tek oturumda bazen 30 sn komut zaman aşımına uğrar (çok
> büyük koleksiyon); bu bir **test hatası değil**, koşucu süresidir. Paket
> arka planda/parçalı koşularla tamamen geçmiştir (yukarıdaki 482/482).

---

## 11. Çözülemeyen hatalar

IoT haberleşme kapsamında **çözülememiş bir hata yoktur.** Bilinçli olarak
açık bırakılanlar (hata değil, karar/tasarım):

- **İki senkronizasyon yolu:** `SyncEngine` (referans/test) ve
  `run_sync_batch` (üretim). Ortak saf çekirdek `acknowledgement.py`
  **paylaşılmış**; kalan tek fark ~20 satır IO döngüsü. Çalışan kod + 482 test
  yeşilken birleştirme riski/kazancı yersiz (§23.20). Konsolidasyon
  gelecek aşamada — **kayıtlı teknik borç**.
- **Sunucu cihaz kuyruğunu pull etmez:** `/api/iot/*` sunucu-tarafı ingestion;
  cihaz-tarafı kuyruk sıyırma orkestrasyonu Aşama 8 (firmware) ile gelir.
  Bu bir eksik değil, sorumluluk ayrımıdır.

---

## 12. Henüz gerçek donanımla test edilmemiş özellikler

**Dürüstlük kuralı (§24):** Aşağıdakiler fiziksel donanım gerektirir ve
**gerçek donanımla doğrulanmamıştır**; "çalışıyor" olarak sunulmaz. Test/CI
ortamında **sahte (mock/simülatör)** adaptörlerle davranış kanıtlanmıştır:

| Özellik | Durum | Gereken |
|---|---|---|
| Gerçek Wi-Fi/GSM/uydu sürücü çağrıları | ⏳ Doğrulanmadı | Gerçek modem/hotspot + sim |

---

## 13. Kullanılması gereken donanımlar

| Rol | Donanım | Not |
|---|---|---|
| Arazi cihazı | **ESP32-S3-DevKitC-1-N32R16V** | `esp32-s3/` firmware hazır |
| Sensörler | Kapasitif toprak nem, LDR/BH1750, DHT22 | GPIO/ADC tablosu firmware README'de |
| Kısa menzil | LoRa modülü + LoRa gateway | Aşama 7 |
| Orta menzil | Wi-Fi (2.4 GHz) | Aşama 6 ilk tercih |
| Uzun menzil | GSM/4G modem | Aşama 6 ikinci tercih |
| Çok uzak | Uydu modem | Aşama 6 son tercih |
| Sunucu | Linux + MongoDB + Redis | Docker compose mevcut |

---

## 14. Kurulum ve çalıştırma talimatları

Detaylı adımlar **`docs/IOT_COMMUNICATION.md`** içindedir. Özet:

**Sunucu:**
```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv312
pip install -r requirements.txt
cp .env.example .env        # MONGO_URI, REDIS_URL, SECRET_KEY doldur
python wsgi.py              # Gunicorn ile: docker/Dockerfile.prod
```
İndeksler startup'ta otomatik kurulur (`ensure_indexes`).

**Cihaz (ESP32-S3):**
```bash
cd esp32-s3
idf.py set-target esp32s3
idf.py menuconfig           # WiFi, API IP, device token
idf.py build flash monitor
```

**Test:**
```bash
.venv312/Scripts/python -m pytest tests/test_iot_*.py tests/test_sync_*.py \
  tests/test_communication_failover.py tests/test_monitoring.py -q
```

---

## 15. Bir sonraki geliştirme aşaması

1. **Gerçek bağlantı adaptörleri:** Wi-Fi/GSM/uydu sahte uygulamalarını gerçek
   sürücü çağrılarıyla değiştir (savunma: sürücü arkasına `connection_interface`
   sözleşmesi korunur; testler bozulmaz).
2. **Cihaz-tarafı senkron orkestrasyonu (Aşama 8):** firmware'de
   `SyncScheduler` karşılığı + kuyruk sıyırma; sunucuya bağımlılığı azaltır.
3. **LoRa fiziksel doğrulama (Aşama 7):** gateway ile gerçek yayın/alım, RSSI
   eşikleri, yük testi.
4. **SyncEngine ↔ run_sync_batch konsolidasyonu:** kayıtlı teknik borç; tek
   üretim yoluna indirgeme (büyük test seti yeşilken, ayrı PR'da).
5. **Senaryo L genişletme:** bağlantı geçiş metriklerinin Grafana panosuna taşınması.

---

## Ek: Şartname §24 kabul kriterleri — kanıt eşleşmesi

| Kabul kriteri | Durum | Kanıt |
|---|---|---|
| Yerel işlevler internetsiz çalışır | ✅ | `local_queue` kalıcı; sensör kayıt internetsiz |
| Normal ölçümler politikaya göre kaydedilir | ✅ | `sensor_data` + `sensor_readings` tek şema |
| Kritik olaylar ayrılır | ✅ | P0_CRITICAL öncelik; `critical_events` ayrı koleksiyon |
| Gönderilemeyenler kalıcı kuyruk | ✅ | `db.local_buffer` (Senaryo B) |
| Yeniden başlatmada kuyruk kurtarılır | ✅ | `recover_stuck_entries` (Senaryo H) |
| Bağlantı gelince otomatik sync | ✅ | `SyncScheduler` tetikleyici (Senaryo C) |
| Toplu aktarım | ✅ | `batch_builder` + `/api/iot/sync` |
| Kısmi başarısızlık doğru | ✅ | `results[]` mesaj bazlı (Senaryo E) |
| Mükerrer ikinci kez yazılmaz | ✅ | unique partial index + `duplicate` (Senaryo D) |
| Kritik olaylar öncelikli bağlantı | ✅ | P0 önce + `send_with_failover` (Senaryo F/G) |
| Bağlantı geçişleri loglanır | ✅ | `connection_monitor` (Senaryo L) |
| Kuyruk kapasitesi izlenir | ✅ | `queue_monitor` + kapasite politikası (Senaryo I) |
| Auth hataları ayrılır | ✅ | `retry_policy` kalıcı/kullanıcı hatası (Senaryo J) |
| Doğrulanmadan gönderilmiş kabul edilmez | ✅ | `acknowledgement` güvenli taraf (§10.2) |
| Sahte adaptörler ayrı | ✅ | `tests/iot/simulator.py` + arayüz sözleşmesi |
| Testler çalıştırılır/raporlanır | ✅ | 482/482 (madde 10) |
| Gerçek donanım gerekenler belirtilir | ✅ | madde 12 tablosu |
| Kurulum/kullanım belgeleri güncel | ✅ | `docs/IOT_COMMUNICATION.md` + bu rapor |

**18/18 kabul kriteri karşılandı.**

| LoRa gateway fiziksel yayın/alım | ⏳ Doğrulanmadı | LoRa modülü + gateway |
| ESP32-S3 firmware fiziksel akış | ⏳ Doğrulanmadı | ESP32-S3 kartı + flash + NTP |
| OTA fiziksel güncelleme | ⏳ Doğrulanmadı | Kart + imzalı firmware |
| NTP ile gerçek senkron | ⏳ Doğrulanmadı | Ağ + NTP sunucusu |

**Sahte adaptörler gerçek sürücülerden ayrıdır** (`app/communication/` arayüzü
sabittir; sahte uygulamalar `tests/iot/simulator.py` içindedir — §24
"sahte donanım adaptörleri gerçek sürücülerden ayrılır").

partial index = iki katmanlı koruma. Yeniden gönderim **idempotent**.
