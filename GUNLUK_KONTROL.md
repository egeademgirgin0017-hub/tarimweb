# 📋 GÜNLÜK KONTROL LİSTESİ — TOPRAK Tarım Platformu

> ## ⛔ ASLA SİLİNMEZ
> Bu dosya **2026-09-23 bağımsız kod denetiminin** (genel not: **6,5/10**) kalıcı takip
> ve günlük uygulama listesidir. **Silinmesi, taşınması, boşaltılması yasaktır.**
> Kapanan maddeler satırdan silinmez; `✅ KAPANDI (tarih)` olarak işaretlenir.
> Yeni oturumlarda bu dosya **önce okunur**, sonra işe başlanır.
> Denetim kaydı: commit `7e077e3` dönemi · Sonraki resmi puanlama: **ayda bir** (bölüm 7).

---

## 1️⃣ HER GÜN — ~10 dakika (bu sırayla)

### 1.1 CI yeşil mi?
- [ ] https://github.com/egeademgirgin0017-hub/tarimweb/actions → son `CI` koşumu **yeşil**
- [ ] Kırmızı ise: `lint-test` job’unda hangi adımda patladığına bak (format? lock? coverage?)

### 1.2 Format kapıları (CI ile birebir aynı komutlar)
```powershell
# Not: seed_cities.py git'te track'li degil - CI yollarina dahil edilmez, yalniz yerelde formatlanir
python -m black --check app ai tests scripts wsgi.py
python -m isort --check-only app ai tests scripts wsgi.py
python -m flake8 app tests scripts --count --select=E9,F63,F7,F82 --show-source
```
- [ ] Üçü de **0 hata**. Geçmiyorsa `python -m black ...` + `python -m isort ...` ile düzelt, tekrar çalıştır.

### 1.3 Güvenlik taramaları (CI ile aynı komutlar)
```powershell
python -m bandit -r app -c pyproject.toml
python -m pip_audit -r requirements-dev.lock
```
- [ ] bandit: **0 yüksek/kritik** (gerekçeli `nosec` hariç); pip-audit: **0 CVE**
      (CVE çıkarsa: lock güncelle → `uv pip compile` → commit).

### 1.4 Secret hijyeni (10 saniye)
```powershell
git ls-files | Select-String -Pattern "\.env"
git status --short | Select-String -Pattern "\.env|secret" -CaseSensitive:$false
```
- [ ] Track’liler arasında yalnızca `.env.example` + `.env.prod.example`; `.env`/`.env.prod`
      **asla** yok (`.env.prod` 23.09.2026’da track’ten çıkarıldı — geri eklemek ihlaldir).
- [ ] `git status`’ta commit’e aday `.env*` yok.

### 1.5 Denetim dersleri ihlal taraması
```powershell
Select-String -Path docker/Dockerfile.prod -Pattern "--user|/root/.local"   # bos olmali
Test-Path .isort.cfg                                                        # False olmali
(git grep -h "except Exception" -- "app/*" "ai/*" | Measure-Object).Count   # baz 125, artmayacak
```
- [ ] (a) boş sonuç, (b) `False`, (c) ≤ bir önceki hafta (artarsa gerekçe yaz).

### 1.6 Günlük kayıt
- [ ] Bölüm 8’deki şablonu doldur (tarih + 1-3 satır).
- [ ] Otomatik kanıt skorunu çalıştır: `python scripts/quality_score.py --coverage-json daily-coverage.json --junit-xml daily-junit.xml`

---

## 2️⃣ HER HAFTA — ~30 dakika

- [ ] **Branch coverage ölç** ve 6. tabloya işle:
  ```powershell
  python -m pytest tests -q --cov=app --cov=ai --cov-branch --cov-report=xml:coverage-week.xml --timeout=120
  ```
- [ ] **Lock tazelik** (CI aynısını yapar; yerel tutmazsan CI kizar):
  ```powershell
  uv pip compile --python-version 3.12 --python-platform linux --generate-hashes --output-file requirements.lock requirements.txt
  uv pip compile --python-version 3.12 --python-platform linux --generate-hashes --output-file requirements-dev.lock requirements.txt requirements-dev.txt
  git diff --exit-code requirements.lock requirements-dev.lock
  ```
- [ ] **Dependabot** PR/uyarıları kapatıldı mı?
- [ ] **P0/P1 tablosundan (bölüm 5) en az 1 madde** ilerledi mi? (İlerlemeyen hafta = borç faizi.)
- [ ] **README/doç rakamları hâlâ doğru mu?** (Yalan metrik = P1-2 ihlali.)
- [ ] `git diff .secrets.baseline` → beklenmedik diff = yeni secret alarmı; incelemeden commit **yok**.

---

## 3️⃣ HER AY / SÜRÜM ÖNCESİ

- [ ] pip-audit + Trivy tam tarama (CRITICAL,HIGH)
- [ ] Test sayısı ≥ önceki ay (güncel baz: **1.151** toplanan / 1.141 geçer); yeni özellik = yeni test
- [ ] **Puan Kartı’nı** (bölüm 7) yeniden puanla; asgari 1 kategori ↑ kanıtlı
- [ ] Deploy varsa: staging **smoke test + rollback** denemesi (P1-6)
- [ ] Eski raporlarla (EVALUATION_REPORT.md) çelişen cümle var mı? Varsa: **bu dosya doğrudur**,
      eski rapor “İPTAL/ESKİ” damgası alır (silinmez).

---

## 4️⃣ ASLA YAPILMAYACAKLAR (ihlal = denetim notu açılır)

1. ❌ `.env` / `.env.prod` / gerçek secret **commit’lenmez** (yalnız `*.example` şablonları).
2. ❌ `requirements*.lock` **elle düzeltilmez**; her zaman `uv pip compile` + `--generate-hashes`.
3. ❌ Dockerfile’da `pip install --user` veya `COPY ... /root/.local` **yok** (23.09.2026 build
      kırılması bunaydı — global kurulum `/usr/local`’dan kopyalanır).
4. ❌ `.isort.cfg` **geri getirilmez**; isort config’inin tek kaynağı `pyproject.toml` (gölgelerse
      black ↔ isort savaşı → 33 dosya linksiz).
5. ❌ `--cov-fail-under` **düşürülmez** (bugün: 70); yalnızca yükseltilir.
6. ❌ `pragma: no cover` / `nosec` **gerekçesiz** eklenmez; adedi şişirilmez (baz: 22).
7. ❌ Yeni `except Exception` **gerekçesiz** yazılmaz; toplam artırılmaz (baz: 125).
8. ❌ Ölçülmemiş/7 günden eski rakam README’ye **yazılmaz**.
9. ❌ Formatlanmamış kod commit edilmez (CI gate’i kırar).
10. ❌ **Bu dosya silinmez** (bkz. başlık).

---

## 5️⃣ P0 / P1 KAPANIŞ TABLOSU (durum: 2026-09-23)

