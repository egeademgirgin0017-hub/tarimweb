# IoT Haberleşme Sistemi — Mimari, Kurulum ve Sınırlamalar

> Şartname: `yapılması_gereken_lot_sistemi` — Aşama 10 (Dokümantasyon ve dağıtım).
> Bu belge sistemin **çalışan** kısmını belgeler; henüz gerçek donanımda
> doğrulanmamış veya cihaz tarafında kalması gereken işlevler açıkça işaretlenir
> (kod kalite kuralı §23.14–§23.15, §23.19).

## 1. Mimari

### 1.1 Katmanlar

```
┌─────────────────────────────────────────────────────────────────┐
│  ESP32-S3 Firmware (esp32-s3/, C) — SENKRONİZASYON ORKESTRASYONU │
│  öncelik kuyruğu · yerel kurtarma · ACK · tekrar deneme          │
└──────────────────────────┬──────────────────────────────────────┘
                           │ HTTP (token) / LoRa / WiFi / Cellular / Uydu
┌──────────────────────────▼──────────────────────────────────────┐
│  Sunucu API (app/iot/)                                           │
│  POST /api/iot/data  (batch kabul) · /api/iot/sync (senkronizasyon)│
│  device-token yetkilendirme · clock güvenilirliği (Senaryo K)    │
├─────────────────────────────────────────────────────────────────┤
│  Sunucu altyapısı                                                │
│  app/communication/  — bağlantı yöneticisi + adaptörler + failover│
│  app/sync/           — batch · retry · ACK · zamanlayıcı (§10.1) │
│  app/storage/        — kalıcı yerel kuyruk (§4–§6)              │
│  app/monitoring/     — bağlantı + kuyruk + gönderim sağlığı (§18)│
└─────────────────────────────────────────────────────────────────┘
```

### 1.2 Temel akış (başarılı yol)

1. Ölçüm oluşur → `LocalQueue`'ya (veya firmware tarafında öncelik kuyruğuna) yazılır.
2. `SyncScheduler` bir tetikleyici değerlendirir (ilk bağlantı / yeniden bağlantı /
   eşik / aralık / kritik / tekrar zamanı — §10.1).
3. `SyncEngine` kuyruktan batch hazırlar (`BatchBuilder`), `transport` ile gönderir.
4. Bağlantı düşerse `ConnectionManager.send_with_failover` sıradaki adaptöre geçer
   (ör. Wi-Fi → GSM → uydu; Senaryo F/G).
5. Sunucu `POST /api/iot/sync` batch'i kabul eder; `results[]` döner.
6. `acknowledgement` yorumu: `accepted`/`duplicate` → mesaj tamam; `retryable` →
   `RETRY_WAIT`; doğrulanamayan yanıt → **hiçbir mesaj kabul edilmez** (güvenli
   taraf, §10.2) ve batch yeniden kuyruğa alınır.

### 1.3 Modül haritası (şartname §16)

| Şartname modülü | Dosya | Durum |
|---|---|---|
| Bağlantı arayüzü | `app/communication/connection_interface.py` | ✓ |
| Bağlantı yöneticisi | `app/communication/connection_manager.py` | ✓ (failover dahil) |
| Adaptör: LoRa | `app/communication/lora_gateway_adapter.py` | ✓ (test adaptörü — donanım bekliyor) |
| Adaptör: Wi-Fi | `app/communication/wifi_adapter.py` | ✓ (test adaptörü) |
| Adaptör: Hücresel | `app/communication/cellular_adapter.py` | ✓ (test adaptörü) |
| Adaptör: Uydu | `app/communication/satellite_adapter.py` | ✓ (test adaptörü) |
| Paket protokolü | `app/communication/packet_protocol.py` | ✓ |
| Yerel depolama | `app/storage/local_queue.py` | ✓ |
| Batch | `app/sync/batch_builder.py` | ✓ |
| Senkronizasyon motoru | `app/sync/sync_engine.py` | ✓ |
| ACK yorumu | `app/sync/acknowledgement.py` | ✓ |
| Zamanlayıcı | `app/sync/sync_scheduler.py` | ✓ |
| İletişim servisi | `app/iot/comms_manager.py` (`run_sync_batch`) | ✓ |
| API route | `app/iot/routes/sensor.py`, `comms_api` endpointleri | ✓ |
| Monitör | `app/monitoring/connection_monitor.py`, `queue_monitor.py` | ✓ |

Yapı bu tabloya `tests/test_iot_file_layout.py` ile CI'da kilitlenmiştir.

## 2. Kurulum

```bash
# 1) Bağımlılıklar (Python 3.12)
pip install -r requirements.txt

# 2) Ortam değişkenleri
cp .env.example .env       # SECRET_KEY'i mutlaka değiştirin (bkz. .env.example)

# 3) Servisler
#    MongoDB + Redis çalışır durumda olmalı (bkz. .env: MONGO_URI, REDIS_URL)

# 4) Uygulama
python wsgi.py             # veya: FLASK_ENV=production gunicorn -c docker/gunicorn.conf.py wsgi:app
```

