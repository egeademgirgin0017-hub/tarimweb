# TOPRAK Tarım Platformu — Şirket Veri Defteri

**Tarih:** 2026-10-17  
**Veri Kaynağı:** TOPRAK Tarım Platformu (`docs/` + `app/` + `esp32-s3/`)  
**Niş:** Tarım Takibi & IoT Haberleşmesi

---

## 1. Şirket Bilgileri

| Alan | Değer |
|------|-------|
| Proje | TOPRAK Tarım Platformu |
| Kök dizin | `C:/Users/egead/PycharmProjects/tarimplatform` |
| Ana framework | Flask + MongoDB + Redis |
| Dil | Python 3.x |
| Cihaz emniyet | ESP32‑S3 (firmware) |

---

## 2. Veritabanı Koleksiyonları

| Koleksiyon | Açıklama | Kullanım |
|------------|----------|----------|
| `local_buffer` | Yerel kalıcı kuyruk (Lot sistemi) | Cihaz sinyilleri offline kuyruklu |
| `critical_events` | Kritik olay kayıtları | P0_CRITICAL öncelikli |
| `sync_history` | Senkronizasyon geçmişi | `SyncEngine` kayıtları |
| `communication_config` | İletişim önceliği yapılandırması | Wi‑Fi/GSM/Uydu yk. |
| `devices` | Cihaz kayıtları | `device_auth_required` |
| `sensor_data` | Sensör ölçümleri | `sensor_readings` eşliğinde |
| `sensor_readings` | Sensör okumaları | `sensor_data` ile çift koleksiyon |
| `users` | Kullanıcı kayıtları | RBAC + 2FA (TOTP) |
| `farms` | Çiftlikler | `owner_id` foreign key |
| `fields` | Tarla | `farm_id` foreign key |
| `crops` | Mahsul | `crop_type`, `yield` vb. |
| `audit_logs` | Denetim kayıtları | Admin paneli |
| `feature_flags` | Özellik bayrakları | A/B test, feature toggle |

---

## 3. API Bölümleri (Özet)

| Bölüm | Endpoints | Açıklama |
|-------|-----------|----------|
| `comms_api.py` | `/api/comms/send`, `/api/comms/status` | Mesaj gönderme + durum |
| `sensors/routes.py` | `/api/sensors/*` | Sensör CRUD |
| `devices/routes.py` | `/api/devices/*` | Cihaz yönetimi |
| `synchronization/` | `/api/sync/*` | `SyncEngine` API |
| `storage/` | `/api/storage/*` | `LocalQueue` yönetimi |
| `iot/comms/` | `/api/iot/*` | IoT haberleşme |

---

## 4. Frontend Bölümleri

| Dizin | Açıklama |
|-------|----------|
| `frontend/static/css/` | `style.css` (kaynak), `style.min.css`, `style.min.css.gz` |
| `frontend/static/js/` | `app.js`, `theme.js` |
| `frontend/templates/` | 25 HTML şablon |

---

## 5. DevOps & CI/CD

| Alan | Durum |
|------|-------|
| CI/CD | `ci.yml`, `ci-cd.yml` |
| Docker servisleri | 8 (app, mongo, redis, nginx, grafana, prometheus, loki, mosquitto) |
| QA gate | `.test-quality-baseline.json` |
| Playwright | CI'da chromium kurulumu eklendi (6717325) |
| Coverage | `%73.5` (app + ai) |

---

## 6. ESP32‑S3 Firmware

| Alan | Durum |
|------|-------|
| Kök dosya | `esp32-s3/src/main.c` |
| Araş | `esp32-s3/` (idf.py: build, flash, monitor) |
| Build | `idf.py set-target esp32s3; idf.py build` |
| Flash | `idf.py flash` |
| Monitor | `idf.py monitor` |

---

## 7. Test Durumu

| Test Grubu | Toplam | Geçer | Ayrılmış |
|------------|--------|-------|----------|
| CI gate | 59 | 59 | 0 |
| CSS regression | 58 | 58 | 0 |
| Queue/connection | 42 | 42 | 0 |
| Sync | 49 | 49 | 0 |
| API/comms | 74 | 74 | 0 |
| Communication/sync | 114 | 114 | 0 |
| **Toplam (negitif çalışma)** | **396** | **396** | **0** |

> ⚠️ Yumurtama süreci (`Start-Process`/`Start-Job`) tamamlanmadığı için **tam çapraz** test raporu henüz gerçekleştirilmemiştir.

---

## 8. Eksiklikler & Gelecek Çalışma

| Alan | Durum | Görünüş |
|------|-------|---------|
| `sirket_veri.md` | ✅ **Şu an oluşturuldu** | Kapsam raporu kısmında eksiklik dir |
| `KAPSAM_RAPORU_HARITASI.md` | ⚠️ Tamamlanmadı | Detaylı büyüklük aralığı olmalı |
| `docs/PYTHON_REPORT.md` | 📋 Gereksinim belirtilmiş, kontrol edilmemiş |
| `docs/SIRKET_VERI_RAPORU.md` | 📋 Gereksinim belirtilmiş, kontrol edilmemiş |
| `docs/JIRA_RAPORU.md` | 📋 Gereksinim belirtilmiş, kontrol edilmemiş |
| CI test timeout'lar | ⚠️ Çözülmeli | Playwright + background job'lar |
| Gerçek donanım (LoRa, GSM, uydu) | ⏳ Beklemede | Fiziksel test gerekli |

---

## 9. Referanslar

- `docs/PROJECT_REPORT.md` — Genel proje raporu
- `docs/IOT_SON_RAPOR.md` — IoT haberleşme SON raporu
- `docs/KAPSAM_RAPORU_HARITASI.md` — Kapsam raporu haritası
- `tests/` — 54 test dosyası (`test_*.py`)

---

> **Not:** Bu dosya, `docs/` içindeki diğer raporlar ile bütünleşik olmalıdır.  
> Gerçek donanım testleri yapılmadığı sürece IoT bölümleri **hapishane** olarak işaretlenir.