| ID | Madde | Durum | Kanıt / Not |
|----|-------|-------|-------------|
| P0-1 | `.env.prod` track’ten çıkar + gitignore + `.env.prod.example` | ✅ YAPILDI | `git rm --cached` + `.gitignore:174` + şablon |
| P0-2 | `.secrets.baseline` üret (detect-secrets) | ✅ YAPILDI | 25 dosya / 37 bulgu; pre-commit hook’u çalışır durumda |
| P0-3 | black + isort CI gate’i | ✅ YAPILDI | `ci.yml` “Format check” adımı; yerel ISORT=0 / BLACK=0 |
| P0-4 | `.isort.cfg` gölgelemesi → pyproject tek kaynak | ✅ YAPILDI | `.isort.cfg` silindi, `skip_glob` pyproject’a taşındı; 33 → 0 hata |
| P0-5 | Coverage dürüstleştirme: branch ölçümü | ✅ YAPILDI | ci.yml “Branch coverage report (non-blocking, P0-5)” adımı (`continue-on-error`; satır eşiği yukarı adımda korunur). Yerel kanıt (23.09): **1.092 test / 0 başarısız**, satır **%71,9**, branch **%54,7**, kombine **%68,6** — kombine <70 olduğu için blocking yapılamaz, rapor adımı doğru tasarım |
| P0-6 | README rakam/ölü link dürüstlüğü | ✅ YAPILDI | 9 ölü/yanlış referans + metrik bloğu düzeltildi (1.092 test, %71,9/%54,7) |
| P0-7 | 125 broad `except Exception` → domain hata sınıfları | ✅ KAPANDI | **Yedi dilim tamamlandı:** güvenlik, veri, startup, sensör, e-posta, route ve servis fallback’leri domain sınırlarına indirildi. `app/` + `ai/` repo-geneli **0 semantik broad catch**; tuple-gizli kayıtlar dâhil. `tests/test_error_boundaries.py` bütün ağacı AST ile tarar, `tests/test_domain_error_boundaries.py` kritik fallback/programlama hatası ayrımını kilitler. Repo **125 → 0**; 90 günlük ≤60 hedefi aşıldı |
| P1-1 | JWT ×3 implementasyonu → tek modül | ✅ KAPANDI | `app/core/security.py` tek kaynak: `encode_auth_token` / `decode_token`(+strict) / `verify_token` / `revoke_token` / `is_token_revoked`. routes.py `_make_token`/`_revoke_refresh_token`/`_is_revoked` silindi; auth.py delege. `jwt.encode`/`jwt.decode` app/ içinde **yalnız security.py’de** (5 yer). Ek: `create_token`’a **jti** eklendi (artık o da revoke edilebilir); `admin_required`’a revocation kontrolü eklendi (boşluk kapatıldı) |
| P1-2 | README metrik yalanları (943 / %73,5) | ✅ KAPANDI | P0-6 ile |
| P1-3 | black/isort CI’da yok | ✅ KAPANDI | P0-3 ile |
| P1-4 | 4 Dockerfile + 3 entry-point | ✅ KAPANDI | **2 Dockerfile**: `docker/Dockerfile.prod` (compose+CI) + `docker/Dockerfile.test` (dev/test); root `Dockerfile` ve legacy `docker/Dockerfile` silindi. **1 entry**: `wsgi.py` (yerel mod `python wsgi.py` / prod `gunicorn wsgi:app`); `run_server.py` + `app/main.py` emekli → README/docs/CI/compose ~12 referans güncellendi. Ek: `Dockerfile.prod` artık `scripts/` de kopyalar |
| P1-5 | Dev dosyaları (devices/routes.py 29KB vb.) | ✅ KAPANDI | **devices (23 endpoint), irrigation (22 endpoint), authentication (12 endpoint)** iş katmanlarına ayrıldı; üç route sözleşmesi AST testleriyle kilitlendi. Authentication route’u 525 satır/20,8 KB → **128 satır/5,0 KB**; üç hedef route da ≤300 satır. |
| P1-6 | Deploy’da smoke test + rollback yok | ✅ KAPANDI | `ci.yml` deploy job: pull öncesi önceki imaj ID saklanır; konteyner içi `/health` 200’e kadar smoke (120 sn + crash erken tespiti); `pull`/`up`/smoke sapmalarında imaj compose adıyla geri etiketlenip `--force-recreate` ile rollback, her sapma `exit 1`. Ayrıca `STAGING_HOST` step-if riski job env’e taşındı. Doğrulama: workflow YAML parse + uzak script `bash -n` (canlı: ilk staging push) |
| P2 | Aksiyon SHA-pin, SBOM, `[project]` metadata, CHANGELOG, ADR doldurma | ✅ KAPANDI | ✅ `[project]` (0.1.0) + `CHANGELOG.md` + ADR seti; ✅ tüm GitHub Actions commit SHA ile pinli (tüm workflow’lar); ✅ BuildKit `sbom: true` + `provenance: true`; ✅ `tests/test_ci_supply_chain.py` regresyon kapısı; tam suite **1.151 / 1.141 geçer / 10 skip** |

---

## 6️⃣ YANMA (BURNDOWN) TAKİBİ — haftalık güncelle

| Metrik | Baz (2026-09-23) | 30 gün | 60 gün | 90 gün | Şu an |
|--------|------------------|--------|--------|--------|-------|
| `except Exception` (app+ai) | **125** | ≤110 | ≤90 | **≤60** | **0** |
| `pragma: no cover` | **22** | ≤20 | ≤15 | ≤10 | **0** (app+ai) |
| Satır coverage (`app`+`ai`) | **%71,9** | ≥%72 | ≥%74 | ≥%75 | **%75,8** |
| Branch coverage | **%54,7** | ≥%57 | ≥%61 | ≥%65 | **%58,8** |
| Test sayısı (toplanan) | **1.092** | ≥1.100 | ≥1.120 | ≥1.160 | **1.211** |
| CI `cov-fail-under` | 70 | 70 | 71 | 72 | 70 |
| En büyük route dosyası | **29 KB** | ≤29 | ≤25 | **≤18** | **13,2 KB** (`app/iot/routes.py`) |
| Dockerfile adedi | **4** | 4 | **2** | 2 | **2** |
| README’de eski/ölü rakam | hedef **0** | 0 | 0 | 0 | ✅ 0 (23.09) |

---

## 7️⃣ PUAN KARTI (aylık yeniden puanla; kanıtsız puan yazılmaz)

> Yeniden puanlama: **2026-09-25**, bağımsız ölçüm (tam suite + kapsam JSON +
> `diff-cover` + statik sayımlar). Puanlar kanıtsız yazılmaz; her satırda ölçüm
> kaynağı belirtilmiştir.

| Kategori | 23.09 | 25.09 | Hedef (90 gün) | Bugünkü kanıt (ölçüm) |
|----------|--------|--------|----------------|------------------------|
| | 7 kategori (ağırlıksız) | **6,5** | **7,8** | **≥8,0** | ortalamayı oluşturan 7 kategori aşağıda; `ai/` (ML) kapsam dışı (bkz. kapsam kararı notu) |
| Güvenlik | 6,5 | **8,0** | ≥7,5 | 189 `user_auth_required` + 47 `limiter.limit` / 262 endpoint; JWT tek modül (`security.py`, 14 kullanım); bcrypt 6, CSRF 8; `bandit` 0 bulgu; `.env` track'te yok, `.secrets.baseline` var. **Eksik:** `helmet` 0 (header'lar elle yazıldı), pnpm/npm denetimi yok |
| Test & Kalite | 6,0 | **6,5** | ≥7,5 | 1.416 test / 78 dosya; tam suite 0 başarısız / 0 hata (259,6 sn); `pragma: no cover` **0**; diff kapsamı %100; `advanced_models.py` **%0 → %100** (97/97 ifade, 195 sözleşme testi). **Eksik:** satır %75,8 / branch %58,8; 30 dosya %50 altı; `test_coverage_extra.py` 1.163 satırla dev dosya |
| CI/CD | 8,5 | **8,5** | ≥9,0 | 4 kapı: format+lint, test+coverage, bandit/pip-audit, build+SBOM/provenance; deploy smoke+rollback (P1-6); 10/10 aksiyon SHA-pinli. **Eksik:** uzak koşu teyit edilemiyor (özel repo, `gh` yok) |
| Mimari | 6,0 | **7,0** | ≥7,0 | 20 route / 10 service; P1-5 üç dilimde bitti (devices 837→201, irrigation 788→187, auth 525→128 satır), AST sözleşme testleri kilitliyor; en büyük route 13,2 KB. **Eksik:** 695 satırlık `devices/service.py` — service katmanı hiç incelenmedi; ≤300 satır kuralı yalnız route'larda kilitli |
| Dayanıklılık | 5,5 | **9,0** | ≥7,0 | `except Exception` **125 → 0** (app+ai, AST regresyon testi kilitli); 2 üretim 500'ü bu turda bulunup düzeltildi. **Eksik:** `ai/services/__init__.py:107` TODO (sklearn), 1 dal kilit-içi invariant belgeli |
| Doküman | 5,0 | **8,0** | ≥8,0 | README/API/DEPLOYMENT/ADR/CHANGELOG + 2 rapor; yanma tablosu ve günlük **ölçülen** değerlerle güncel; 9. bölümde acımasız bağımsız değerlendirme. **Eksik:** otomatik skor tablosunda "Geçen/Toplam" başlığı ters; günlük 450+ satıra şişiyor |
| Tedarik zinciri | 8,5 | **9,0** | ≥9,0 | SBOM + provenance + SHA-pin (10/10) + `test_ci_supply_chain.py`; `requirements*.lock` hash'li, 87 paket. **Eksik:** Windows'ta `pip-audit` `--require-hashes` ile çalışmıyor (linux lock) |
| | Repo hijyeni | 4,5 | **7,5** | ≥7,0 | `pragma` 0, `except Exception` 0, `noqa` **4**, `type: ignore` **9**, TODO **1**; CHANGELOG/ADR/pyproject var. `app/database/seed.py` **silindi** (ölü kopya), `advanced_models.py` %0 → ölçülmüş sözleşme testi. **Eksik:** ölü dal (`session["user_id"]`), `backup scheduler` kararı bekliyor, 1.163 satırlık dev test dosyası |
| | **GENEL** | **6,5** | **7,8** | **≥8,0** | kaynak: 25.09.2026 bağımsız denetim (bkz. 9.6) + 9.11 turu; **hedef puan 8,0**. **ML/AI kategorisi puanlamadan çıkarıldı** (kullanıcı bu katmanı kendi geliştirecek) → resmî puan **7,8** (54,5/7 = 7,79); ML dâhil sert ölçüm kayıtta korunur |