Docker (üretim, mevcut proje yapılandırmasıyla uyumlu):

```bash
# Üretim compose dosyası proje kökündedir (bağımlılıklar: mongo + redis + app):
docker compose -f docker-compose.prod.yml up -d
```

Not: `docker/Dockerfile.prod` `app/` dizinini bütünüyle kopyalar — buradaki tüm
IoT modülleri otomatik olarak imaja dahildir; ek yapılandırma gerekmez.

## 3. IoT ile ilgili ortam değişkenleri

| Değişken | Açıklama | Varsayılan |
|---|---|---|
| `MONGO_URI` | MongoDB bağlantı dizesi | `mongodb://localhost:27017/` |
| `MONGO_DB_NAME` | Veritabanı adı | `tarim_web` |
| `REDIS_URL` | Kuyruk/broadcast için Redis | `redis://localhost:6379/0` |
| `RATELIMIT_STORAGE_URI` | Cihaz endpoint'leri için rate-limit (§19) | `redis://localhost:6379/1` |
| `SCHEDULER_ENABLED` | Sunucu zamanlayıcısı | `false` |

Cihaz (ESP32-S3) tarafı WiFi/HTTP kimlik bilgileri firmware derleme zamanında
verilir ve kaynak koduna gömülmez (§23.7); bkz. `esp32-s3/README.md`.

## 4. Testleri çalıştırma

```bash
# Tüm IoT haberleşme test paketi (206 test)
pytest tests/test_iot_message_model.py tests/test_iot_clock_scenario.py \
       tests/test_iot_comms.py tests/test_iot_local_queue.py \
       tests/test_iot_manager_services.py tests/test_iot_sync_reliability.py \
       tests/test_iot_sync_engine.py tests/test_iot_file_layout.py \
       tests/test_sync_scheduler.py tests/test_sync_acknowledgement.py \
       tests/test_communication_failover.py tests/test_monitoring.py \
       tests/test_lot_system.py tests/test_bulk_modules.py -v

# Kalite kapıları (CI ile aynı)
black --check app/ tests/
isort --check-only app/ tests/
flake8 app/ tests/
mypy app/
```

Bu testler **gerçek modem/internet/LoRa kartı gerektirmez**: haberleşme adaptörleri
testlerde sahte adaptörlerle çalışır (kod kalite kuralı §23.13 uyarınca gerçek
donanım gereksinimi burada açıkça belirtilmiştir).

## 5. Gerçek donanım gereksinimleri

Aşağıdaki işlevler **donanım ile doğrulanmadı**; üretimde tamamlanmaları için
gerçek cihaz gerekir (§23.15, §23.19):

| İşlev | Gereken donanım | Not |
|---|---|---|
| LoRa gateway adaptörü (Aşama 7) | LoRa modül + gateway | `lora_gateway_adapter.py` açıkça test adaptörüdür |
| Wi-Fi/Cellular/Uydu gerçek geçişi (Senaryo F/G) | Gerçek ağ + modem | Kod yolu test edilmiştir; gerçek link doğrulaması yok |
| Firmware senkronizasyon orkestrasyonu (Aşama 8) | ESP32-S3 | `esp32-s3/` firmware kaynak kodu mevcuttur |
| OTA güncelleme | ESP32-S3 + HTTPS sunucu | Firmware'de `ota.h` mevcut |
| Cihaz zamanı NTP senkronizasyonu (Senaryo K) | ESP32-S3 + NTP sunucu | Sunucu tarafı güvenilirlik işleme test edilmiştir |

## 6. Bilinen sınırlamalar

1. **Adaptörler test amaçlıdır.** `app/communication/*_adapter.py` dosyalarının
   tümü gerçek modem/radio trafiği açmaz; gerçek bağlantı katmanı Aşama 7/8'de
   doğrulanacaktır.
2. **Cihaz-tarafı orkestrasyon sunucuda değildir.** `SyncScheduler` ve
   `run_sync_batch` sunucudan cihazın kuyruğunu *pull etmez*; tetikleyici
   değerlendirmesi firmware tarafında çağrılır (Senaryo C).
3. **İki senkronizasyon yolu mevcuttur:** cihazlar `POST /api/iot/data` (batch
   kabul) veya `POST /api/iot/sync` (senkronizasyon) kullanabilir; sunucu ikisinde
   de aynı tek şemaya (`sensor_readings`) yazar.
4. **Geçmiş temizliği (TTL)** için `SENSOR_TTL_DAYS` yalnızca *eski* kayıtlara
   uygulanır; yeni sensör verisi asla TTL ile silinmez.
5. **`clock_reliability` alanı opsiyoneldir** (geriye dönük uyumluluk): gönderilmeyen
   cihazın zamanı UNKNOWN sayılır ve kesin zaman gibi sunulmaz (Senaryo K/§7).
