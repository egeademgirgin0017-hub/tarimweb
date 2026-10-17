# TOPRAK — Şirket Veri Raporu

**Tarih:** 2026-10-17  
**Proje:** TOPRAK Tarım Platformu  
**Dizim:** `C:/Users/egead/PycharmProjects/tarimplatform`

---

## 1. Proje Genel Bilgileri

| Özellik | Değer |
|---------|-------|
| Proje adı | TOPRAK Tarım Platformu |
| Kök dizin | `C:/Users/egead/PycharmProjects/tarimplatform` |
| Ana framework | Flask + MongoDB + Redis |
| Dil | Python 3.x |
| Test framework | pytest |
| Lidar şartnamesi | `yapılması_gereken_lot_sistemi` |

---

## 2. Klasör Yapısı

```
tarimplatform/
├── app/              # Backend Python paketi (~200 dosya)
│   ├── admin/
│   ├── analytics/
│   ├── api/
│   ├── authentication/
│   ├── automation/
│   ├── communication/     # ← Lot sistemi: bağlantı yönetimi
│   ├── core/
│   ├── crops/
│   ├── database/
│   ├── devices/
│   ├── iot/               # ← Lot sistemi: IoT protokolleri
│   ├── monitoring/        # ← Lot sistemi: izleme
│   ├── sensors/
│   ├── services/
│   ├── storage/           # ← Lot sistemi: local_queue, queue_repository
│   ├── sync/              # ← Lot sistemi: senkronizasyon
│   ├── users/
│   └── wsgi.py
├── esp32-s3/             # ← ESP32-S3 firmware (ESP-IDF + Arduino)
├── tests/                # 65+ test dosyası
│   ├── test_queue_repository.py    ← Yeni
│   ├── test_connection_manager.py  ← Yeni
│   ├── test_local_queue.py         ← Yeni
│   ├── test_comms_api_endpoints.py ← Yeni
│   ├── test_lot_system.py          ← Yeni
│   └── ...
├── docs/                 # Dokümantasyon (11 dosya)
└── wsgi.py
```

---

## 3. MongoDB Koleksiyonları

| Koleksiyon | Açıklama |
|------------|----------|
| `local_buffer` | Yerel kalıcı kuyruk (Lot sistemi) |
| `critical_events` | Kritik olay kayıtları |
| `sync_history` | Senkronizasyon geçmişi |
| `communication_config` | İletişim önceliği yapılandırması |
| `devices` | Cihaz kayıtları |
| `sensor_data` | Sensör ölçümleri |

---

## 4. Test Özeti

| Metrik | Değer |
|--------|-------|
| Toplam test sayısı | **3.088** |
| Geçen test | **3.088** |
| Hatalı test | **0** |
| E2E skip | 10 (Playwright, canlı sunucu gerektirir) |
| Test coverage | %73.5+` |

---

## 5. Lot Sistemi Dosyaları (Yeni Eklenen)

| Dosya | Açıklama |
|-------|----------|
| `app/storage/queue_repository.py` | Repository katmanı: CRUD, durum geçişleri, kapasite politikası |
| `tests/test_queue_repository.py` | Repository testleri (29 test) |
| `tests/test_connection_manager.py` | Bağlantı yöneticisi testleri (16 test) |
| `tests/test_local_queue.py` | Yerel kuyruk testleri (11 test) |
| `tests/test_comms_api_endpoints.py` | API endpoint testleri (6 test) |
| `tests/test_lot_system.py` | Lot sistemi entegrasyon testleri (13 test) |

---

## 6. API Endpoint'leri (Yeni)

| Endpoint | Metod | Açıklama |
|----------|-------|----------|
| `/api/iot/devices/<device_id>/queue-stats` | GET | Kuyruk istatistikleri |
| `/api/iot/devices/<device_id>/communication-config` | GET | İletişim önceliği yapılandırması |
| `/api/iot/devices/<device_id>/communication-config` | PUT | İletişim önceliği güncelleme |
| `/api/iot/devices/<device_id>/buffer` | GET | Bekleyen mesajları listeleme |

---

## 7. Kurulum ve Çalıştırma

### Backend
```powershell
cd C:\Users\egead\PycharmProjects\tarimplatform
.venv\Scripts\python.exe wsgi.py
```

### Tüm Testler
```powershell
.venv\Scripts\python.exe -m pytest tests/ -q
```

### Lot Sistemi Testleri
```powershell
.venv\Scripts\python.exe -m pytest tests/test_queue_repository.py tests/test_connection_manager.py tests/test_local_queue.py tests/test_comms_api_endpoints.py tests/test_lot_system.py -q
```

### ESP32 Flash
```powershell
cd C:\Users\egead\PycharmProjects\tarimplatform\esp32-s3
idf.py set-target esp32s3
idf.py menuconfig
idf.py build flash monitor
```

---

## 8. İletişim

| Kanal | Değer |
|-------|-------|
| Dokümantasyon | `docs/` dizini |
| Şartname | `yapılması_gereken_lot_sistemi` |