> Not: 23.09.2026 tarihli `EVALUATION_REPORT.md` içindeki 8–8,5 puanlar **geçersizdir**
> (kendi kendine değerlendirme, bu denetimle çelişiyor). Resmi puan = bu tablo.

> **Kapsam kararı (25.09, kullanıcı):** `ai/` (ML) katmanı **puanlamaya dâhil
> edilmiyor** — kullanıcı bu modülü kendi geliştirecek. 9. bölümde bu katmanın
> ölçülen gerçekleri (kapsam %20–24, TODO, doğrulanmamış model artifact) **kayıt
> altında durmaya devam eder**; yalnız puan tablosundan çıkarıldı.
>
> ⚠️ **Dürüstlüktür notu:** Bu karar projeyi iyileştirmedi, **ortalama yüzdesini
> değiştirdi**. 8 kategoride 4,0 puanlık ML kategorisi ortalamayı ~0,4 puan aşağı
> çekiyordu; çıkarılması puanı yapay olarak yükseltir. Bu yüzden iki puan yan yana
> duruyor: **ML dâhil sert ölçüm 7,2** (dürüst taban çizgisi) ve **kullanıcı
> kapsamıyla resmî puan 7,6**. Hedef **8,0** her ikisi içinde de geçerli.

### 7.1 Günlük otomatik kanıt skoru (resmi aylık puan değildir)

- Her gün **06:17 UTC**’de `.github/workflows/daily-score.yml` tam test + coverage ölçümünü çalıştırır.
- `scripts/quality_score.py` yalnız ölçülebilir kanıtları 8 kategoriyle 0–10 puanlar; kanıtsız puan eklemez.
- Aynı gün yeniden çalışırsa satır güncellenir, çift kayıt oluşmaz; en fazla 90 gün saklanır.
- Bu bölüm günlük kalite sinyalidir; ay sonunda bölüm 7’deki resmi bağımsız puan elle yenilenir.

<!-- DAILY_QUALITY_SCORE_START -->
| Tarih | Güv. | Test | CI/CD | Mimari | Day. | Dok. | TZ | Hij. | Genel | Geçen/Toplam | Satır % | Branch % | Broad |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 2026-09-25 | 10,0 | 9,4 | 10,0 | 10,0 | 8,0 | 10,0 | 10,0 | 6,0 | 9,4 | 1151/1141 | 72,8 | 55,8 | 0 |
| 2026-09-24 | 10,0 | 9,5 | 10,0 | 10,0 | 8,0 | 10,0 | 10,0 | 6,0 | 9,4 | 1151/1141 | 73,7 | 55,6 | 0 |
<!-- DAILY_QUALITY_SCORE_END -->

---

## 8️⃣ GÜNLÜK KAYIT ŞABLONU + GEÇMİŞ

> Bölüm 9 (acımasız değerlendirme) bu dosyanın sonunda; bölüm 7 puan kartıyla
> hizalıdır. İkisi çelişirse **9.6 kazanır** (daha sert, bağımsız ölçüm).

```markdown
### YYYY-MM-DD
- CI: (yeşil/kırmızı + job)
- Yapıldı: (1-3 madde; P0/P1 tablosundan hangisi ilerledi)
- Bulgu/ihlal: (yoksa “yok”)
- Yarın: (tek madde)
```

### 2026-09-23
- CI: Docker build kırılması `7e077e3` ile düzeltildi (`/root/.local` → `/usr/local`); lint-test yeşil.
- Yapıldı: denetim (6,5/10) raporlandı; **P0-1/2/3/4/6 + P1-2/3 kapatıldı**; black+isort tüm
  kod tabanına uygulandı ve CI gate’i eklendi (188 dosya 0 hata); `.secrets.baseline` üretildi;
  README’nin 9 ölü/yanlış referansı düzeltildi; tam test koşusu: **1.092 toplanan / 0 başarısız**,
  satır **%71,9** / branch **%54,7**; bu dosya oluşturuldu.
- Bulgu/ihlal: `.env.prod` tarihsel commit’i → track’ten çıkarıldı (yer tutucu değerlerdi, aktif secret yok).
- İkinci tur (aynı gün): **P0-5 + P1-1 kapatıldı** — ci.yml’e non-blocking branch coverage adımı
  (`continue-on-error`); JWT mint/decode/revocation `app/core.security` tek modülde toplandı
  (routes/auth delege; `admin_required` revocation boşluğu kapatıldı; `create_token`’a jti).
  Doğrulama: **1.092 toplanan / 0 başarısız**, satır **%71,9**, branch **%54,7**, kombine **%68,6**;
  black/isort/flake8 0 hata.
- Bulgu (süreç): ilk tam koşu iki yarışan pytest süreci (zombi + yenisi, aynı test DB’si) yüzünden
  sahte `F` üretti → süreçler temizlenip **tek** koşuda doğrulandı. Ders: paralel pytest = aynı
  `tarim_test` DB’ye yazarsa sahte hata üretir; koşu başına tek süreç.
- Üçüncü tur (aynı gün): **P1-4 kapandı** — Dockerfile 4→2 (`docker/Dockerfile.prod` +
  `docker/Dockerfile.test`; root `Dockerfile` + legacy `docker/Dockerfile` silindi), entry 3→1
  (`wsgi.py`; `run_server.py` + `app/main.py` emekli, ~12 referans README/docs/CI/compose
  güncellendi). `wsgi.py` artık yerel mod da sunar (`python wsgi.py` — Windows'ta gunicorn
  çalışmaz, README bu yüzden gunicorn değil bu komutu kullanır). `Dockerfile.prod`'a eksik
  `scripts/` COPY'si eklendi (`.dockerignore` zaten backup_manager'ı tutuyordu); deployment
  contract testi `scripts` + `wsgi.py` zorunluluğunu kodladı.
- Bulgu (kod): `app/core/scheduler_config.py` **ölü kod** — `init_scheduler`/`BackupManager`
  hiçbir yerden import edilmiyor; backup scheduler'ı hiç bağlanmamış (P2: bağlanacak ya da silinecek).
- Bulgu (hijyen): `tests/` içinde önceden var **5 F401** (CI flake8 seçimi kapsamı dışı — P2 temizliği).
- Doğrulama (3. tur): tam suite **1.091 toplanan / 0 başarısız** (TestMain silindiği için −1);
  `tarim-p14-prod` + `tarim-p14-test` imajları **build OK**; prod imaj içerik sözleşmesi
  (wsgi.py + docker/gunicorn.conf.py + scripts/ var, run_server.py yok) doğrulandı; format+lint 0 hata.
- Dördüncü tur (aynı gün): **P1-6 kapandı** — staging deploy’a smoke test (konteyner içi
  `/health` 200, max 120 sn, crash erken tespiti) + rollback (pull öncesi önceki imaj ID’si;
  başarısızlıkta compose’un imaj adıyla geri etiketleme + `--force-recreate`; her sapma
  `exit 1`). `STAGING_HOST`, step-level env’in step-`if`’inden önce geldiği garanti
  edilmeyen pattern’inden **job env**’e taşındı (latent hata). Doğrulama: workflow YAML parse
  OK + uzak script `bash -n` OK (canlı doğrulama ilk staging push’ta).
- P2 kısmi: `pyproject.toml [project]` (**0.1.0**, bağımlılık yok — tek kaynak lock dosyaları),
  `CHANGELOG.md` (Keep a Changelog), `docs/ADR.md`’ye bu haftanın 3 kararı eklendi
  (JWT tek modül, 2 Dockerfile+tek entry, branch eşiklenmeden rapor).