6. **İki motor, tek üretim yolu (değerlendirme kaydı):** `app/sync/sync_engine.py`
   (`SyncEngine`, Aşama 3–4) üretim rotalarınca çağrılmaz; üretim ingestion yolu
   `SyncManager.run_sync_batch`'tir. `SyncEngine` bilinçli olarak **silinmedi**
   (§23.20 — baştan yazmama): senaryo A/B/D/E kanıtları onun saf deterministik
   davranışıyla yazılmıştır ve cihaz firmware motorunun referans modelidir. İkisinin
   davranış sözleşmesi (idempotans + ACK + partial) aynıdır; konsolidasyon firmware
   (Aşama 8) netleştikten sonra tek motorda birleştirilebilir — bu açık bir teknik
   borç kalemidir, kasıtlı iki sistem değildir.

## 7. Kabul kriterleri ↔ kanıt eşleşmesi (§24)

| Kabul kriteri (§24) | Kanıt |
|---|---|
| Gönderilemeyen mesajlar kalıcı kuyruğa alınır | `app/storage/local_queue.py`, `tests/test_iot_local_queue.py` (Senaryo B) |
| Cihaz yeniden başlarsa kuyruk kaybolmaz (Senaryo H) | `LocalQueue` kalıcı koleksiyonda; `tests/test_iot_local_queue.py` (yeniden açma / kalıcılık) |
| Kuyruk dolarsa tanımlı politika çalışır, veri kaybı sessiz değildir (Senaryo I) | `LocalQueue._warn_and_enforce_capacity`: eşikte uyarı, dolunca terminal → en eski P0 olmayan silinir; P0/IN_FLIGHT korunur; `tests/test_iot_local_queue.py` (5 test) |
| Bağlantı yeniden geldiğinde senkronizasyon otomatik başlar | `app/sync/sync_scheduler.py`, `tests/test_sync_scheduler.py` (Senaryo C) |
| Toplu aktarım desteklenir | `run_sync_batch` + BatchBuilder, `tests/test_iot_comms.py` |
| Aynı mesaj ikinci kez kaydedilmez | `app/sync/acknowledgement.py`, `tests/test_sync_acknowledgement.py` (Senaryo E) |
| Bağlantı geçişleri kontrol edilebilir | `ConnectionManager.send_with_failover`, `tests/test_communication_failover.py` (Senaryo F/G) |
| Kuyruk doluluk durumu izlenebilir | `app/monitoring/queue_monitor.py`, `tests/test_monitoring.py` |
| Gönderim sağlığı izlenebilir (§18) | `ConnectionMonitor._get_transmission_metrics` |
| Cihaz saati güvenilmezse kesin sunulmaz (§7) | `resolve_measurement_time`, `tests/test_iot_clock_scenario.py` (Senaryo K) |

## 8. Senaryo A–L kapsama denetimi (§9 hata senaryoları)

Şartnamedeki 12 senaryonun her biri test dosyalarında etiketli ve kanıtlı.
"Çift kanıt" = senkron motoru + ilgili alt sistem ayrı ayrı da test ediyor.

| Senaryo | Adı | Kanıt testi |
|---|---|---|
| A | Normal bağlantı | `test_iot_sync_engine.py` |
| B | İnternet tamamen kesilir | `test_iot_sync_engine.py` |
| C | Bağlantı geri gelir | `test_sync_scheduler.py` (otomatik tetikleyici) |
| D | Sunucu kaydeder, yanıt kaybolur | `test_iot_sync_engine.py` + `test_iot_sync_reliability.py` (çift) |
| E | Kısmi başarısızlık | `test_iot_sync_engine.py` + `test_iot_sync_reliability.py` (çift) |
| F | Wi-Fi kesilir, GSM kullanılabilir | `test_communication_failover.py` |
| G | GSM başarısız, uydu kullanılabilir | `test_communication_failover.py` |
| H | Cihaz yeniden başlar | `test_sync_scheduler.py` (yeniden başlatma + kurtarma) |
| I | Kuyruk dolar | `test_iot_local_queue.py` (kapasite politikası) |
| J | Kimlik doğrulama başarısız | `test_iot_local_queue.py` |
| K | Saat yanlış | `test_iot_clock_scenario.py` + `test_iot_message_model.py` (çift) |
| L | Çok sayıda cihaz aynı anda | `test_iot_local_queue.py` |

**Kapsam notu (şeffaflık, §21):** Bu testler bağlantı/donanım olmadan, sahte
transport/adaptör ile koşar. Gerçek ağ/SIM/kart senaryoları Aşama 7–8'de gerçek
donanımla doğrulanır — bu testler sunucu-tarafı iş mantığını (kuyruk, yeniden
deneme, idempotans, failover kararı) kanıtlar, gerçek RF/modem davranışı değil.

