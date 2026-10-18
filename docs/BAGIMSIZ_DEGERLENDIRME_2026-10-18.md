# Bağımsız Kod Değerlendirmesi — 2026-10-18

> Kapsam: `main` @ `485fa88` (shallow/tek commit'lik klon olduğu için son
> "geliştirmeler"in diff'i görülemedi; mevcut anlık görüntü değerlendirildi).
> Yöntem: kod okuma + AST taraması + gerçek araç koşuları. Test suite'i bu
> ortamda **koşulamadı** (MongoDB yok, sistem Python 3.11 / proje 3.12 istiyor).

## 1. Bu oturumda gerçekten koşulan kanıtlar

| Kanıt | Komut | Sonuç |
|---|---|---|
| Sözdizimi | `python -m compileall app ai tests` | ✅ 0 hata |
| Flake8 (CI kapısı) | `flake8 app tests scripts --select=E9,F63,F7,F82` | ✅ 0 |
| Flake8 (tam) | `flake8 app ai` | ⚠️ 11 × F401 (kullanılmayan import) |
| Bandit | `bandit -r app -c pyproject.toml` | ✅ 0 High / 0 Medium, 1 Low (B105 boş parola) |
| Kendi puan motoru | `repository_metrics()` + `score_categories()` | ⚠️ **her durumda 9,8** (aşağıya bakın) |
| Route auth taraması | AST: 268 route, dekoratör + gövde kontrolü | ⚠️ 6 uç tamamen korumasız |
| Ölü modül taraması | AST import grafiği | ⚠️ 17+ prod'da import edilmeyen modül |
| Uygulama boot | `create_app()` (Mongo erişilemez) | ❌ `ServerSelectionTimeoutError` ile çöküyor |

## 2. Puan kartı

| Kategori | Ağırlık | Puan | Kısa gerekçe |
|---|---:|---:|---|
| Güvenlik | %20 | **7,5** | Hash'li parola, JWT revocation, RBAC, rate limit, header'lar, bandit temiz — ama `/api/ml/*` tamamen açık |
| Test & kalite | %20 | **8,5** | 2.518 test fonksiyonu, 0 assert'siz test, blueprint/contract kapıları — ama ölü kod testleri ve mobile 0 test |
| CI/CD | %10 | **9,0** | 6 job, SHA-pin, pip-audit+Trivy, diff-cover, smoke+rollback — küçük kopyala-yapıştır hataları |
| Mimari | %10 | **7,0** | Net katmanlar, 48 blueprint — ama paralel/ölü servis katmanı ve 333 satırlık `ensure_indexes` |
| Dayanıklılık | %15 | **7,0** | Health/metrics, scheduler, cache — ama Mongo yoksa açılışta çökme, kullanılmayan circuit breaker |
| Doküman | %10 | **7,0** | Çok kapsamlı — ama README/ARCHITECTURE/puan kartı sayıları bayat |
| Tedarik zinciri | %10 | **9,0** | Hash'li lock, SBOM+provenance, Dependabot, Trivy |
| Repo hijyeni | %5 | **6,5** | `.env` temiz — ama kökte çöp dosyalar, 432 KB otomatik günlük, F401'ler |
| **GENEL** | 100% | **7,8 / 10** | Bağımsız ölçüm (7,5–8,0 bandı savunulabilir) |

Projenin kendi resmî tablosu **8,6**, günlük otomatik skor **9,8** diyor.
Fark, aşağıdaki iki yapısal nedenden geliyor.

## 3. P1 bulgular (önce bunlar)

### P1-1 — `/api/ml/*` uçlarının tamamı kimlik doğrulamasız
`app/ml/routes.py:31-168` · kayıt: `app/routes.py:103`

| Uç | Metot | Etki |
|---|---|---|
| `/api/ml/anomaly/check` | POST | **Yazma**: kimliksiz çağrı `db.anomalies`'a kayıt atıyor |
| `/api/ml/anomaly/history` | GET | **Veri sızıntısı**: `user_id` filtresi yok, tüm cihazların anomalilerini döndürüyor |
| `/api/ml/predict/yield` | POST | Kimliksiz tahmin |
| `/api/ml/optimize/irrigation` | POST | Kimliksiz, `field_id` ile başka kullanıcının tarlası sorgulanabiliyor |
| `/api/ml/health` | GET | Bilgi ifşası |

Hiçbirinde dekoratör yok ve global `before_request` (`app/core/middleware.py:24`)
yalnızca feature-flag bakıyor, auth yapmıyor. `GUNLUK_KONTROL.md` §7'deki
"269 rota tarandı → korumasız yazma ucu **0**" iddiası bu nedenle yanlış.
**Öneri:** `@user_auth_required` + `anomaly_history`'de `user_id` filtresi.

### P1-2 — Kalite skoru doygun: 9,8 aslında "tavan"
`scripts/quality_score_model.py:47-124`

Rubriği olduğu gibi bugünkü depo üzerinde çalıştırdım (kapsam %95/87,5,
JUnit 2809 test varsayımıyla) → **tam olarak 9,8** çıktı; 12 Ekim (2.419 test,
%94,1) ile 15 Ekim (2.809 test, %95,0) satırları da 9,8. Nedeni:

- `hygiene` kategorisinde toplanabilecek **toplam puan 6** (2+1+1+1+1) →
  ağırlıklı katkısı hep 0,3. Yani genel tavan yapısal olarak **9,8**.
- `quality`: satır ≥%75, branch ≥%65, pass %100, test ≥1.160 olunca 10/10 →
  %95 ile %75 aynı puanı alıyor.
- `security`: 4,0 taban + "geniş except yok" + ".secrets.baseline var" +
  "tracked .env yok" + "CI'da bandit var" = 10/10. Yetkilendirme hiç
  ölçülmüyor; P1-1 bu yüzden skora hiç yansımıyor.
- `cicd`: kapıların 4'ü varsa 10'a doyuyor (`coverage_gate` False olsa bile —
  `cov-fail-under=70` aranıyor, CI'da 78 yazıyor, `quality_score.py:175`).

Sonuç: metrik 12 Ekim'den beri **regresyon ayırt edemiyor**. Bir kalite kapısı
için bu, "yeşil" bilgisinin bilgi taşımaması demek.
**Öneri:** hijyene 4 puan daha ekle (tavan 10), eşikleri sürekli fonksiyona
çevir (örn. kapsam puanı = `(line-60)/40`), güvenliğe "korumasız yazma ucu = 0"
kapısını gerçek AST taramasıyla bağla.

### P1-3 — MongoDB yoksa uygulama açılmıyor
`app/database/__init__.py:47-49` (`raise`) → `app/__init__.py:111` (`ensure_indexes`)

`init_app` içinde `ping` başarısızsa istisna yukarı fırlıyor; `create_app()`
tamamen çöküyor. `docker-compose.prod.yml`'de `restart: always` olduğu için
Mongo'nun kısa bir kesintisinde konteyner crash-loop'a girer ve `/health`
ucuna hiç ulaşılamaz. Ayrıca `ensure_indexes` (333 satır) her açılışta onlarca
DDL çalıştırıyor; runtime kullanıcısına index yetkisi gerekiyor.
**Öneri:** bağlantıyı tembel kur, açılışta sınırlı retry/backoff uygula,
index'leri ayrı bir "migrate" adımına taşı.


## 4. P2 bulgular

1. **Ölü/paralel modüller (~17):** `app/services/device_service.py`,
   `circuit_breaker.py`, `rate_limiter.py`, `iot_manager.py`,
   `websocket_manager.py`, `alert_service.py`, `energy_optimizer.py`,
   `ml_predictor.py`, `app/sync/*`, `app/monitoring/*_monitor.py` prod kodunda
   import edilmiyor; yalnız testleri var (ör. `app/iot/manager.py` kullanılıyor,
   `app/services/iot_manager.py` kullanılmıyor). Kapsam yüzdesini yükseltiyor,
   bakım yükü ve yanlış güven üretiyor. `tests/test_coverage_boost.py` gibi
   dosyalarda `assert modul is not None` şeklinde yalnız import doğrulayan
   testler var (repoda 180 `assert ... is not None`).
2. **Doküman kayması:** `ARCHITECTURE.md:4-26` var olmayan `app/routes/`
   paketini (web.py/iot.py/ota.py) anlatıyor — gerçekte tek `app/routes.py`.
   README 2.809 test / %87,7 derken günlük tablo %95 diyor. `GUNLUK_KONTROL.md`
   mimari satırı "create_app 410 satır" diyor, gerçek **161**. `EVALUATION_REPORT.md`
   "CONTRIBUTING.md yok" diyor, dosya mevcut.
3. **`daily-score.yml:54-55`** aynı `pip install --require-hashes` komutunu iki
   kez çalıştırıyor (her koşuda boşa süre).
4. **Bot `main`'e otomatik commit atıyor** (`daily-score.yml:97`, `[skip ci]`);
   HEAD commit'i tam olarak bu. Metrik kendi kendini yazdığı için denetim izi
   ile ölçüm iç içe geçiyor; skor commit'i kod commit'lerinden ayrılmalı.
5. **Kök dizin temizliği:** `ci-junit.zip` (34 KB binary), `test_create.txt`,
   `ao.txt`, `ass`, uzantısız `yapılması_gereken_lot_sistemi` (42 KB),
   `*.bat`/`*.vbs` başlatıcıları. Ayrıca 432 KB / 7.559 satır otomatik günlük
   repoda tutuluyor.
6. **Flake8 tam tarama 11 F401** (`app/api/sensor_routes.py:26,35`,
   `app/services/alert_service.py:16`, `app/sync/retry_policy.py:16` …).
   CI yalnız `E9,F63,F7,F82` seçtiği için görünmüyor.
7. **`/metrics`** (`app/services/monitoring.py:103`) kimlik doğrulamasız.
   Genelde iç ağda kalır; internete açık deploy'da bilgi ifşası olur.
8. **Mobile (`tarim-mobile/`, ~2.000 satır) hiç test içermiyor**; E2E testleri
   varsayılan olarak skip (canlı sunucu gerekiyor).

## 5. Gerçekten iyi olanlar (bunlar küçümsenmemeli)

- **Test disiplini:** 2.518 test fonksiyonu / 157 dosya; assert'siz test 0;
  yalnız-durum-kodu testleri için AST tabanlı "ratchet" (5'ten yukarı çıkamaz);
  `test_blueprint_registration.py` (tanımlı ama kayıtsız blueprint'i yakalar) ve
  `assert_api_contract.py` (frontend çağırıyor, backend'de yok) kapıları
  gerçek dünya hatalarını yakalayan türden.
- **CI/CD olgunluğu:** tüm action'lar commit SHA'sına pinli; hash'li lock +
  lock-sync kontrolü; pip-audit, Trivy, npm audit; diff-cover %80; deploy'da
  smoke test + otomatik rollback.
- **Güvenlik hijyeni:** parola hash'leme, `decode_token_strict`, token
  revocation (jti), 2FA, RBAC (admin/yönetici ayrımı), rate limiting,
  güvenlik başlıkları, KVKK silme, gerçek `mongodump`/`mongorestore` tatbikatı.
  Bandit 0 High/Medium; repoda `.env` yok; arama `re.escape` kullanıyor;
  kullanıcı güncellemeleri alan beyaz listesine bağlı (mass-assignment yok).
- **Kod temeli:** ~30 bin satırda yalnız 3 `except Exception` ve 1 çıplak
  `except`; hiç `eval/exec`, `shell=True`, `debug=True` yok; TODO/FIXME 0.
  `create_app` 161 satır — iddia edilen 410'dan çok daha iyi.
- **Dokümantasyon hacmi:** README, ARCHITECTURE, DEPLOYMENT, SECURITY,
  CHANGELOG, ADR (9 bölüm), API.md, cihaz/IoT protokol dokümanları.

## 6. Öncelik sırası (5 madde)

1. `/api/ml/*` uçlarına auth + `user_id` kapsamı (P1-1).
2. `quality_score` rubriğini doygunluktan çıkar; hijyen tavanını 10'a tamamla,
   eşikleri sürekli yap, güvenlik kategorisine "korumasız yazma ucu" ölçümü ekle.
3. Mongo bağımlılığını açılışta yumuşat (retry/backoff, index'leri ayrı adım).
4. Ölü modülleri sil (testleriyle birlikte) veya neden tutulduğunu belgele.
5. Doküman sayılarını tek kaynaktan üret (README/ARCHITECTURE/puan kartı);
   eski `EVALUATION_REPORT.md`'yi arşive taşı.

## 7. Sonuç

Olgun, disiplinli ve gerçekten çalışan bir platform; CI ve test tarafı birçok
ticari projeden iyi. Ancak **9,8/10 kendi kendini doğrulayan bir sayı**:
rubriğin tavanı o ve güvenlik kategorisi yetkilendirmeyi hiç ölçmüyor.
Bağımsız, kanıta dayalı puanım **7,8/10**. P1-1 kapatılıp rubrik doygunluktan
çıkarılırsa 8,4–8,6 bandı gerçekçi biçimde savunulabilir.