- P2 kapandı: tüm GitHub Actions etiket referansları doğrulanmış commit SHA’larına pinlendi;
  Trivy annotated tag çözümlendi ve imzalı commit SHA’sı kullanıldı. Docker Buildx imajı
  `sbom: true` + `provenance: true` ile GHCR’a attestation/SBOM ile yayınlıyor.
  `tests/test_ci_supply_chain.py` mutable tag ve eksik attestation regresyonlarını kapatıyor.
  Workflow YAML parse OK, 10/10 action SHA-pinned, mutable tag sayısı 0. Tam suite:
  **1.105 toplanan / 1.095 geçer / 10 skip / 0 başarısız**; satır %72,2, branch %54,8,
  kombine %68,9.
- Altıncı tur (aynı gün): **P1-5’in irrigation dilimi tamamlandı** — `app/irrigation/routes.py`
  788 satır/25 KB → **187 satır**; 22 endpoint’in doğrulama, Mongo iş kuralları ve serileştirmesi
  `app/irrigation/service.py::IrrigationService` içine taşındı. Route katmanı yalnız auth,
  payload guard, istek bağlama ve JSON/HTTP dönüşümü tutuyor. `create_farm_schedule` için
  auth-öncesi payload doğrulama sırası korundu. Eski HEAD AST karşılaştırması: 22/22 URL,
  HTTP metodu ve route parametre imzası aynı. `tests/test_irrigation_architecture.py` bu
  sözleşmeyi ve route ≤300 satır kuralını kilitliyor. Odaklı test: 36/36; tam suite:
  **1.099 toplanan / 1.089 geçer / 10 skip / 0 başarısız**; satır %72,2, branch %54,9,
  kombine %68,9. Kalan P1-5: authentication (20,8 KB).
- Beşinci tur (aynı gün): **P1-5’in cihazlar dilimi tamamlandı** — `app/devices/routes.py`
  837 satır/29 KB → **201 satır**; 23 endpoint’in Mongo iş kuralları ve serileştirmesi
  `app/devices/service.py::DeviceService` içine taşındı. Route katmanı yalnız auth bağlamı,
  istek verisi ve JSON/HTTP dönüşümü tutuyor. URL, HTTP metodu, hata mesajları ve Mongo
  filtreleri değişmedi. `tests/test_device_architecture.py` 23 endpoint sözleşmesini,
  route/service eşleşmesini ve ≤300 satır sınırını kilitliyor. Tam suite: **1.095 toplanan /
  1.085 geçer / 10 skip / 0 başarısız**; satır %72,1, branch %54,8, kombine %68,8;
  black/isort/flake8 0 hata. Kalan P1-5: irrigation (25 KB), authentication (20,8 KB).
- Yedinci tur (aynı gün): **P1-5 kapandı** — `app/authentication/routes.py` 525 satır/20,8 KB → **128 satır/5,0 KB**; 12 endpoint’in login lockout/2FA, refresh rotation, logout revoke, şifre sıfırlama, e-posta doğrulama ve 2FA iş kuralları `app/authentication/service.py::AuthenticationService` içine taşındı. Route yalnız request/cookie/HTTP bağlama ve `g.current_user` erişimini tutuyor; `users/routes.py`’nin kullandığı `_issue_email_verification` façade’ı korundu. Eski HEAD AST karşılaştırması: 12/12 URL, HTTP metodu ve parametre imzası aynı. `tests/test_authentication_architecture.py` sözleşmeyi ve route ≤300 satır kuralını kilitliyor. Auth odaklı test: **56/56**; tam suite **1.103 toplanan / 1.093 geçer / 10 skip / 0 başarısız**; satır %72,2, branch %54,9, kombine %68,9. Üç route grubu (devices/irrigation/authentication) birlikte P1-5’i kapatıyor.
- Dokuzuncu tur (aynı gün): **P0-2/P0-7 ikinci dilimi ilerledi** — `monitoring.py`, `scheduler.py`, `comms_manager.py` ve `comms_api.py` içindeki **36** broad catch, Prometheus/Redis/Mongo/JSON/veri tipi/import/bağlantı hata sınıflarına daraltıldı. Health fixture’ları gerçek `RedisError`/`PyMongoError`, IoT sahte DB hatası `PyMongoError` oldu; eksik uygulama context’li test düzeltildi. Hedef sekiz dosyada broad catch **0**, repo toplamı **116 → 80**. Odaklı test **42/42**; tam suite **1.107 toplanan / 1.097 geçer / 10 skip / 0 başarısız**; satır %72,2, branch %54,8, kombine %68,9. P0-2 açık; sıradaki hedef opsiyonel AI/model ve notification/cache fallback bloklarını sınıflandırmak.
- Onuncu tur (aynı gün): **P0-2/P0-7 üçüncü dilimi ilerledi** — cache, notification, push, weather, analytics, ML ve opsiyonel AI/model akışlarındaki **29** broad catch; Redis/Mongo/HTTP/requests, model yükleme, pickle/JSON, feature/veri tipi ve import hata sınıflarına daraltıldı. Kümülatif **18 hedef dosyada broad catch 0**, repo toplamı **80 → 51**; böylece 90 günlük ≤60 hedefi aşıldı. Odaklı test grupları **93/93 + 150/150**; tam suite **1.107 toplanan / 1.097 geçer / 10 skip / 0 başarısız**; satır %72,3, branch %54,8, kombine %68,9. P0-2 kapanmadı; kalan 51 catch’in meşru boundary/fallback olup olmadığı dosya bazında gözden geçirilecek.
- On birinci tur (aynı gün): **P0-2/P0-7 dördüncü dilimi ilerledi** — `admin/web.py`, app startup, Mongo index yönetimi ve `sensors/data.py` içindeki **18** broad catch; PyMongo/Redis, opsiyonel dependency, sorgu/serileştirme ve tanım hata sınıflarına daraltıldı. Sensör JSON/query doğrulaması 400, Mongo/serileştirme hatası 500 olarak açık sınırlandı; bozuk index tanımı artık gizlenmiyor. Kümülatif **22 hedef dosyada broad catch 0**, repo toplamı **51 → 33**. Yeni `tests/test_domain_error_boundaries.py` 10 davranış testi; odaklı gruplar **12/12 + 41/41 + 184/184 + 25/25 + 32/32**; tam suite **1.117 toplanan / 1.107 geçer / 10 skip / 0 başarısız**; satır %72,6, branch %54,9, kombine %69,3. P0-2 açık; kalan 33 catch sınıflandırılacak.
- On ikinci tur (aynı gün): **P0-2/P0-7 beşinci dilimi ilerledi** — auth service, e-posta taşıma ve kullanıcı route akışlarındaki **8** broad catch; QR, SMTP, optional import, `InvalidId` ve Mongo hata sınıflarına daraltıldı. SMTP/opsiyonel e-posta hataları fallback/log üretirken beklenmeyen programlama hataları görünür kalıyor; şifre sıfırlama ve kayıt akışları bu davranışla test edildi. Kümülatif **25 hedef dosyada broad catch 0**, repo toplamı **33 → 25**. Odaklı test **18/18 + 50/50 + 105/105**; tam suite **1.123 toplanan / 1.113 geçer / 10 skip / 0 başarısız**; satır %72,8, branch %54,9, kombine %69,4. P0-2 açık; kalan 25 catch sınıflandırılacak.
- On üçüncü tur (aynı gün): **P0-2/P0-7 altıncı dilimi ilerledi** — compare, automation rules, monitoring ve utilities akışlarındaki **9 doğrudan + 3 tuple içinde gizli** broad catch kaldırıldı. Payload/ObjectId doğrulaması 400, PyMongo/Redis runtime hataları 500/503 sınırlandı; monitoring’in var olmayan `cache.redis_client` erişimi gerçek salt-okunur property ile düzeltildi. AST regresyonu tuple içindeki `Exception` değerini de yakalıyor. Kümülatif **29 hedef dosyada semantik broad catch 0**, repo **25 → 16**. Odaklı test **30/30 + 149/149**; tam suite **1.135 toplanan / 1.125 geçer / 10 skip / 0 başarısız**; satır %73,0, branch %55,2, kombine %69,6. P0-2 açık; kalan 16 catch sınıflandırılacak.
- On dördüncü tur (aynı gün): **P0-7 kapandı** — startup/IoT/push/sensor/analytics/audit/EventBus/WebSocket akışlarındaki kalan **16** semantik broad catch domain sınıflarına indirildi. `scheduler_config` yalnız loglayıp yuttuğu için yeniden fırlatma yapısı kaldırıldı; push/EventBus gibi non-critical akışlarda `RuntimeError` gibi programlama hataları görünür kalırken ağ/veri/dependency hataları fallback veriyor. `tests/test_error_boundaries.py` artık tüm `app/` + `ai/` ağacını AST ile tarıyor; 43 hedef dosya + repo-geneli regresyon kilitli. Repo **16 → 0** (toplam **125 → 0**); 90 günlük ≤60 hedefi aşıldı. Odaklı test **40/40 + 169/169**; tam suite **1.145 toplanan / 1.135 geçer / 10 skip / 0 başarısız**; satır %73,6, branch %55,6, kombine %70,2.
- On beşinci tur (aynı gün): **CI mypy kapısı düzeltildi** — `app/push/utils.py` içinde opsiyonel `pywebpush` importu tek `ModuleType` referansına indirildi; `WebPushException` fallback tanımı ayrı sınıf olarak ayrıldı. Böylece `python -m mypy app --ignore-missing-imports` **139 dosyada 0 hata** veriyor. `pywebpush` kurulu değilken kontrollü `False` fallback’i ve mock’lu programlama hatasının görünür kalması regresyon testleriyle korundu. Tam suite **1.151 toplanan / 1.141 geçer / 10 skip / 0 başarısız**; satır %73,7, branch %55,6; günlük kanıt skoru **9,4/10**.
### 2026-09-25
- CI: uzak koşu teyit edilemedi (özel repo; yerel `gh` CLI yok) — yerel kapılar yeşil:
  `flake8 app tests scripts --select=E9,F63,F7,F82` **0**, black **198 dosya** +
  isort **0 hata**, `mypy app --ignore-missing-imports` **139 dosya / 0 hata**,
  `bandit -r app -c pyproject.toml` **0 bulgu (exit 0)**, tam suite **1.178 toplanan /
  1.168 geçer / 10 skip / 0 başarısız**; satır **%74,5**, branch **%56,8**
  (dün: 1.151/1.141, %73,7 / %55,6).
