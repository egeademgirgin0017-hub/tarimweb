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
python -m black --check app ai tests scripts wsgi.py run_server.py
python -m isort --check-only app ai tests scripts wsgi.py run_server.py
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
- [ ] Test sayısı ≥ önceki ay (baz: **1.092** toplanan / 1.082 geçer); yeni özellik = yeni test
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
| P0-5 | Coverage dürüstleştirme: branch ölçümü | 🟡 YARIM | Yerel ölçüldü: satır **%71,9** / branch **%54,7**, 0 başarısız test. CI’ya **non-blocking** branch raporu eklenecek (blocking yapılırsa kombine oran ~%68 < 70 → CI kırılır; eşik(branch’li) hesaba katılmadan korunur) |
| P0-6 | README rakam/ölü link dürüstlüğü | ✅ YAPILDI | 9 ölü/yanlış referans + metrik bloğu düzeltildi (1.092 test, %71,9/%54,7) |
| P1-1 | JWT ×3 implementasyonu → tek modül | 🔴 AÇIK | `core/security.py` + `authentication/routes.py::_make_token` + `core/auth.py::verify_token`; `jti`/revocation tek yerde toplanacak |
| P1-2 | README metrik yalanları (943 / %73,5) | ✅ KAPANDI | P0-6 ile |
| P1-3 | black/isort CI’da yok | ✅ KAPANDI | P0-3 ile |
| P1-4 | 4 Dockerfile + 3 entry-point | 🔴 AÇIK | Hedef: 2 Dockerfile (dev/prod), 1 entry (`wsgi.py`) |
| P1-5 | Dev dosyaları (devices/routes.py 29KB vb.) | 🔴 AÇIK | route ≤300 satır; iş mantığı servis katmanına |
| P1-6 | Deploy’da smoke test + rollback yok | 🔴 AÇIK | staging job’a eklenecek |
| P2 | Aksiyon SHA-pin, SBOM, `[project]` metadata, CHANGELOG, ADR doldurma | 🔴 AÇIK | 90 günlük dilim |

---

## 6️⃣ YANMA (BURNDOWN) TAKİBİ — haftalık güncelle

| Metrik | Baz (2026-09-23) | 30 gün | 60 gün | 90 gün | Şu an |
|--------|------------------|--------|--------|--------|-------|
| `except Exception` (app+ai) | **125** | ≤110 | ≤90 | **≤60** | 125 |
| `pragma: no cover` | **22** | ≤20 | ≤15 | ≤10 | 22 |
| Satır coverage (`app`+`ai`) | **%71,9** | ≥%72 | ≥%74 | ≥%75 | %71,9 |
| Branch coverage | **%54,7** | ≥%57 | ≥%61 | ≥%65 | %54,7 |
| Test sayısı (toplanan) | **1.092** | ≥1.100 | ≥1.120 | ≥1.160 | 1.092 |
| CI `cov-fail-under` | 70 | 70 | 71 | 72 | 70 |
| En büyük route dosyası | **29 KB** | ≤29 | ≤25 | **≤18** | 29 KB |
| Dockerfile adedi | **4** | 4 | **2** | 2 | 4 |
| README’de eski/ölü rakam | hedef **0** | 0 | 0 | 0 | ✅ 0 (23.09) |

---

## 7️⃣ PUAN KARTI (aylık yeniden puanla; kanıtsız puan yazılmaz)

| Kategori | 2026-09-23 | Hedef (90 gün) | Kanıt şartı |
|----------|-----------|----------------|-------------|
| Güvenlik | 6,5 | ≥7,5 | P0-1/2 kapanış + auth’daki broad except’ler %100 + JWT tek modül |
| Test & Kalite | 6,0 | ≥7,5 | branch ≥%65 + coverage-padding testleri davranış testine döndü |
| CI/CD | 8,5 | ≥9,0 | format gate ✅ + deploy smoke/rollback (P1-6) |
| Mimari | 6,0 | ≥7,0 | route dosyaları bölündü; entry/Dockerfile birleşti (P1-4/5) |
| Dayanıklılık | 5,5 | ≥7,0 | broad except ≤60 + domain istisnaları |
| Doküman | 5,0 | ≥8,0 | rakamlar güncel/ölçümlü, 0 ölü link (23.09’da kapatıldı → şimdi ≥6,5 kanıtı: bu dosya) |
| Tedarik zinciri | 8,5 | ≥9,0 | SBOM + aksiyon SHA-pin (P2) |
| Repo hijyeni | 4,5 | ≥7,0 | P0-1/2/4 ✅ + CHANGELOG (kalan) |
| **GENEL** | **6,5** | **≥7,5** | ağırlıklı ortalama; kaynak: 23.09.2026 bağımsız denetim |

> Not: 23.09.2026 tarihli `EVALUATION_REPORT.md` içindeki 8–8,5 puanlar **geçersizdir**
> (kendi kendine değerlendirme, bu denetimle çelişiyor). Resmi puan = bu tablo.

---

## 8️⃣ GÜNLÜK KAYIT ŞABLONU + GEÇMİŞ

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
- Yarın: P0-5 (CI’ya non-blocking branch raporu) + P1-1 (JWT tekelleştirme) başlangıcı.