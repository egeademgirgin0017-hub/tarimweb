# Changelog

Önemli tüm değişiklikler bu dosyada belgelenir.
Biçim: [Keep a Changelog](https://keepachangelog.com/tr/1.1.0/) · Sürümleme: [Semantic Versioning](https://semver.org/lang/tr/).
Sürümün kaynağı: `pyproject.toml [project].version`.

## [Unreleased]

### Added
- `tests/test_devices_service_branches.py` — `DeviceService` için 114 test (15 sınıf):
  `app/devices/service.py` **%61 → %100 satır + %100 branch**; kayıt/listeleme, CRUD,
  istatistik, tarla taşıma, durum geçmişi, sağlık, farm-kapsamlı uçlar, koordinat
  doğrulama ve haversine-yakınlık dahil. `app/devices/routes.py` de %100.
- `tests/test_pragma_coverage.py` — 44 test: `websocket/web/iot/weather/__init__/push`
  modüllerindeki pragma’lı yollar artık gerçek HTTP/SocketIO çağrılarıyla ölçülüyor
  (`app`+`ai` toplam `pragma: no cover` = 0 durumu bu dosyayla kilitli).

### Fixed
- `GET /api/devices/<id>/health` → **500 `TypeError`**: `battery_level` sayısal değilse
  (`None` ya da string) `battery_level < 20` karşılaştırması çöküyordu. Farm-kapsamlı
  `farm_device_health`’te zaten bulunan `isinstance(battery_level, (int, float))`
  koruması düz yola da eklendi; testle kilitlendi.

### Known Issues (açık — düzeltilmedi)
- 🔴 **"Boş ama 200" — 9 uç** (5 Excel + 4 rapor): `GET /api/excel/*` uçları **200
  dönüyor ama tüm sayfalar yalnızca başlık satırı** (`/all` = 5 boş sheet);
  `/api/reports/weekly` ve `/monthly` **boş PDF**; `/api/reports/farm-summary`
  parametresiz **400**, `farm_id` ile **404**; `/api/reports/crop-yield` **200 +
  `{"crop_summary": []}`**. Kök neden: bu modüller `owner_id` + `db.sensor_data`
  okuyor; gerçek şema `user_id` + `sensor_readings` (`app/export/__init__.py`
  doğru okuyor). `crop-yield` ayrıca var olmayan `$type` / `$area_hectare`
  alanlarını grupluyor → `owner_id` düzeltilse bile sonuç 0 çıkar.
  Ayrıca `app/export/__init__.py` CSV başlığı `planting_date` yazıyor, gerçek
  alan `plant_date` → sütun boş. Kanıt ve düzeltme planı: `GUNLUK_KONTROL.md` 9.20.
  (`docs/PROJECT_REPORT.md`'de ilgili iki kalem `[x]` → `[ ]` yapıldı.)
- 🔴 **`/api/admin/audit` gerçek logla 500 atıyor** — üç ayrı kırılma, tek dosyada
  (`app/admin/audit.py`): (1) `AuditLogger.log` `user_id`'yi **ObjectId** yazıyor,
  route yalnız `_id`/`timestamp` çevirdiği için
  `TypeError: Object of type ObjectId is not JSON serializable` — **her login'de
  tekrarlanır** (7 çağrı noktası); (2) `?user_id=<geçerli ObjectId>` filtresi
  **string** yazıyor → **200 + `total=0`** (sessiz boş); (3) `?limit=abc` /
  `?skip=xyz` → **500** `ValueError` (`try/except` yok). İdari ikizi
  (`/admin/audit`) **düzgün** çalışıyor — hata tek kopyada tuzalmış. Mevcut
  testler fabrikayla `user_id="u1"` (**string**) yazdığı için hata tetiklenmiyor.
  Kanıt ve düzeltme planı: `GUNLUK_KONTROL.md` 9.21 (P0-9).
- 🔴 **Ayarlar sayfasındaki 5 indirme düğmesi boş dosya indiriyor** —
  `frontend/templates/ayarlar.html:164-168` → 5 `.dl-btn` düğmesi, yukarıdaki
  "boş ama 200" uçlarını **birebir** çağırıyor. Ölçülen: **5/5 düğme başarıyla
  boş dosya indiriyor** (PDF 1.793/1.798 B, XLSX `DATA_ROWS=0`). JS koruması
  (`:272`) yalnız `if (!res.ok)` kontrol ediyor; 200 + boş içerik **geçiyor**.
  Yukarıdaki P0-8 bir "API kusuru" değil, **kullanıcının gördüğü ve başarı
  sandığı sahte başarı**. Kanıt ve düzeltme planı: `GUNLUK_KONTROL.md` 9.23
  (P0-11).
- 🔴 **Otomasyon motoru hiçbir üretim yolundan tetiklenmiyor** —
  `app/services/automation.py` handler kümesi
  `['irrigation_completed','sensor_data_received','weather_updated']`; üretimde
  emit edilen küme `['irrigation_triggered','alert_sent','irrigation_postponed']`
  → **kesişim boş**. `sensor_data_received`'ı hiçbir yer emit etmiyor; IoT'nin
  gerçek yolu `evaluate_reading`'i çağırıyor, o da yalnız bildirim üretip
  `EventBus.emit` çağırmıyor. Ölçülen: manuel event → kural tetiklendi; **gerçek
  cihaz yayını → hiçbir kural tetiklenmedi**. Motorun yazdığı `irrigation_logs`
  kayıtlarını **hiçbir yüzey okumuyor** (dışa aktarım `irrigation_records`'a,
  uygulama `irrigation`'a yazıyor/okuyor). Mevcut testler manuel event üzerinden
  geçiyor — üretimin kullanmadığı yolu test ediyorlar. Kanıt: `GUNLUK_KONTROL.md`
  9.22 (P0-10, en ağır bulgu).
- 🔴 **`device_token_hash` üç uçtan da sızıyor** —
  `app/core/security.py` cihaz kimliğini `{"device_token_hash": sha256(token)}`
  ile doğruluyor; ama `app/devices/service.py` `list_devices` (`:89`),
  `get_device` (`:111`), `update_device` (`:413`) yollarında **yalnız
  `device_token`** pop'lanıyor, hash gövdede kalıyor; `list_farm_devices`
  hiçbir temizleme yapmıyor. Projenin **kendi GDPR kuralı ihlal ediliyor**:
  `app/api/gdpr.py:39` bu alanı `strip_fields` ile açıkça maskeliyor.
  *Ölçümle düzeltilmiş not:* sızıntı **kimlik devri değil** — doğrulama yolu
  başlıktaki token'ı yeniden hash'lediği için sızan hash'i başlığa koymak
  onun preimage'ını gerektirir (ölçüldü: sızan hash ile istek → **401**).
  Gerçek risk cihaz envanterinin ifşası + tuzsuz SHA256 ile saklanan
  zayıf token'lara karşı offline kaba-dene. Kanıt ve düzeltme planı:
  `GUNLUK_KONTROL.md` 9.25 (P0-13).
- 🔴 **`sensor_readings` koleksiyonunda iki yabancı şema** — cihaz okuması
  `{metadata:{device_id}, value, sensor_type, timestamp}` yazıyor
  (`app/devices/service.py:632-639`), istatistik ise `soil_moisture` /
  `temperature` **düz alan** okuyor (`:171-195`); kanonik IoT yolu
  (`app/iot/routes.py:206`) üçüncü bir biçim kullanıyor. Ölçülen: kayıt
  **var**, `total_readings: 1` ve `last_reading_at` dolu, ama üç sensörün
  `avg/latest/max/min` değerlerinin **tamamı `null`**, liste ucundaki
  `last_soil_moisture` de `null`. Çökme yok, hata yok — sadece **veri yok**.
  P0-8'in (`owner_id`) ikinci örneği. Kanıt: `GUNLUK_KONTROL.md` 9.25 (P0-14).
- 🔴 **Testler içeriği doğrulamıyor — 1.680 yeşil testin büyük kısmı sahte
  güvence** — AST denetimi (iç içe fonksiyon göz ardı edilerek, `pytest.raises`
  ve mock `assert_called_*` doğrulama sayılarak) sonucu: istemci (API) testlerinin
  **%24,3'ü yalnız HTTP durum kodu** kontrol ediyor, gövdeye hiç bakmıyor.
  `tests/test_modules_coverage.py:133` `test_excel_export_endpoints` bugün
  boş olduğu kanıtlanan Excel uçlarının testi — `_assert_xlsx` yalnız **PK
  magic byte** (`PK\x03\x04`) kontrol ediyor, sayfa içeriğine hiç dokunmuyor.
  `tests/test_admin_audit_endpoint` ise içerik doğrulaması yapıyor ama
  `"user_id": "u1"` **string** yazıyor; üretim ObjectId yazdığı için gerçek
  login sonrası endpoint **500** veriyor (9.21) — yani tam doğrulayan tek test
  sahte şema sayesinde geçiyor. Bu, 9.16'nın "yeşil yalan"ının istatistiksel
  hâli ve P0-8 ile aynı hastalık sınıfı: **sessiz tutarsızlık**. Kanıt ve
  düzeltme planı: `GUNLUK_KONTROL.md` 9.26 (P0-15).
- 🟠 **NoSQL injection gövdesi 500 atıyor (5 varyant)** — `{"email":{"$ne":null}}`,
  `$gt`, `$regex`, `email` dict/list → hepsi
  `AttributeError: 'dict' object has no attribute 'strip'`. Kök neden tek satır:
  `app/authentication/service.py:64` şemayı **önce** çalıştırmadan
  `.strip()` çağırıyor. Davranışsal sızıntı yok (çökme sorguyu hiç
  çalıştırmıyor) ama 500 + log gürültüsü. Kanıt: `GUNLUK_KONTROL.md` 9.24.
- 🟠 **Cascade yok → tarla silinince ölü kayıt kalıyor** —
  `DELETE /api/farms/{id}` 200 "Tarla silindi" dönerken `crops` ve
  `irrigation` kayıtları `farm_id`'siyle birlikte kalıyor. Kullanıcı
  "çiftliğim temiz" sanıyor. Güvenlik açığı değil, **veri bütünlüğü** açığı
  (P0-8/P0-10 ile aynı hastalık sınıfı: sessiz tutarsızlık). Kanıt: 9.24.
- 🟡 **`/api/crops` filtre parametresi sessizce yok sayıyor** — `?farm_id=X`
  → 200 `count:1` (filtrelenmemiş, tüm ekinler döndü); `list_crops`
  `request.args`'ı hiç okumuyor. Kanıt: `GUNLUK_KONTROL.md` 9.24.
- ✅ **Çok kiracılı yetkilendirme 13/13 temiz** — B kullanıcısının token'ıyla
  A'nın tarlasını/ekinini/vanasını okuma-silme denemelerinin **tamamı**
  reddedildi (404 / `count:0`); mass-assignment denemesinde gövdeye yazılan
  `user_id` yok sayıldı ve B'nin kimliği yazıldı. Bu denetim daha önce
  "fazla cezalandırıcı" bulunmuştu; 9.5 tablosu buna göre düzeltildi.
- ⚠️ `app/services/analytics.py` **ölü service**: `AnalyticsService` hiçbir üretim
  modülünden import edilmiyor (tek referans bir testin "import edilebilir"
  kontrolü) ve içindeki sorgular da yanlış şemayı (`owner_id`) kullanıyor →
  `users/services.py` ile aynı sınıf tuzak (bkz. 9.18/9.20).
- ⚠️ `app/admin/esp.py` ve `app/iot/comms_api.py` `db.sensor_data`'ya yazıyor;
  `app/iot/routes.py` yorumu "TEK ŞEMA: sensor_readings" diyor → admin üretimi
  sahte veri IoT akışına girmiyor (aynı 9.20 kapsamı).

## [0.1.0] - 2026-09-23

İlk sürüm etiketi: bağımsız denetim (6,5/10) sonrası 30/60/90 gün iyileştirme planının
ilk gününe kadar kapatılan kalemler. Güncel ölçüm günlük kanıt skoru ve P0-7 kapanışından sonra alındı:
1.151 test / 1.141 geçer / 10 skip / 0 başarısız; satır %73,7, branch %55,6.

### Added
- `GUNLUK_KONTROL.md` — kalıcı günlük denetim takibi (asla silinmez), P0/P1 kapanış tablosu + yanma takibi + günlük kanıt skor geçmişi
- CI kapıları: black/isort format kontrolü, branch coverage raporu (non-blocking), diff-cover %80, pip-audit, Trivy, lock-sync
- Günlük kalite kanıt skoru: `daily-score.yml` her gün 06:17 UTC’de test/coverage ölçer; `scripts/quality_score.py` 8 kategoriye deterministik 0–10 puan verir ve günlüğe en fazla 90 günlük geçmiş yazar
- GitHub Actions immutable commit SHA pinleri ve BuildKit SBOM/provenance attestationları
- Staging deploy'a **smoke test + otomatik rollback** (konteyner içi `/health` 200; başarısızlıkta önceki imaj geri getirilir, job kırmızı)
- `wsgi.py` çift mod: `python wsgi.py` (yerel, Windows dahil) / `gunicorn wsgi:app` (üretim CMD'siyle aynı)
- `pyproject.toml [project]` sürüm metadatası + bu dosya

### Changed
- JWT encode/decode/revocation **tek modülde** toplandı (`app.core.security`); `admin_required` revocation boşluğu kapatıldı; `create_token` artık `jti` üretir
- Dev compose artık prod imajını kullanır (imaj = tek doğruluk, fark = env)
- `Dockerfile.prod` artık `scripts/` de kopyalar; deployment contract testi `scripts` + `wsgi.py` zorunluluğunu kodlar
- Cihaz endpoint'leri `app/devices/service.py::DeviceService` katmanına ayrıldı; 23 URL/HTTP sözleşmesi ve route ≤300 satır kuralı mimari testle kilitlendi
- Sulama endpoint'leri `app/irrigation/service.py::IrrigationService` katmanına ayrıldı; 22 URL/HTTP sözleşmesi ve auth-öncesi payload guard korunarak mimari testle kilitlendi
- Authentication endpoint'leri `app/authentication/service.py::AuthenticationService` katmanına ayrıldı; login lockout/2FA, refresh rotation, reset, e-posta doğrulama ve 2FA kuralları route'tan çıkarıldı; 12 URL/HTTP sözleşmesi ve geriye uyumlu e-posta façade'ı korunarak mimari testle kilitlendi
- P0-7 yedi dilim: startup/IoT/push/sensor/analytics/audit/EventBus/WebSocket akışlarındaki kalan 16 semantik broad catch kaldırıldı; push/EventBus programlama hataları görünür kalırken dış sistem fallback'leri korundu; repo-geneli AST kapısıyla `app/` + `ai/` toplamı **0**, taban **125 → 0**
- CI GitHub Actions referansları commit SHA'ya pinlendi; BuildKit `sbom` ve `provenance` attestation üretimi etkinleştirildi
- README + 4 dokümandaki 9 ölü/yanlış referans düzeltildi (test sayısı, coverage, gunicorn CMD, Python sürümü…)

### Removed
- `run_server.py` ve `app/main.py` — tek entry-point: `wsgi.py` (3 → 1)
- Kök `Dockerfile` (prod kopyası) ve legacy `docker/Dockerfile` (hash'siz pip, `COPY . .`) — 4 → 2 Dockerfile
- `.env.prod` git takibinden çıkarıldı (yer tutucu değerlerdi; şablon: `.env.prod.example`)
- `.isort.cfg` — isort yapılandırmasının tek kaynağı `pyproject.toml`

### Security
- `.secrets.baseline` üretildi → pre-commit secret scan gerçekten çalışıyor
- Deploy akışında `STAGING_HOST` secret değerlendirmesi job seviyesine taşındı (step-if sıralama riski)
- Bandit `nosec` yorumları gerekçeli; çıplak `except:` / `eval`/`exec` kullanımı yok (denetim kanıtı)
- Opsiyonel `pywebpush` importu mypy’ye uygun tek modül referansına indirildi; CI mypy kapısındaki `WebPushException` yeniden tanımlama hatası giderildi, paket-yok fallback’i regresyon testle korundu