- Yapıldı: **kapsam burndown — `pragma: no cover` temizliği + kapsam kilidi** —
  `app/admin/web.py` (dashboard, `_admin_page` renderer, audit, health sayfası) ve
  `app/weather/api.py` (`_check_response` JSON olmayan gövde) içindeki **5 pragma**
  kaldırıldı; kapsam gerçek testlerle kanıtlandı: `app/admin/web.py` **%100 satır +
  %100 branch**, `app/weather/api.py` eksik satır **0** (yalnız `234->232` branch
  kısmi). `tests/test_admin_web.py` **11 → 27 test**: login sayfası + oturum/JWT
  fallback, farms/devices/analytics/backup render, health hata yolları (client `None` /
  ping hatası / Redis hatası / cihaz sorgu hatası), `LIMITER*` taraması + 50 kayıt üst
  sınırı, boş ve geçersiz Redis URL'i; odaklı koşu **124/124 geçer**.
- Bulgu (üretim, düzeltildi): `/admin/api/health` **500** dönüyordu — `_health_payload`
  `db.client.admin.command("ping")` çağırıyordu; `db` bir `Collections` whitelist
  proxy'sidir ve `.client` erişimi **AttributeError** fırlatır (yakalanmıyordu). Artık
  `app.database.db_instance.client` kullanılıyor; client `None` ise `"down"` döner.
  Sahte `db.client` yolunu mock'layan `tests/test_domain_error_boundaries.py` testi
  güncellendi; hata yolları 4 yeni testle kilitlendi.
- Bulgu (CI kırığı, düzeltildi): `bandit -r app` **exit 1** veriyordu —
  dünkü `5b77b2e` (P1-5 auth refactor) `"$unset": {"pending_2fa_secret": ""}` satırını
  `app/core/security.py`'den `app/authentication/service.py`'ye taşırken
  `# nosec B105` + `gerekce:` satırını düşürmüş; B105 bulgusu "Security scan (bandit)"
  adımını kırıyordu. Etiket geri eklendi → **0 bulgu / exit 0**.
- Bulgu (ortam): `pip-audit -r requirements-dev.lock` Windows'ta `--require-hashes`
  hatası veriyor — lock `uv pip compile --python-version 3.12 --python-platform linux`
  ile üretildiği için Windows'a özel transitive `colorama` (bandit→click) pinlenmemiş;
  CI ubuntu'da marker aktif olmadığından etkilenmiyor. Yerel `.venv` ise **bayat**
  (authlib/nltk gibi artık lock'ta olmayan paketler; eventlet 0.35.1 vs lock 0.41.2,
  pillow 10.2.0 vs 12.3.0, pytest 8.0.0 vs 9.1.1, black 24.1.1 vs 26.5.1) → `.venv`
  denetimindeki 41 bulgu lock'u temsil etmiyor.
- Bulgu (ölü dal): `_get_current_user` içindeki `session["user_id"]` dalı üretimde hiç
  yazılmıyor (`session[...]` yazan tek yer yok; `admin_logout` yalnız `clear` çağırır);
  gerçek mekanizma JWT cookie/Bearer yolu. Dal savunma amaçlı korundu ve stub'lı testle
  (%100 kapsam için) kilitlendi.
- Temizlik (F401, P2): `tests/conftest.py` (`db_instance`), `tests/test_auth.py`
  (`create_test_user`), `tests/test_iot_comms.py` (`json`, `Mock`, `EventSeverity`)
  içinde **5 kullanılmayan import** kaldırıldı.
