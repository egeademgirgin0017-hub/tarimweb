# Changelog

Önemli tüm değişiklikler bu dosyada belgelenir.
Biçim: [Keep a Changelog](https://keepachangelog.com/tr/1.1.0/) · Sürümleme: [Semantic Versioning](https://semver.org/lang/tr/).
Sürümün kaynağı: `pyproject.toml [project].version`.

## [Unreleased]

### Added
- `tests/test_e2e.py` artık **varsayılan koşuda toplanıyor** (9.96): `pytest.ini`
  ekleme listesinden çıkarıldı; `E2E_BASE_URL`'de canlı sunucu varsa 7 E2E testi
  gerçekten koşuyor (8090'da **7/7**), yoksa gerekceli skip oluyor. Bu turda
  testin kayıç ucu da düzeltildi: `POST /api/authentication/register`
  **404** veriyordu (öyle bir uç yok) — gerçek uç `POST /api/users/register`.
  Daha önce hiç canlı koşamayan bir suit, kapıya alınmadan önce yakalanmış oldu.
- **Gerçek yedek geri alma provası (drill)** `tests/test_api_backup.py` (9.99):
  sentinel koleksiyonlar gerçek `mongodump` ile arşivlenir, belgeler silinir
  (veri kaybı simülasyonu), `/api/backup/restore` çağrılır — endpoint gerçek
  `mongorestore --drop`'u çalıştırır ve veri birebir geri gelir. Araç kurulu
  değilse gerekçeli `skipIf`. **Mock subprocess yok; ilk koşu 4,52 sn'de geçti.**

### Added
- `tests/test_devices_service_branches.py` — `DeviceService` için 114 test (15 sınıf):
  `app/devices/service.py` **%61 → %100 satır + %100 branch**; kayıt/listeleme, CRUD,
  istatistik, tarla taşıma, durum geçmişi, sağlık, farm-kapsamlı uçlar, koordinat
  doğrulama ve haversine-yakınlık dahil. `app/devices/routes.py` de %100.
- `tests/test_pragma_coverage.py` — 44 test: `websocket/web/iot/weather/__init__/push`
  modüllerindeki pragma’lı yollar artık gerçek HTTP/SocketIO çağrılarıyla ölçülüyor
  (`app`+`ai` toplam `pragma: no cover` = 0 durumu bu dosyayla kilitli).

### Fixed
- **README test/kapsam rakamları yalan metrikti, düzeltildi** (`README.md`): "suite
  **1.151 test**" ve "son ölçüm **24.09.2026**: satır %73,7 / branch %55,6" diyordu —
  gerçekte **2.094 test** (943 eksik, %45 düşük) ve **%87,7 / %76,3** (11 gün gecikmiş,
  12-21 puan sapma). Bölüm 1'deki "yanlış doç rakamı = P1-2 yalan metrik ihlali" kuralı
  bu maddede çalıştı; günlük acımasız denetim (9.95) buldu, aynı gün düzeltti.
- **Düzeltme artık ilk yüklemede görünüyor** (`frontend/static/sw.js`): statik
  `/static/` altındaki CSS/JS önbellekte **cache-first** servis ediliyordu;
  `cache-control: no-cache` başlığı SW tarafından hiç okunmadığı için yeşil
  giriş ekranı düzeltmesi kullanıcıya **ikinci** yüklemede ulaşıyordu ("hâlâ
  yeşil" bildiriminin kök nedeni). CSS/JS için **network-first** (çevrimdışı
  fallback korunarak) uygulandı; ikon/font/gorsel cache-first, API network-only
  kaldı. Kapı: `test_sw_css_js_network_first`.
- **Giriş ekranı rozeti taşması** (`frontend/static/css/style.css`):
  `.brand-mark` 56×56 ikon kutusu olarak tanımlıysa da üç auth şablonunda
  `nokta + metin` rozeti olarak kullanılıyordu — 80px yazı 56px kutuya
  sığmıyor, nokta flex ezilmesiyle 0×8 kalıyordu. Rozet davranışı
  (`width:auto`, `height:32px`, `border-radius:999px`, `.dot { flex:none }`)
  ile [56,56]/[80,55]/taşma/**[0,8]** → [205,32]/[163,18]/taşma yok/**[8,8]**.
  Kapılar: `test_brand_mark_rozet_kurali`, `test_brand_mark_rozet_olcusu`.
- **Yedekleme tüm sunucuyu değil, tek DB'yi hedefliyor** (`app/api/backup.py`,
  9.98): `mongodump --uri` (DB'siz) **prod + test + tüm db'leri** tek arsivde
  topluyor, `mongorestore --drop` ise **tüm sunucuyu düşürüp** geri yüklüyordu —
  yedek kapsamı tanımsızdı. Her iki uçta da `--db={MONGO_DB_NAME}` ile kapsam
  uygulamanın kendi DB'sine kilitlendi. Kapı:
  `test_create_targets_configured_db`.
- **Restore uçü 500 → 503** (`app/api/backup.py`, 9.97): `mongorestore`
  kurulu değilse `FileNotFoundError` → 500 "sunucu çöktü" dönüyordu; bu
  kullanıcının değil sunucunun yapılandırma eksigidir — `create_backup` ile
  tutarlı **503 + kurulum yönlendirmesi**.
- **Bağımlılık güvenlik yükseltmeleri (06.10 OSV denetimi):** `pymongo`
  4.18.0 → **4.18.2** (GHSA HIGH×2: heap OOB write, host injection + 2
  MODERATE), `werkzeug` 3.1.8 → **3.1.9** (safe_join Windows cihaz adları),
  `markdown` 3.10.3 → **3.11**. Hash'li lock `uv pip compile` ile yeniden
  derlendi; suite **2103/0** ile doğrulandı. İlk sorgu **12 advisory**
  bulmuştu; 07.10'da kalıcılaştırılan `scripts/osv_audit.py` ile lock
  **sürümleri** sorgulandığında (querybatch `version` alanı) **0 etkilenen**
  çıktı — dünkü "7 advisory" kaydı sürümsüz/paket-seviyesi sorguydu, gerçek
  lock sürümleri (pyjwt 2.15.1, mistune 3.3.4, scikit-learn, flask-cors,
  markdown) hepsi fix aralığının dışında. Günlük OSV kapısı artık bu
  metodolojiyle: `python scripts/osv_audit.py`.
- **Karanlık tema denetimi sıfırlandı** (`scripts/dark_mode_audit.py`): 24 sayfada
  **açık yüzey 0 | düşük kontrast 0** (önce: 22 düşük kontrast + açık yüzeyler).
  Kök nedenler ve düzeltmeler: (1) `:root`'taki 171 değişkenin yalnız 26'sının
  `[data-theme=dark]` karşılığı vardı — dosya sonuna eksik 145 karşılık eklendi
  (HSL L-dönüşümüyle üretilen renkler), (2) `admin_base.html`/`admin.html`/
  `admin_login.html` inline `<style>` blokları style.css'teki dark kurallarını
  **kaynak sırasıyla eziyordu** — her bloğa `[data-theme=dark]` kapsamı eklendi,
  (3) eleman `style=""` öznitelikleri her normal kuralı ezer — `#h-mongo`,
  `.action-btn` (ayarlardaki inline butonlar) dark kurallarına `!important`;
  `admin_health` `opacity:.7` başlıkları `.health-label` sınıfına taşındı,
  `admin_backup` inline `color:#555` kaldırıldı. Ayrıca `--ink-600`/`--field-500`
  dark kopyalarında light değerler düzeltildi, Leaflet attribution barı ve
  `body` govde kuralı dark'a alındı. Audit'te body zemin ölçümü alpha-duyarlı
  yapıldı (transition bitişinde `rgba(244,246,249,0)` yanlış "açık" etiketi
  veriyordu).
- **Arama uçlarında ReDoS ve 500 riski kapandı** (`app/search/__init__.py`).
  Kullanıcı metni doğrudan `$regex`'e konuyordu: `?q=[` **500** veriyordu,
  `(a+)+$` gibi bir desen sorguyu kilitleyebilirdi. Artık `re.escape` ile
  kaçışlanıyor. Ayrıca `?limit=abc` `int()` hatasıyla 500 yerine güvenli
  varsayılana (10, 1–20 arasına kırpılmış) döner.
- **"Boş ama 200" — 9 uç artık gerçek veri döndürüyor.** `GET /api/excel/*` (5 uç)
  ve `GET /api/reports/*` (4 uç) gerçek şemayı okuyor: `owner_id` → **`user_id`**,
  `db.sensor_data` → **`sensor_readings`**, `planting_date` → `plant_date`,
  `crop-yield`'de `$type`/`$area_hectare` → `crop_name`, `farm-summary` artık
  `farm_id`'yi **string** karşılaştırıyor (eskiden `ObjectId` → kalıcı 404).
  Alan adları da yazıcılara hizalandı (`device_name`, `city`/`district`/
  `latitude`/`longitude`). Boş gövde artık **testte FAIL** ediyor
  (`tests/test_excel_export_data_integrity.py`, `tests/test_reports_data_integrity.py`).
- **`/api/admin/audit` gerçek logla 500 atmıyor.** `app/admin/audit.py` üç
  kırılma düzeltildi: `to_json_safe` ile ObjectId serileştirme, `?user_id=<oid>`
  filtresinin `parse_object_id` ile **ObjectId'e** çevrilmesi (önce `total=0`
  dönüyordu) ve `limit`/`skip` için güvenli `_int_arg` (bozuk girdi artık
  **400**, `ValueError` 500 değil).
- **Otomasyon motoru artık gerçek cihaz yolundan tetikleniyor.**
  `app/iot/routes.py` `evaluate_reading` sonrası
  `EventBus.emit("sensor_data_received", …)` çağırıyor; handler kümesi ile
  emit kümesi artık **kesişiyor** (önce boştu). `handle_irrigation_completed`
  tarla→cihaz köprüsünü `farm_id` üzerinden kuruyor (cihazlar `field_id`
  taşımıyordu). Motorun `irrigation_logs` kaydı artık `user_id`, `timestamp`,
  `water_amount`, `water_used_liters` taşıyor → GDPR dökümü ve analitik onu
  gerçekten okuyabiliyor.
- **`device_token_hash` artık dört yolda da temizleniyor** —
  `list_devices`, `get_device`, `update_device`, `list_farm_devices`
  (`app/devices/service.py`). Bu değer `core/security.py`'da
  `find_one({"device_token_hash": …})` **sorgu anahtarı** olarak kullanılıyor;
  `app/api/gdpr.py` ise aynı alanı `strip_fields` ile maskeliyordu. AST kilidi
  eklendi: dört yolun hepsi temizlemezse test kırılır.
- **`sensor_readings` tek şemada.** `add_farm_device_reading` artık
  `{metadata:{device_id,user_id}, temperature, humidity, soil_moisture, light,
  timestamp}` yazıyor; `{value, sensor_type}` biçimi kaldırıldı. **Kanonik cihaz
  kimliği `str(_id)`** — yazar `"ESP-xxx"` (`device_id` alanı), okuyanlar
  `str(_id)` arıyordu ve hiçbir kaydı bulamıyordu. Geçersiz `sensor_type` veya
  sayısal olmayan `value` artık **400**. Sonuç: kayıt yazılıyor **ve**
  `device_stats`/`health` uçlarında görünüyor (önce `null` dönüyordu).
- **NoSQL injection gövdesi 500 dönmüyor.** `app/authentication/service.py:64`
  artık yalnız `str` kabul ediyor; `{"$ne": null}` gibi gövdeler şemaya gider
  ve **400** döner. Beş varyantın beşi de düzeltildi.
- **`GET /api/crops` `?farm_id=` filtresini uyguluyor.** Parametre
  sessizce yok sayılmıyor; olmayan/yabancı tarla için **404** dönüyor.
- **Boş dosya indirme artık mümkün değil.** Excel ve PDF uçları gerçek veri
  satırı sayısını **`X-Data-Rows`** header'ı ile bildiriyor;
  `frontend/templates/ayarlar.html` `0` değerini reddedip "bu aralıkta
  görüntülenecek kayıt yok" diyor. Önce koruma yalnız `!res.ok` kontrol
  ediyordu, yani 200 + boş gövde "başarı" sayılıyordu.
- `GET /api/devices/<id>/health` → **500 `TypeError`**: `battery_level` sayısal değilse
  (`None` ya da string) `battery_level < 20` karşılaştırması çöküyordu. Farm-kapsamlı
  `farm_device_health`’te zaten bulunan `isinstance(battery_level, (int, float))`
  koruması düz yola da eklendi; testle kilitlendi.

### Changed
- **Testler artık içerik doğruluyor.** `tests/test_modules_coverage.py` içindeki
  `_assert_xlsx` yalnız PK magic byte'a bakıyordu (boş çalışma kitabı da ZIP'tir);
  artık `max_row` üzerinden **veri satırı** ölçüyor ve `X-Data-Rows` ile
  tutarlılığını assert ediyor. Excel testleri artık gerçek veri üretiyor.
  `tests/test_devices_service_branches.py` içindeki
  `test_uretim_yazma_anahtari_stats_aramasiyla_ayni_degil` testi **hatayı
  kilitliyordu** (`total_readings == 0` bekliyordu); tersine çevrildi.
- `app/services/analytics.py`, `app/services/ml_service.py` ve
  `app/analytics/intelligence.py` `ObjectId(...)` yerine `parse_object_id`
  kullanıyor (geçersiz girdide 500 fırlatıyordu) ve `sensor_readings`
  koleksiyonuna bağlandi.
- Eksik MongoDB indeksleri eklendi (`sensor_readings` için `metadata.user_id`
  + `timestamp` ve `metadata.device_id` + `timestamp`; `irrigation` için
  `farm_id` + `created_at` ve `user_id` + `status`); yazıcıyla uyumsuz indeks
  alanları düzeltildi (`fields.crop_type` -> `crop_name`, `crops.field_id` ->
  `crops.farm_id`).
- `app/admin/esp.py` ve `app/iot/comms_api.py` yazdığı kayıtlara `user_id`
  ekliyor — bu kayıtlar aksi halde GDPR dışa aktarımı ve hesap silme
  kapsamı dışında kalıyordu.

### Removed
- **`app/search/engine.py` silindi** — ikinci bir arama modülüydü ve
  blueprint'i (`/api/search/all`, `/farms`, `/devices`) **hiçbir yerde
  kaydedilmemişti**; yani o uçlar hiç çalışmamış, Flask 404 döndürmüş.
  `app/search/__init__.py` (`search_bp`) tek kaynak olarak kaldı.
  Buna rağmen iki test "modül import edilebiliyor" diye **yeşil** geçiyordu —
  P0-15'in tanımladığı sahte yeşilin en saf örneği; ikisi de artık
  `app.blueprints` kayıt defterine bakıyor.
- **`check_threshold_alerts(readings)` ve `DEFAULT_THRESHOLDS` kaldırıldı**
  (`app/services/notifications.py`). İkisi de `{sensor_type, value}`
  biçimindeki **ölü şemayı** bekliyordu ve **hiçbir üretim modülü
  çağırmıyordu** — yalnız 12 test çağırıyordu. Yaşayan ve üstelik daha
  yetkin karşılığı `evaluate_reading`: kullanıcı eşik ayarlarını ve
  **cooldown**'u uygular, `type` alanını doğru yazar, bildirimi
  `create_notification` ile üretir (push/WebSocket). Ölü yol bu üç
  eksiğiyle birlikte duruyordu ve yanlış şemayla çağrılırsa sessizce
  0 bildirim üretirdi. 12 ölü test de kaldırıldı; ölçtükleri davranışların
  karşılığı `TestEvaluateReading`'de kanonik şemayla zaten test ediliyor.
  Kilit: 3 yeni test — fonksiyon/sözlük geri gelirse ve üretim yollarında
  `"sensor_type"` sabiti görünürse FAIL.

- **9.33 — 9 kayıtsız blueprint, ~30 ölü uç kapatıldı.** Diskteki her
  `Blueprint(...)` tanımı AST ile taranıp kayıt defteriyle karşılaştırıldı:
  50 tanımın **9'u hiçbir yerde kayıtlı değildi**. İki ayrı sonuç doğdu:
  - **Kurtarılanlar:** `iot_comms` (`/api/iot/measurements`, `/events/critical`,
    `/sync`, `/devices/<id>/status|sky-history`) ve `weather_api`
    (`/api/weather/history`) — bu uçların **hiçbir karşılığı yoktu**, yani
    hiç çalışmamışlardı. `iot_comms` özellikle önemliydi: 9.20'de bu modülü
    kanonik okuma şemasına bağladığımız düzeltme, uçlar 404 verdiği için
    **üretimde hiç görünmemişti**. Artık kayıtlı.
  - **Silinen ölü kopyalar:** `automation/rules.py`, `compare/analytics.py`,
    `users/profile.py`, `export/gdpr.py`, `sensors/data.py`,
    `analytics/optimization.py` (blueprint) ve `api/changelog.py`. Her birinin
    **KAYITLI** bir karşılığı olduğu tek tek doğrulandı — örn. `users/profile.py`
    ile `users/routes.py` aynı `/profile` ve `/preferences` yollarını veriyordu,
    kaydedilseydi çakışırdı. `analytics/optimization.py`'nin **saf hesaplama
    fonksiyonları korundu** (`calculate_irrigation`,
    `get_weather_forecast`); yalnız erişilemeyen HTTP katmanı kaldırıldı.
  - `changelog` ucu ayrıca **uydurma sürümler** döndürüyordu (`3.0.0/2.0.0/1.0.0`);
    `pyproject.toml`'daki gerçek sürüm **0.1.0**. Kaldırıldı.
  - **Çakışma fark edildi:** `weather_api` kaydedilince `/current` ve
    `/forecast` KAYITLI `weather/routes.py` ile aynı yollara düşüyordu; Flask
    ilk eşleşmeyi çalıştırdığı için ikinci kopya sessizce erişilemez olurdu.
    Kayıt "düzeltme" gibi görünüyordu ama ikinci bir kopya üretiyordu — bu
    yüzden yalnız benzersiz `/history` korundu. Aynı sırada `?days=abc`
    **500** veriyordu, artık **400**.
  - **Testler geçici prefix'le kaydediyordu:** `sensors_data`,
    `users_service`, `automation_rules` blueprint'leri test fixture'larında
    `/api/sensors-data`, `/api/automation-rules-boundary` gibi **izole
    prefix'lerle** kaydedilmişti. Testler "çalışıyor" sanıyordu; üretimde bu
    uçlar 404 veriyordu. `is not None` deseninin daha yaygın hâli.
  - **Yeni kapı `tests/test_blueprint_registration.py`:** kritik blueprint'ler
    kayıtlı mı, kayıtsız her blueprint gerekçeli mi, `try/except` içindeki
    kayıt sessizce düşmüş mü ve kayıtlı görünen uç gerçekten HTTP yanıtı
    veriyor mu — dördü ölçülüyor. Yeni modül kayıt unutulursa kapı düşer.
  - ~1.000 satır ölü test temizlendi; 14 sahte "import edilebiliyor" testi
    gerçek davranış testine dönüştü.

### Known Issues (açık — düzeltilmedi)
- **Cascade eklendi → tarla silinince ölü kayıt kalmıyor** — `DELETE /api/farms/{id}`
  artık `crops`, `fields`, `irrigation`, `irrigation_schedules` kayıtlarını da
  siliyor ve gövdede `cascade` sayacıyla neyin silindiğini bildiriyor.
  Cihazlar **silinmiyor** (kullanıcının envanteri), yalnız `farm_id`/`field_id`
  bağı çözülüyor. Kilit: `TestFarmDeleteCascade` (5 test — başka kullanıcının
  verisi korunuyor, yabancı tarla 404).
- **Ölü service kapatıldı:** `app/services/analytics.py::AnalyticsService` artık
  iki üretim ucuna bağlı — `GET /api/analytics/activity` (denetim kayıtlarından
  aktivite özeti) ve `GET /api/analytics/farm/<id>?metric=all|sensors|irrigation|yield`
  (sensör/sulama/verim analitiği). Bağlama sırasında servisin `audit_logs`
  filtresinde **üçüncü bir şema hatası** bulundu: filtre `str(user_id)`
  yazıyordu, oysa `AuditLogger` **ObjectId** yazıyor → aktivite özeti her zaman
  0 dönecekti. `_audit_user_filter` ile tek merkezden `parse_object_id`
  uygulandı. Tarla ucunda **sahiplik kontrolü** var (başkasının tarlası 404).
- **P0-15'in CI kapısı eklendi:** `scripts/assert_quality.py` — AST ile
  "doğrulama içermeyen" ve "yalnız HTTP durum kodu kontrol eden" testleri
  sayar; `.github/workflows/ci.yml`'ye `Test quality gate (P0-15)` adımı
  eklendi ve sayı **artarsa** CI'yi kırar (regresyon kapısı).
  Ölçüm: 1.537 test fonksiyonu, **0** doğrulamasız, 136 yalnız-HTTP.
  **9.30:** 12 doğrulamasız testin hepsi ölçülebilir hale getirildi
  (sayaç `assert_not_called`, cache temizleme işareti, log kaydı, handler
  kaydı, scheduler iş id'leri) → eşik `--max-no-assert 0`'a çekildi.
  Aynı turda "yalnız HTTP" **kriteri** düzeltildi: `status_code == 404`
  zayıf test değildir (erişim reddi tek başına doğrulamadır) ve
  doğrulama yardımcıya devredilmiş testler (`_assert_xlsx(...)`)
  sayılmaz → 344 → **136**. Aracın **kendi 33 testi** var
  (`tests/test_assert_quality_tool.py`) — biri de kriterin **körleşmesini**
  (0'a düşmesini) yakalar. Ölçüm aracı doğrulanmazsa yanlış ölçer ve
  yanlış güvence üretir.
- **Yararsız test silindi:** `tests/test_zz_crud.py` (6 satır, `test_zz_`
  geçici-ad deseni, 3 eski commit'ten beri track'li). Adı CRUD ama içeriği
  `db_instance is not None`; **tek başına koşunca FAILED** idi (tam suite'te
  başka testler `app`'i ayağa kaldırdığı için yanlışlıkla yeşil görünüyordu).
- 🟡 **Testlerin bir kısmı hâlâ yalnız HTTP kodu kontrol ediyor** — 9.26'da
  ölçülen sayının geri kalanı: Excel/Rapor testleri düzeltildi ve CI'a
  `assert_quality.py` kapısı eklendi ve 12 doğrulamasız test ölçülebilir
  hale getirildi (eşik artık **0**), ancak **136 test** hâlâ yalnız HTTP
  durum kodu kontrol ediyor (en yoğun: `test_utils.py`, `test_irrigation.py`,
  `test_auth.py`, `test_api.py`).
- ⚠️ `app/services/analytics.py` **artık ölü değil** (9.28'de iki üretim
  ucuna bağlandı) — kayıt 9.20'den kalmış, güncel.
- ⚠️ `app/admin/esp.py` artık kanonik `sensor_readings` şemasına yazıyor;
  `app/iot/comms_api.py` ise paket arşivini `sensor_data`da tutmaya **devam
  ediyor** (battery/firmware/signal taşır) ama ölçümleri **ayrıca** kanonik
  satır olarak da yazıyor (`_write_canonical_reading`). İkisinin de
  `user_id` alanı taşıyor (GDPR kapsamı).
- ✅ **Çok kiracılı yetkilendirme 13/13 temiz** — B kullanıcısının token'ıyla
  A'nin tarlasını/ekinini/vanasını okuma-silme denemelerinin **tamamı**
  reddedildi (404 / `count:0`); mass-assignment denemesinde gövdeye yazılan
  `user_id` yok sayıldı ve B'nin kimliği yazıldı. Kanıt: `GUNLUK_KONTROL.md` 9.24.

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