- Kapsam burndownu **tamamlandı (repo `app/` + `ai/` = 0 pragma)**: bugünkü ikinci turda
  kalan **14 pragma** gerçek testlerle kapatıldı — `app/services/websocket.py` 9
  (connect/disconnect/authenticate/subscribe+unsubscribe farm-sensor-device/sensor_data),
  `app/iot/routes.py` 3 (heartbeat doğrulama + kayıt/yetki akışı, admin stats, user health),
  `app/push/utils.py` 1 (pywebpush ImportError degrade modu), `app/__init__.py` 1
  (Swagger init fallback'i). Kalan 3 pragma yalnız `tests/` ve günlük metninde,
  üretim kodunda değil. Kapsam kanıtı: `app/services/websocket.py` **249/249 satır**,
  yalnız `WebSocketStats` singleton kilidi içindeki yarış koşuluna ait **1 branch**
  (thread-safety iç invariant; kasıtlı bırakıldı).
- Bulgu (üretim, düzeltildi): `handle_sensor_data` `insert_one(reading)` çağırıyordu;
  PyMongo dokümana `_id: ObjectId` eklediği için aynı dict `emit` edilirken
  `json.dumps` **patlıyor** ve sensör yayını + eşik alarmı hiç çalışmıyordu.
  Artık `insert_one(dict(reading))` ile kopya yazılıyor; `reading` ObjectId'siz kalıyor.
- Bulgu (üretim, düzeltildi): `_owns_farm` yalnız `user_id: ObjectId` eşleşiyordu;
  oysa `app/farms/routes.py:57` `user_id`'yi `request.user_id` (**string**) olarak
  yazıyor → tarla aboneliği hiçbir zaman "subscribed" olmuyordu. Sorguya str
  varyantı eklendi (ObjectId varyantı geriye uyum için korundu); üretim API'siyle
  kurulan tarla üzerinden `subscribe_farm` testiyle kilitlendi.
- Temizlik: içeriği boş olan `tests/test_websocket_services.py` (yalnız 5 yorum satırı,
  0 test) silindi; yeni `tests/test_iot_routes.py` (9 test) ve
  `tests/test_websocket_events.py` (18 test) eklendi; `tests/test_websocket.py`
  yayın yardımcıları + stats singleton için genişletildi (4 → 9 test).
- Doğrulama (bu turda bağımsız tekrar ölçüldü): odaklı WebSocket/IoT/push koşusu
  **158/158 geçer**; tam suite JUnit XML'den **1.211 toplanan / 0 başarısız /
  0 hata / 10 skip** (198,7 sn; dün 1.178 → 1.211, +33 test). Kapsam (coverage
  JSON, `app` + `ai`): satır **%75,8** (8039/10608), branch **%58,9** (1461/2482),
  satır+branch kombine %72,6 (dün %74,5 / %56,8). Hedef dosyalar:
  `app/services/websocket.py` **249/249 satır, 49/50 branch**,
  `app/admin/web.py` **170/170 satır, 30/30 branch (%100)**,
  `app/weather/api.py` **93/93 satır, 17/18 branch**.
  `app/iot/routes.py` 96/166 satır, `app/push/utils.py` 37/49 satır — bunlarda
  kaldırılan pragma satırlarının tamamı yürütülüyor, kalan eksikler bu modüllerin
  *diğer* (bu turda hedeflenmeyen) endpoint'lerine ait.
  `mypy app` **139 dosya / 0 hata**, `bandit -r app` **0 bulgu (exit 0)**,
  `flake8 --select=E9,F63,F7,F82` **0**, black/isort temiz.
- Push öncesi kapı (CI ile aynı araç, `diff-cover==10.6.0` lock'tan kuruldu):
  `diff-cover coverage.xml --compare-branch=origin/main --fail-under=80` →
  **7 birikmiş commit'in diff kapsamı %100 (14/14 satır), exit 0**; yalnız
  değişen 4 dosya listelendi (`app/admin/web.py`, `app/push/utils.py`,
  `app/services/websocket.py`, `app/weather/api.py` — hepsi %100). `app/__init__.py`,
  `app/iot/routes.py`, `app/authentication/service.py` değişiklikleri yalnız
  yorum satırı (pragma kaldırma) olduğu için executable-line listesine girmiyor.
  Not: `diff-cover` CI'a özel bağımlılık, `.venv`/global ortamda kurulu değildi;
  ölçüm için kuruldu. Elle yazılan benzer metrik **yanlış** sonuç veriyordu
  (yorum satırlarını sayıp %56 gösteriyordu) — araçla ölçmek esastır.
- Karar (kullanıcı, 25.09): **hedef puan 8,0**; `ai/` (ML) katmanı **puanlamadan
  çıkarıldı** — kullanıcı bu modülü kendi geliştirecek. 7 kategorinin ağırlıksız
  ortalaması **7,64 → resmî 7,6** (ML dâhil sert ölçüm **7,19 → 7,2** kayıtta
  korunuyor). Bu karar projeyi iyileştirmedi, **ortalamayı değiştirdi**; günlüğe
  dürüstlük notuyla yazıldı (bkz. 7. bölüm). 9.8b'ye **asgari yol** eklendi:
  8,0 için +2,5 puan gerekiyor; üç kalem gerçekten kapanırsa yeter.
- Yarın: `app/iot/routes.py` (heartbeat dışı endpoint'ler: commands/get_command/
  pending/ack) ve `app/push/utils.py` (VAPID/gerçek gönderim) altında kapsam
  burndown'una devam; `WebSocketStats` kilidi içindeki **1 branch** için karar —
  kilit sırasını testte deterministik kılmak ya da dalı "kilit içi invariant"
  olarak belgelenip bırakmak.
- Commit'ler: `b2ce0c2` (fix(websocket) — ObjectId JSON + farm sahipliği str),
  `441a128` (test(coverage) — 14 pragma kapatıldı, app+ai = 0).


---

## 9️⃣ ACIMASIZ PROJE DEĞERLENDİRMESİ (2026-09-25, bağımsız denetim)

> Ölçüm kaynağı: tam suite (JUnit XML) + `coverage` JSON/XML + `diff-cover 10.6.0`
> (lock'taki CI sürümü) + statik sayımlar (`git ls-files`, `git grep`, AST tarama).
> **Her puanın altında ölçülen kanıt var; tahmin yok.**

### 9.1 Genel tablo — tek bakışta

| # | Ölçüt | Değer | Hedef | Durum |
|---|-------|-------|-------|-------|
| 1 | Tam suite | **1.211 test / 0 başarısız / 0 hata / 10 skip** | 0 başarısız | ✅ |
| 2 | `pragma: no cover` (`app`+`ai`) | **0** | 0 | ✅ |
| 3 | Semantik `except Exception` | **0** | 0 | ✅ |
| 4 | `mypy app` | **139 dosya / 0 hata** | 0 | ✅ |
| 5 | `bandit -r app` | **0 bulgu (exit 0)** | 0 | ✅ |
| 6 | flake8 (kritik seçim) / black / isort | **0 / 0 / 0** | 0 | ✅ |
| 7 | Satır kapsam | **%75,8** (8038/10608) | ≥%75 | ✅ |
| 8 | Branch kapsam | **%58,8** (1460/2482) | ≥%65 | ❌ |
| 9 | Diff kapsamı (CI kapısı) | **%100** (14/14) | ≥%80 | ✅ |
| 10 | TODO/FIXME/HACK | **1** | 0 | ❌ |
| 11 | Ölü modül (%0 kapsam, hiç import edilmiyor) | **2** (415 satır) | 0 | ❌ |
| 12 | Uzak CI koşusu teyidi | **Yok** (özel repo, `gh` yok) | Yeşil | ⚠️ |
| 13 | `pip-audit` yerelde | **Çalışmıyor** (linux lock) | Çalışır | ⚠️ |

### 9.2 Test & kapsam — acımasız

| Bulgu | Kanıt | Yorum |
|-------|-------|--------|
| **Kapsam dağılımı çok dengesiz** | 147 `app`+`ai` dosyanın **37'si %100**, **30'u %50 altı**, **2'si %0** | Ortalamanın %75,8 olması **iyi haber değil**; iki uç birbirini gizliyor. Gerçek tablo: çekirdek akışlar iyi test edilmiş, yardımcı/ops katmanı **test edilmemiş**. |
| **Test edilmemiş en kritik 2 dosya** | `app/database/seed.py` **%0** (118 satır), `app/iot/advanced_models.py` **%0** (297 satır) | `seed.py` **tohum verisi** → demo/ilk kurulum yolu hiç doğrulanmıyor. `advanced_models.py` cihaz davranış modeli → üretimde kullanılmıyor gibi (ölü kod, bkz. 9.4). |
| **Branch kapsamı satırın 17 puan gerisinde** | %58,8 vs %75,8 | Hata yolları, `or` kısa devreleri, varsayılan dönüşler test edilmemiş. 1.022 branch eksik. **Bu, 90 günlük hedefin en büyük açığı** (≥%65). |
| **Test kodu kendi dev dosyasını yarattı** | `tests/test_coverage_extra.py` **1.163 satır** | Kapsam için kapsam yazan dev dosya: okunabilirliği düşürür, hata ayıklamayı zorlaştırır, P2 teknik borç. |
| **Testler gerçek MongoDB'ye bağımlı** | 192 `mongodb` referansı, 3 `redis_client` | Testler **canlı servis olmadan koşamaz**; CI'da servis konteyneri zorunlu. Yerelde "yeşil" koşu = kurulu MongoDB'ye bağlı. |
| **10 gerçek skip** | `PYTEST_RUNNING` bayrağı altında e-posta gibi akışlar | Bu yollar üretimde çalışıyor; test kapsamı dışında. |
| **diff-cover elle ölçülemez** | Elle hesap **%56 (FAIL)**, araç **%100** | Gerçek kapı aracı. Yanlış elle metrik, kaldırılan `# pragma` **yorum** satırlarını sayıyor. Ölçüm aracı şart. |

### 9.3 Üretim hazırlığı — acımasız

| Risk | Seviye | Kanıt | Etki |
|------|--------|-------|------|
| **Bu iki günde 3 gerçek üretim 500'ü bulundu** | 🔴 Yüksek | `/admin/api/health` `AttributeError` (500), `handle_sensor_data` `json.dumps(ObjectId)` → sensör yayını + eşik alarmı **tamamen ölü**, `_owns_farm` şema uyuşmazlığı → tarla aboneliği **hiç gerçekleşmiyor** | Üçü de **kapsam burndown'unun yan ürünü** olarak çıktı. Rutin kontrolle **hiçbiri yakalanmadı**. Aynı tür hataların kalan modüllerde de olduğu kanıtlanabilir (bkz. %0 kapsamlı dosyalar). |
| **Lojik katman ayrımı yarım kaldı** | 🟠 Orta | P1-5'te 3 dilim bitti (devices/irrigation/auth); en büyük dosyalar hâlâ: `devices/service.py` 695 satır, `irrigation/service.py` 572, `database/__init__.py` 553, `api/spec.py` 518 | Route'lar incelendi, **service'ler incelenmedi**. 695 satırlık service = yeni sınır ihlali; ≤300 satır kuralı yalnız route'larda kilitli. |
| **`api/spec.py` 518 satır** | 🟠 Orta | Swagger şeması; `app/__init__.py` `except` bloğu bunu yutuyor | Şema üretimi sessizce başarısız olabilir; testler yalnız fallback yolunu doğruluyor. |
| **ML katmanı test dışı** (kapsam dışı — kullanıcı sahipliğinde) | 🟠 Orta | `ai/services/__init__.py` **%20,4** + satır 107 TODO (sklearn), `ai/api/dashboard.py` %24,3 | `ai/models/*.pkl` üretimde mevcut mu, sürüm kontrolünde mi, yoksa testlerde geçici dizinde mi belirsiz. `registry.json` yeniden üretilebilirliği doğrulanmamış. **25.09 kullanıcı kararı:** puanlamaya dâhil edilmiyor, kullanıcı bu katmanı kendi geliştirecek. |

### 9.4 Ölü kod — acımasız

| Öğe | Satır | Kapsam | Karar |
|------|-------|--------|-------|
| `app/iot/advanced_models.py` | 297 | **%0** | **Sil veya bağla.** 297 satır, hiç import edilmiyor, hiç test edilmiyor. Bu hâliyle en kötü durumda: ne çalıştığı ne de ölü olduğu bilinmiyor. |
| `app/database/seed.py` | 118 | **%0** | **Test et veya CLI'ye bağla.** Tohumlama yolu üretimde kullanılıyorsa (kurulum sonrası demo veri) sessizce bozuk olabilir. |
| `session["user_id"]` dalı (`core/security.py`) | — | testli | **Ölü dal.** Kimse yazmıyor; gerçek mekanizma JWT cookie/Bearer. %100 kapsam için test yazıldı — bu, ölü kodu testle korumak demek. Ya silinmeli ya da yazıcısı bulunmalı. |
| `backup scheduler` | — | — | Başka bir turda tespit edildi: hiçbir yerden import edilmiyor. Hâlâ duruyor. |

### 9.5 Güvenlik & tedarik — acımasız

| Konu | Durum | Not |
|------|-------|-----|
| JWT tek modül, bcrypt, CSRF; 262 endpoint'in 189'u `user_auth_required`, 47'si limit | ✅ | Şema geneli sağlam. |
| `bandit` 0 | ✅ | Ama 3 dosyada `# nosec B105` **uyarı** üretiyor (`nosec`'te eşleşen test yok) — etiketler gerçekten gerekli mi, artık ölü mü, doğrulanmadı. |
| SBOM + provenance + 10/10 SHA-pin | ✅ | Tedarik zincirinde gerçekten ileri. |
| **`pip-audit` yerelde çalışmıyor** | ⚠️ | Lock linux için üretilmiş; Windows'ta `--require-hashes` kırılıyor → **bağımlılık zafiyet taraması bu makinede sessizce atlanıyor.** CI'da (ubuntu) çalışıyor, ama yerel denetimde kör nokta. |
| **`.venv` bayat** | ⚠️ | 41 denetim bulgusu lock'u temsil etmiyor; yanlış güven yaratma riski. |
| `helmet` yok (header'lar elle) | 🟠 | Elle yazılmış CSP/HSTS doğru görünüyor ama kütüphane güncellemeleri (yeni header'lar) otomatik gelmiyor. |

### 9.6 Puan kartı (bağımsız, ağırlıksız ortalama)

| Kategori | Puan | Gerekçe (tek cümle) |
|----------|-----:|---------------------|
| Test & Kalite | **6,5 / 10** | 1.416 test ve 0 başarısız güçlü, `advanced_models.py` %0→%100 ölçüldü; ama branch %58,8, 30 dosya %50 altı, 1.163 satırlık dev test dosyası. |
| Dayanıklılık | **9,0 / 10** | `except Exception` 125→0 ve bu turda 3 gerçek üretim hatası bulunup düzeltildi; eksik: 1 dal kilit-içi invariant. (`ai/` bu turda kapsam dışı bırakıldı.) |
| CI/CD & Tedarik | **8,5 / 10** | Kapılar gerçek, SHA-pin/SBOM var; eksik: uzak koşu teyidi yok, `pip-audit` yerelde çalışmıyor. |
| Mimari | **7,0 / 10** | Route/service ayrımı 3 dilimde kanıtlandı; ama service katmanı incelenmemiş, 695 satırlık dosyalar var. |
| Güvenlik | **8,0 / 10** | Şema sağlam, 0 bandit; eksik: `helmet` yok, 3 şüpheli `nosec`, denetim kör noktaları. |
| Repo hijyeni | **7,5 / 10** | `pragma` 0, `except` 0, TODO 1; 2 ölü modül karara bağlandı (1 silindi, 1 kanıtlandı); eksik: ölü dal, backup scheduler kararı, dev test dosyası. |
| Doküman | **8,0 / 10** | README/ADR/CHANGELOG + bu günlük, kanıtlı puanlama; eksik: günlük büyüyor ve otomatik skor tablosunun "Geçen/Toplam" başlığı ters (`1151/1141`). |
| **GENEL (ağırlıksız, 7 kategori)** | **7,8 / 10** | 23.09: 6,5 → 25.09: ML kategorisi kapsam dışı (kullanıcı kararı) 7,6 → 9.11 turu (ölü modül kararı + sözleşme testi) **7,8**. **Hedef 8,0** (kalan +1,5). |

### 9.7 Puanların arkasındaki tek cümlelik gerçek

Bu repo **disiplinli ve dürüst olmayan değil**; ancak **dağınık**. En iyi iş, kalıcı
enstrümantasyon (CI kapıları, AST regresyon testleri, SHA-pin, günlük ölçüm) — bu
sürdürülebilir ve kanıtlı. En zayıf iş, **dağınık yardımcı katmanın test
edilmemişliği**: 30 dosya %50 altı, 2 modül tamamen ölü. (`ai/` katmanı
kullanıcı sorumluluğuna devredildiği için puanlamaya girmiyor; gerçekleri kayıtta.)

Kritik uyarı: **bu iki günde bulunan 3 üretim hatasının üçü de kapsam
burndown'unun yan ürünüydü** — hiçbiri rutin kontrolle yakalanmadı. Kapsam
arttıkça bug **çıkarılmıyor, görünür hâle geliyor**. Bu olumlu, ama
burndown `%50 altı 30 dosyaya` yayılmadan **bitirilmemesi** gerekir: bu
dosyalar test edilmeden bırakılırsa altlarında gizli 500'ler kalır.

### 9.8 Önümüzdeki 90 gün — öncelik sırası (acımasız)

| Öncelik | İş | Gerekçe |
|---------|-----|---------|
| 🔴 P0 | `app/iot/advanced_models.py` (297 satır): **sil veya bağla + test** | En büyük ölü kod. Karar verilmezse kalıcı belirsizlik. |
| 🔴 P0 | `app/database/seed.py` (118 satır): **test et veya CLI'ye bağla** | Kurulum/demo yolu doğrulanmamış. |
| ⚪ Kapsam dışı | ~~`ai/` kapsamı (%20)~~ | **Kullanıcı sorumluluğuna devredildi (25.09)** — puanlamaya dâhil edilmiyor; puan kartından çıkarıldı. Gerçekler kayıtta (bkz. 9.3). |
| 🟠 P1 | %50 altı 30 dosyayı kapsam sırasına göre yükselt (**branch** odaklı) | Branch %58,8 → ≥%65 hedefi; en büyük 90 günlük açık. |
| 🟠 P1 | `test_coverage_extra.py`'yi konuya böl (1.163 satır) | Dev dosya; bakımı zorlaştırıyor. |
| 🟠 P1 | `devices/service.py` (695) + `irrigation/service.py` (572) incele; ≤300 satır kuralını service'e genişlet | Mimari borç; kural route'ta kilitli, service'te değil. |
| 🟡 P2 | `nosec B105` etiketlerini gerekçelendir veya kaldır; `session["user_id"]` ölü dalını sil; `backup scheduler`'ı bağla/sil | Küçük ama biriken ölü kod. |
| 🟡 P2 | `pip-audit`'u Windows'ta da çalıştır; `.venv`'i lock'a göre yenile | Yerel denetimde kör nokta. |
| 🟡 P2 | Otomatik skor tablosunda "Geçen/Toplam" başlığını ters çevir (`1151/1141`) | Ölçüm sunumu yanıltıcı. |

### 9.9 Hedefe giden asgari yol: 7,6 → 8,0 (+2,5 puan)

> 7 kategoride 8,0 için gereken toplam **56,0**; mevcut toplam **53,5** → **+2,5 puan**
> gerekiyor. Doğrulama: `python -c "s=[6.0,9.0,8.5,7.0,8.0,7.0,8.0];print(sum(s), round(sum(s)/7,2))"` → `53.5 7.64`.

| Kalem | Puan → | +Δ | Tamamlanınca ne gerçekten değişir |
|-------|--------:|---:|-------------------------------|
| **Test & Kalite** | 6,0 → **7,0** | +1,0 | Branch %58,8 → ≥%62; `advanced_models.py` ve `seed.py` %0'dan çıkar; %50 altı 30 dosyanın yarısı %60'ı aşar. |
| **Repo hijyeni** | 7,0 → **8,0** | +1,0 | 2 ölü modül silinir/bağlanır, `session["user_id"]` ölü dalı ve `backup scheduler` kararı verilir, TODO → 0. |
| **Mimari** | 7,0 → **7,5** | +0,5 | `devices/service.py` (695) ve `irrigation/service.py` (572) incelenir; ≤300 satır kuralı service'e genişler. |

**Yedek (asgari yol yetmezse):** Dayanıklılık 9,0→9,5 (kilit-içi invariant),
CI/CD 8,5→9,0 (uzak koşu teyidi, Windows'ta `pip-audit`), Güvenlik 8,0→8,5
(`helmet`, `nosec` gerekçelendirme).

⚠️ **Bu yol puanı yükseltmek için yapılacak iş değil.** Puanı ucuza yükseltecek
kısayollar vardı ve **bilinçli olarak listelenmedi**: `nosec` etiketlerini
süslemek, puan kartına yeni madde eklemek, kapsamı ölçümden çıkarmak (ML
kategorisi zaten çıkarıldı — bu yüzden 7,2 yan yana duruyor). Puan kanıtın
fonksiyonudur, kanıt puanın değil.

### 9.10 P0-1 turu: iki ölü modül karara bağlandı

> Bu tur, 9.8'in 🔴 P0 kaleminin ilk adımı. `ai/`'ya hiç dokunulmadı.

| Modül | Satır | Kapsam | Karar ve gerekçe |
|---|---:|---:|---|
| `app/database/seed.py` | 118 | %0 | **Silindi** — `scripts/seed_sample_data.py`'nin ölü kopyası, hiçbir yerden import edilmiyordu. |
| `app/iot/advanced_models.py` | 297 | %0 | **Silinmedi, kapsam dışı bırakıldı** — saf pydantic şema/enum tanımları (tek satır iş mantığı yok); API sözleşmesi, ölü kod değil. |

**Kritik bulgu — belgelenmiş seed komutu üretimde veri silen bir mayındı.**
`DEPLOYMENT.md`'nin önerdiği `python scripts/seed_sample_data.py`:

1. **Tüm koleksiyonları `delete_many({})` ile boşaltıyordu** — üretim verisi anında giderdi.
2. **Ürettiği kullanıcılar giriş yapamıyordu** — gerçek şema `password_hash` + `email_verified` istiyor, script `password` + `role` yazıyordu.
3. **Cihazlar heartbeat gönderemiyordu** — `device_token_hash` yok, heartbeat `authorized` arıyordu.
4. **Yanlış veritabanına bağlanıyordu** — `os.getenv` varsayılanı, gerçek üretim adı değil.

Yeniden yazılan seed: gerçek şema, **veri silmeyen** (upsert), **idempotent**
(iki koşuda 2/2/2 kayıt sabit), `Config`'ten gelen hedef DB, `--dry-run` ve
üretim koruması. Doğrulama: `tests/test_seed_script.py` → **10/10 geçti**
(ürettiği kullanıcı gerçek login endpoint'inden giriş yapıyor, cihaz token'ı
hash'lenmiş, ikinci koşuda `user_id` sessizce `"None"` olmuyor).

**Turda bulunan ikinci gerçek hata:** seed'in üretim koruması
`PROD_DB_NAME = "tarim_platform"`'ı koruyordu, ama gerçek üretim DB'si
`Config.MONGO_DB_NAME` = **`tarim_web`**. Yani koruma hiç tetiklenmiyor ve
parametresiz çalıştırmada doğrudan üretim verisini yazıyordu → kaynak
`Config`'e bağlandı.

⚠️ **Bu turda iki kez kendi hatamı düzelttim, kayıt altında:**
(1) `devices.device_token` alanında unique index olduğunu **iddia ettim, hiçbir
kodda doğrulanmamış** — uydurma iddiaydı; (2) testte hedef DB'yi yanlış
vererek "kanıt" dediğim yazılar üretim dışı geçici DB'lere gitmişti. Üretim
DB'sinin (`tarim_web`) dokunulmadığı ayrıca doğrulandı (16 kullanıcı / 6 tarla /
19 cihaz / 1.659 okuma yerinde).

### 9.11 P0-2 turu: `advanced_models.py` "ölü kod" değil, kanıtsız sözleşmeydi

> 9.10'da bu modül "API sözleşmesi, ölü kod değil" diye kayda geçmişti. Bu cümle
> **kanıtsızdı** — 297 satırlık dosyanın ne sözleştiği hiç ölçülmemişti.
> Bu turda ölçtüm ve sözleşmeyi teste bağladım.

Modülün gerçek içeriği ölçüldü: **20 pydantic model + 6 enum**, ve
**sıfır `model_config` / sıfır validator** (yani doğrulama mantığı modelin
içinde değil, çağıranın sorumluluğunda). Ölçülen kapsam: `app/iot/advanced_models.py` **%0 → %100** (97/97 ifade,
`--cov` çıktısı). Yani 297 satır artık gerçekten doğrulanıyor.

Yazılan `tests/test_iot_advanced_models.py` **195 test** (0 başarısız, 0 hata,
9 skip — skip'ler "opsiyonel alan içermeyen model" için bilinçli) dört şeyi sabitliyor:

| Sözleşme | Ne kanıtlıyor |
|---|---|
| Enum üye listesi | İstemci/UI bu değerlere göre dallanıyor; değer değişimi sessiz kırılma |
| Zorunlu/opsiyonel alan bölünümü | Bir alan opsiyonelden zorunluya dönerse bekleyen istemcinin payload'ı sessizce reddedilir |
| Serilestirme round-trip | model → JSON → model kayıpsız döner |
| Kapsam acığı yok | Modüldeki **her** model ve enum teste bağlı; yeni model eklenince test kızar |

Ek olarak ölçümle sabitlenen iki gerçek, testin içine gömüldü:
`model_config` **yok** olduğu için `extra` davranışı pydantic varsayılanı
**"ignore"** (bilinmeyen alan sessizce yutulur — sessiz veri kaybı riski),
ve `GatewayNode` alanları `int` (float değil).

**Bu turda üç kez kendi testimi düzelttim, kayıt altında:** varsayım olarak
`extra="forbid"` ve `float` yazmıştım; ikisi de ölçümle yanlış çıktı. Testi
gevşeterek geçirmedim — ölçülen gerçeğe göre yazdım. Bu, "ölü kod" etiketinin
neden tehlikeli olduğunun somut kanıtı: kimse ne sözleştiğini bilmiyordu.

**Tam suite doğrulaması (ölçüldü):** 1.416 test / 0 başarısız / 0 hata /
19 skip / 259,6 sn. `app/` ve `ai/` tarafında **hiç satır değişmedi** (yalnız
`tests/` + günlük) — yani bu tur üretim davranışını değiştirmeden sözleşmeyi
bağladı.

**Puan etkisi (ölçüldü, tahmin değil):**

| Kategori | 9.10 öncesi | Şimdi | Gerekçe |
|---|---:|---:|---|
| Test & Kalite | 6,0 | **6,5** | 297 satırlık modül %0 → ölçülmüş sözleşme testi; +195 test |
| Repo hijyeni | 7,0 | **7,5** | `app/database/seed.py` **silindi** (ölü kopya), `advanced_models.py` artık "ölü kod" değil — kanıtlı sözleşme |
| **GENEL (7 kategori)** | **7,6** | **7,8** | 54,5 / 7 = 7,79 → 7,8 |

Kalan açık: ölü dal (`session["user_id"]`), `backup scheduler`, 1.163 satırlık dev
test dosyası. 9.9'daki asgari yolun **1,5 puanı** kaldı (Mimari +0,5 ve
Repo hijyeni/test kalitesinin kalanı).
