# 📊 ŞİRKET VERİ DEFTERİ — Yalnız Yazılım, Saat Saat Kanıt

> **Dosya adı notu:** Türkçe `ş` yerine ASCII `sirket_veri.md` kullanıldı (git/CI/araç uyumu;
> GUNLUK_KONTROL.md ile aynı kural).
>
> **Amaç:** Bu defter yalnızca **bu depodaki yazılımın** sayısal hafızasıdır. Her yapımdan
> (commit, test koşturması, ölçüm, denetim) sonra **saat damgalı** veri buraya yazılır.
> **GUNLUK_KONTROL.md ile paralel** gider: GUNLUK = "ne yaptım, ne buldum" (anlatı),
> BURASI = "hangi sayı, hangi saatte, hangi kanıtla" (kantitatif seri).
>
> **Kapsam sınırı (çok önemli):** Yalnız **repo içi veri** — test, kapsam, kapılar, statik
> analiz, bağımlılık, doküman, commit. Üretim/kullanıcı/finans/SLA verisi **yoktur** ve bu
> dosyaya **asla yazılmaz** (o veriler henüz mevcut değil; uydurulan metrik = yalan metrik ihlali).
>
> **Denetim kaydı:** Bölüm 9'daki resmî bağımsız puan **8,6** (03.10.2026). Günlük puanlar
> (quality_score.py) bunun sinyalidir, yerine geçmez.

---

## 🔔 BÖLÜM 0 — HER OTURUMDA OKUNACAK ZORUNLU HATIRLATICILAR

> **Tarih unutuluyor — bu blok her seferinde okunacak ve uygulanacak.**

1. **ÖNCE TARİH + SAAT AL:** `Get-Date -Format 'yyyy-MM-dd HH:mm'` — pano satırlarını ve
   olay günlüğünü **panodaki gerçek saatle** yaz; tahmin etme, dününkü tarihi kopyalama.
2. **HER YAPIMDAN SONRA VERİ YAZ:** commit → Bölüm 6 şablonunu doldur → Bölüm 3 (seri) ve
   Bölüm 4 (saat satırı) → kanıt numarasını Bölüm 5'e işle. **Veri girişi olmadan gün bitmez.**
3. **GÜN SONU (GUNLUK ile paralel):** GUNLUK Bölüm 1.6 checklist'i + bu dosyada
   Bölüm 3'ün bugünün satırı **tam dolu** olacak. GUNLUK'a yazdığın gün sonu puanını
   Bölüm 3'teki "Günlük puan" sütununa **aynı rakamla** işle — iki dosya çelişemez.
4. **HER GÜN tam değerlendirme raporu:** GUNLUK Bölüm 1.1–1.6 (CI, format, güvenlik, secret,
   denetim dersleri, kayıt) + bu dosyada **Yatırım Hazırlık Skoru**'nu (Bölüm 6) etkileyen
   kalemleri taze kanıtla yeniden ölç. Aylık resmî puana (Bölüm 9 GUNLUK) **dokunulmaz**.
5. **Eski satırlar silinmez/düzeltilmez**; yanlış veri varsa altına `~ düzeltme` satırı
   atılır (GUNLUK kuralı ile aynı dürüstlük).
6. **Kanıtsız kayıt yoktur:** her sayı, Bölüm 5'te numaralı bir kanıt dosyasına bağlıdır.

---

## 1️⃣ BÖLÜM 1 — HEDEF: YATIRIM SEVİYESİNİN ÜSTÜ

### 1.1 Araştırılan kaynaklar (05.10.2026, web)

| # | Kaynak | Tarih | Ne alındı |
|---|---|---|---|
| K1 | SeedForge — *Technical Due Diligence for Startups: What Investors Check in 2026* | 16.06.2026 | Yatırımcının teknik due diligence'da baktığı **7 kalem**: (1) mimari & ölçeklenebilirlik, (2) kod kalitesi & test kapsamı, (3) güvenlik duruşu, (4) OSS bağımlılık & lisansları, (5) IP sahipliği, (6) anahtar-kişi riski, (7) AI üreten kod payı |
| K2 | ScaledByDesign — *Technical Due Diligence Checklist for Series A* | 24.01.2026 | **4 sütun** (mimari, süreç&ekip, güvenlik&uyum, teknik borç) + **eşik metrikleri**: test kapsamı iyi >%60 / tehlikeli <%30; deploy sıklığı günlük+; değişiklik başarısızlığı <%15; MTTR <1s; code review <4s. "Anlaşmayı öldürenler": kod inceleme yok, tek nokta insan, monitoring yok, gizli borç |

### 1.2 Yatırım seviyesi (BAR) vs. AŞMA HEDEFİ — yalnız repo ölçümüyle

| TDD kalemı (K1) | Yatırım seviyesi BAR'ı (repo ölçülebilir) | **Hedef: bar'ın ÜSTÜ** | 05.10.2026 durumu |
|---|---|---|---|
| 1. Mimari & ölçeklenebilirlik | Mimari doküman + darboğaz/tek-nokta kaydı | `ARCHITECTURE.md` (1 sayfa, güncel) + 10x planı | 🔴 **ALT** — ARCHITECTURE.md yok (dağınık not GUNLUK'ta) |
| 2. Kod kalitesi & test kapsamı | Branch ≥%60 (K2), statik kapılar temiz | Branch **≥%80**, sahte test 0 | 🟢 **ÜSTÜ** — branch %76,3 ✅ ama hedef %80'e açık |
| 3. Güvenlik duruşu | CVE 0, secret 0, yetki/oturum testleri | + yedek geri alma **prova testi** kanıtı | 🟢 **ÜSTÜ (koşullu)** — bandit 0, OSV 0 CVE; geri-alım provası kanıtsız |
| 4. OSS bağımlılık & lisans | Lock + tarama + **lisans envanteri** | Lisans taraması kapalı kapı olsun | 🟡 **KOŞULLU** — hash'li lock + 0 CVE var; lisans taraması YOK |
| 5. IP sahipliği | LICENSE + katkıcı atamaları | MIT + tek-kişilik atama belgesi | 🟢 **ÜSTÜ** — `LICENSE` (MIT, 2026) + `CONTRIBUTING.md` var |
| 6. Anahtar-kişi riski | Runbook + ikinci göz prosedürü | Devir/runbook kanıtlı | 🔴 **ALT** — bus factor = 1; ikinci göz yok (yapısal) |
| 7. AI üreten kod payı | Pay bilgisi + inceleme kaydı | Şeffaf defter (bu dosya + GUNLUK) | 🟢 **ÜSTÜ** — GUNLUK'ta şeffaf; pay yüzdesi bilinmiyor (açık madde) |
| K2-2. Süreç (deploy/inceleme) | Deploy günlük+, review <4s | CI her push'ta + **PR/inceleme kuralı** | 🟡 **KOŞULLU** — CI var; code review YOK (tek kişi) |
| K2-4. Teknik borç | Borç **kaydı** açık (gizli borç = anlaşma katili) | Kayıtlı + planlı tüm borçlar | 🟢 **ÜSTÜ** — Bölüm 8 registri açık tutuluyor |

### 1.3 Tek cümlelik hedef

> **HEDEF: Yatırım Hazırlık Skoru ≥ 90/100** (Bölüm 6 formülü) — yani bir yatırımcının
> teknik due diligence'ına **hazırlıksız** girildiğinde bile çıkabilecek **en az 7/9 kalemin
> bar'ın üstünde**, kalan kırmızıların **kayıtlı ve planlı** olması. Bugünkü durum: **84/100**
> (Bölüm 6). "Yatırım seviyesi" = 75 (geçme sınırı), "üstünde görme" = ≥90.

---

## 2️⃣ BÖLÜM 2 — ANA PANO (son ölçüm; her tazelemede saat damgası güncellenir)

**Pano tazelenme:** 2026-10-05 23:35 · Kayıt: 9.96 suite koşusu (e2e+security dahil) · Kaynak: Bölüm 5 kanıtları

| KPI | Son değer | Ölçüm saat/tarihi | Kanıt |
|---|---|---|---|
| Test (toplanan/başarısız/hata/skip) | **2101 / 0 / 0 / 17** | 2026-10-05 23:30 | #1 |
| Kapsam — satır (statement) | **%87,7** (8996/10256) | 2026-10-05 23:30 | #2 |
| Kapsam — branch | **%76,4** (1895/2480) | 2026-10-05 23:30 | #2 |
| Kapsam — kombine (ağırlıklı) | **%85,5** (10891/12736) | 2026-10-05 23:30 | #2 |
| mypy (`app`) | **0 hata / 129 dosya** | 2026-10-05 22:46 | #6 |
| bandit (`app`) | **0 bulgu** | 2026-10-05 22:48 | #7 |
| black / isort / flake8 (E9,F63,F7,F82) | **0 hata** (259 dosya) | 2026-10-05 ~21:10 | #8 |
| Bağımlılık CVE (OSV, 185 paket) | **0 CVE** | 2026-10-05 ~21:15 | #9 |
| Sahte test (`assert_quality` baseline) | **0** (geçti, exit 0) | 2026-10-05 ~21:20 | #10 |
| Karanlık tema audit (24 sayfa) | **0 açık yüzey / 0 düşük kontrast** | 2026-10-05 ~21:00 | #11 |
| TODO/FIXME (app+ai+frontend+tests) | **1** | 2026-10-05 22:46 | #12 |
| Git track dosya | **419** | 2026-10-05 22:46 | #13 |
| En routes.py (büyükten) | iot **14,9 KB** · users 14,1 · farms 13,9 | 2026-10-05 22:46 | #14 |
| Doküman varlığı | LICENSE ✅ (MIT) · CONTRIBUTING ✅ · **API.md ❌ · ARCHITECTURE.md ❌** | 2026-10-05 22:49 | #15 |
| **Günlük puan** (quality_score) | **9,4/10** — Güv 10 · Test 10 · CI/CD 10 · Mimari 9 · Day 8 · Dok 10 · Tedarik 10 · Hij 6 | 2026-10-05 (GUNLUK satırı) | #16 |
| **Resmî bağımsız denetim** (Bölüm 9 GUNLUK) | **8,6/10** (hedef 8,0 ✅) | 2026-10-03 | #17 |
| **Yatırım Hazırlık Skoru** (Bölüm 6) | **84/100** (bar 75 ✓, hedef ≥90 → kalan 6) | 2026-10-05 23:46 | hesap §6.1 |
| HEAD commit | `a130d0d` | 2026-10-05 23:33 | #18 |

---

## 3️⃣ BÖLÜM 3 — GÜNLÜK VERİ SERİSİ (günü gününe; her gün 1 satır, en yeni üstte)

> **Kural:** Satır GUNLUK'taki gün sonu satırıyla **aynı sayıları** taşımalı. Test/Kapsam =
> o günün son tam suite koşusu; Kapılar = aynı günün black/isort/flake8/bandit/OSV sonuçları.

| Tarih | Saat | Commit (HEAD) | Test (top/ başarısız) | Satır % | Branch % | Kapılar (hepsi 0 hata ise ✅) | Günlük puan | YH Skoru | Kısa not |
|---|---|---|---|---:|---:|---|---:|---:|---|
| 2026-10-05 | 23:46 | `a130d0d` | 2101/0 | 87,7 | 76,4 | ✅ mypy·bandit·black·isort·flake8·OSV·assert_quality | 9,4 | 84 | 9.93–9.96 kapatıldı; canlı e2e 7/7 + security 20/20 → B 90; 23:41'deki 83 düzeltildi; resmî 8,6 (03.10) |

<!-- DAILY_SIRKET_VERI_START -->
| Tarih | Saat | Commit (HEAD) | Test (top/ başarısız) | Satır % | Branch % | Kapılar (hepsi 0 hata ise ✅) | Günlük puan | YH Skoru | Kısa not |
|---|---|---|---|---:|---:|---|---:|---:|---|
| 2026-10-05 | 23:46 | `a130d0d` | 2101/0 | 87,7 | 76,4 | ✅ | 9,4 | 84 | 9.96 suite; canlı e2e 7/7 (8090) + security 20/20 → B 90, YH 84 |
<!-- DAILY_SIRKET_VERI_END -->

*(Yukarıdaki iki tablo bilinçli: ilk = okunur özet, marker içi = otomatik/güncellenen seri.
Her yeni gün marker'ın içine **en yeni satır yukarıda** gelecek şekilde eklenir.)*

---

## 4️⃣ BÖLÜM 4 — SAAT SAAT OLAY GÜNLÜĞÜ (her yapımdan sonra 1 satır, kronolojik)

> **Şablon:** `HH:MM | commit/etkinlik | ne yapıldı | ne ölçüldü | sonuç | kanıt #no`
> Gün başında `Get-Date` ile saati al; commit saatleri `git log --date=format:'%H:%M'` ile doğrula.

### 2026-10-05 (Pazartesi) — dosya kurulum günü

| Saat | Commit/etkinlik | Ne yapıldı | Ne ölçüldü | Sonuç | Kanıt |
|---|---|---|---|---|---|
| 15:03 | `ee07ff2` | günlük kanıt skoru güncelleme | quality_score | puan satırı GUNLUK'a düştü | #16 |
| 16:16 | `7e0a0dc` | min CSS varlığını tazele (CI kırmızı düzeltmesi) | test_minify_css | yeşil | #1 |
| 18:23 | `fcea908` | **9.92** giriş ekranı yeşil tema hatası (6 jeton miras birliği) | CSS audit | karanlık 0/0 | #11 |
| ~21:05 | (koşu) | tam suite (JUnit+coverage) | 2094 test, %87,7/%76,3 | 0 başarısız | #1 #2 |
| ~21:10–21:20 | (koşular) | black/isort/flake8, OSV 185 paket, assert_quality | kapılar | hepsi ✅ | #8 #9 #10 |
| 21:26 | `73ba11a` | **9.93** SW: statik CSS/JS network-first | `test_sw_css_js_network_first` | geçti | #1 |
| 21:26 | `ce8c019` | **9.94** brand-mark rozet ölçüsü (2 kapı) | 2 kapı + live ölçüm 205×32 | geçti | #1 |
| 21:26 | `0dc1e89` | CHANGELOG 2 madde + .gitignore daily artefaktları | — | — | #19 |
| 21:44 | `4fbd732` | gün sonu puanı 9,4 + tarih/rapor hatırlatıcıları | quality_score satırı | GUNLUK'a işlendi | #16 |
| 22:04 | `2614ed7` | **9.95** acımasız şirket denetimi + README yalan metriği düzeltmesi | denetim | — | #17 |
| 22:45–22:50 | (kurulum) | **bu dosya** kuruldu: hedef araştırması + pano + seriler | kanıt paketi tazelendi | YH = 82 | #1–#19 |
| 22:56 | (devam) | Bölüm 6–8 eklendi: YH formülü (82,25→82) + hedef/30-gün planı + defter günlüğü | pano/Bölüm 0 referansları Bölüm 6'ya çevrildi | ✓ | #1–#19 |
| 23:30 | (koşu) | tam suite — **9.96** sonrası ilk koşu (e2e+security toplanıyor) | 2101 test / 0 başarısız / 17 skip, %87,7 / %76,4 | yeşil | #1 #2 |
| 23:33 | `a130d0d` | **9.96** commit: pytest.ini ignore'ları + register uç düzeltmesi + CHANGELOG | black/isort/flake8 (`test_e2e.py`) 0 | geçti | #19 |
| 23:35 | (kayıt) | bu defter tazelendi: B 70→85, YH 82→84, pano/seri/kanıt güncellendi | Bölüm 6.1 yeniden hesap | 83,75→84 | #1–#19 |
| 23:41 | (kayıt hatası) | pano/seri YH **83**'e çekildi (yanlış hesap: −20 koşu dışı maddesi 80 sanıldı, oysa 90 eder) | §6.1 B | hatalı → 23:46'da düzeltildi | #19 |
| 23:45 | (koşu) | canlı e2e koşturuldu (`E2E_BASE_URL=127.0.0.1:8090`) + security JUnit kontrolü | `pytest tests/test_e2e.py -m e2e` | **e2e 7/7 + security 20/20 yeşil** | #1 #20 |
| 23:46 | (hizalama) | B 90'a kanıtlandı, YH **84** (84,25→84); Bölüm 6.1/7, pano, iki seri, kanıt #20 tek sayıya hizalandı | §6.1 yeniden hesap | 84 ✓ (kalan 6 puan) | #1–#20 |

### 2026-10-06 (Salı)
| HH:MM | <commit> | <ne yapıldı> | <ne ölçüldü> | <sonuç> | #<no> |
|---|---|---|---|---|---|
| 00:28 | (10-05 kapanışı) | §6.1 T gerekçesi branch 76,4'e düzeltildi; kanıt **#20** enventere işlendi; #1/#2/#18 tazelendi | §5–§6 tutarlılık taraması | tek sayı 84 ✓ | #1 #2 #18 #20 |

### ŞABLON (yarın ve sonraki günler için — kopyala-doldur)

```
### YYYY-AA-GG (Gün)
| HH:MM | <commit> | <ne yapıldı> | <ne ölçüldü> | <sonuç> | #<no> |
```

---

## 5️⃣ BÖLÜM 5 — KANIT ENVENTERİ (her numara = okunabilir dosya/çıktı; kanıtsız kayıt geçersiz)

| # | Kanıt | Ne ispatlar | Tarih/son koşu | Yer |
|---|---|---|---|---|
| 1 | `daily-junit.xml` | 2101/0/0/17 test sonucu (9.96 ile e2e+security toplanıyor) | 2026-10-05 23:30 | proje kökü (gitignore'lu) |
| 2 | `daily-coverage.json` | %87,7 satır / %76,4 branch / %85,5 kombine | 2026-10-05 23:30 | proje kökü (gitignore'lu) |
| 3 | `daily.log` / `daily.done` | koşunun çıplak çıktısı + bitiş kanıtı | 2026-10-05 | proje kökü (gitignore'lu) |
| 6 | mypy çıktısı | "no issues found in 129 source files" | 2026-10-05 22:46 | oturum kaydı |
| 7 | bandit çıktısı | "No issues identified" | 2026-10-05 22:48 | oturum kaydı |
| 8 | CI/format çıktıları (oturum kaydı) | black 259 dosya 0, isort 0, flake8 0 | 2026-10-05 | oturum kaydı |
| 9 | OSV querybatch çıktısı | 185 paket / 0 CVE (pip-audit karşılığı) | 2026-10-05 | oturum kaydı |
| 10 | `assert_quality` çıkış kodu 0 | 0 doğrulamasız test | 2026-10-05 | `.test-quality-baseline.json` |
| 11 | `scripts/dark_mode_audit.py` çıktısı | 24 sayfa 0/0 | 2026-10-05 | script |
| 12 | `git grep TODO\|FIXME` = 1 | teknik borç sinyali düşük | 2026-10-05 22:46 | git |
| 13 | `git ls-files \| Measure` = 419 | repo büyüklüğü | 2026-10-05 22:46 | git |
| 14 | `Get-ChildItem routes.py` | en büyük routes.py 14,9 KB | 2026-10-05 22:46 | fs |
| 15 | `Test-Path LICENSE/CONTRIBUTING/API/ARCHITECTURE` | IP ✅, API.md ❌, ARCH ❌ | 2026-10-05 22:49 | fs |
| 16 | GUNLUK Bölüm 8 skor satırı `2026-10-05` | günlük 9,4 + tüm kategori kırılımı | 2026-10-05 | GUNLUK_KONTROL.md |
| 17 | GUNLUK Bölüm 9 (9.95) + Bölüm 7 tablosu | resmî 8,6 (03.10) | 2026-10-03 | GUNLUK_KONTROL.md |
| 18 | `git log` HEAD `a130d0d` | günün son kod durumu | 2026-10-05 23:33 | git |
| 19 | `git show --stat` / CHANGELOG | commit kapsamı | 2026-10-05 | git, CHANGELOG.md |
| 20 | `pytest tests/test_e2e.py -m e2e` canlı (8090) + `daily-junit.xml` security testcase'leri | e2e **7/7**, security **20/20** → B kalem kapısı yeşil | 2026-10-05 23:45 | oturum kaydı + JUnit |

> **Not:** #4–#5 eski (silinen geçici çıktılar). Geçici kanıtlar (`_*.py`, ekran görüntüleri)
> commit'lenmez; kalıcı olan sayısal özetlerdir. Yeni kanıt = yeni satır + taze tarih.

---

## 6️⃣ BÖLÜM 6 — YATIRIM HAZIRLIK SKORU (YH) — FORMÜL VE BUGÜNKÜ HESAP

> YH bu dosyanın **kendi iç sinyalidir** (0–100): ağırlıklar teknik due-diligence
> kalemlerinden (Bölüm 1.1 — K1/K2) türetildi; her puan Bölüm 5'teki kanıtlarla beslenir.
> GUNLUK'taki resmî 8,6 ve günlük quality_score 9,4 **bu skorun yerine geçmez** — üç
> puan bağımsız ölçülür, çelişirse biri düzeltilmez, ikisi de kayıtta kalır.

### 6.1 Ağırlıklar ve bugünkü puanlar (2026-10-05 23:46)

| # | Kalem | Ağırlık | Kaynak | Puan | Gerekçe (kanıt) |
|---|---|---:|---|---:|---|
| T | Test & kapsam | 0,25 | K-cov | 92 | satır %87,7 (hedef 90), branch %76,4 (hedef 80); <%50 kapsam dosyası 9 adet (−8) |
| S | Statik kapılar & tip | 0,15 | K-lint/K-type/K-assert | 100 | mypy 0/129, black/isort/flake8 0, assert_quality 0 |
| G | Güvenlik duruşu | 0,15 | K-sec/K-audit | 90 | bandit 0, OSV 0 CVE (185 paket), secret 0; yedek geri alma provası yok (−10) |
| M | Mimari & ölçeklenebilirlik | 0,15 | K-git/fs | 55 | ARCHITECTURE.md yok, `create_app` 410 satır, en routes 14,9 KB, tek-process (scheduler+socket) |
| D | Dokümantasyon & sürümleme | 0,10 | fs/README | 60 | README ✅ CONTRIBUTING ✅ LICENSE ✅; **API.md ❌ ARCHITECTURE.md ❌** |
| Z | Bağımlılık & tedarik | 0,10 | lock/OSV | 95 | hash'li lock, pin'li action, 0 CVE; lock-linux ↔ yerel-venv çelişkisi (−5) |
| B | Teknik borç & süreç | 0,10 | git/pytest.ini | 90 | TODO 1, pragma 0, except Exception 0; e2e+security **kapıda ve yeşil** (security 20/20, canlı e2e 7/7 — kanıt #20); uzak CI kanıtsız (−10) |

**YH = 0,25·92 + 0,15·100 + 0,15·90 + 0,15·55 + 0,10·60 + 0,10·95 + 0,10·90 = 84,25 → 84/100**

- **Bar (şartlı due-diligence, 75): BUGÜN AŞILDI ✓**
- **Hedef (yatırım seviyesi üstü, ≥ 90): KALAN 6 puan**

### 6.2 Puan güncelleme kuralı
Ölçülebilir her değişimde (`daily-coverage.json` tazelendi, kapı koşusu, yeni doküman,
yeni test) ilgili kalem yeniden hesaplanır; Bölüm 3 seri tablosundaki YH sütunu ve
Bölüm 2 panosu aynı sayıya güncellenir. Eski satır asla silinmez (Bölüm 0.5 kuralı).

---

## 7️⃣ BÖLÜM 7 — HEDEFE KALAN MESAFE (YH 84 → ≥90) VE 30 GÜNLÜK PLAN

### 7.1 Kapanabilir kalemler (potansiyel puan)

| Kapatılacak eksik | Kalem | Etki | Açıklama |
|---|---|---:|---|
| ARCHITECTURE.md + `create_app` parçalama + `iot/routes` bölme | M 55→85 | +4,5 | Bölüm 6.1-M gerekçesinin tamamı |
| `API.md` (dış entegratör için sözleşme) | D 60→90 | +3,0 | doküman omurgasının yarısı |
| ✅ `tests/security` + `test_e2e.py` kapıda + canlı yeşil — **KAPANDI (2026-10-05)**: security 20/20, e2e 7/7 @8090; yalnız uzak CI kanıtı kaldı | B 70→90 | +2,0 | K2 "anlaşmayı öldüren" listesi kapandı (kanıt #20) |
| Yedek geri alma prova testi | G 90→100 | +1,5 | tek eksiği kapatır |
| <%50 kapsam dosyaları 9→0 (kritik adalar: OTA, push…) | T 92→98 | +1,5 | en düşük kapsamlı ada |
| **Toplam potansiyel** | | **+10,5** | **YH 94,7 (baz 84 + kalan; tavan 100)** |

**Asgari yol (2 madde = +7,5 → YH 91,7 ≥ 90 ✓):** M + D — sırasıyla hafta 2, hafta 2-3. (B 2026-10-05'te kapandı.)

### 7.2 30 günlük gün gün plan (her satır kanıtla kapanır)

| Gün aralığı | İş | Kapanan kriter | Beklenen YH |
|---|---|---|---:|
| 1–7 | `tests/security` + `tests/test_e2e.py` varsayılan koşuya al; uzak CI'ın gerçek yeşil kanıtı; yedek geri alma prova testi | B↑ G↑ | ~87,5 |
| 8–14 | `API.md` + `ARCHITECTURE.md` yaz, README'den bağla | D↑ M↑ | ~91,0 |
| 15–21 | `create_app` ≤ 300 satıra parçala; `iot/routes.py` böl | M↑ | ~94,7 |
| 22–30 | <%50 kritik adaları kapat; son tam ölçüm + Bölüm 3.1 **seviye 5 kriterleri ✓** kontrolü | T↑ | 94,7 |

> **Sapma kuralı:** her oturum kapanışında (Bölüm 0.4) bu tablo gözden geçirilir.
> Bir madde gecikirse altına `~ gecikme (tarih): sebep` satırı eklenir; tarihler
> **silinmez/değiştirilmez**. Plan, Bölüm 1.2'deki seviye 5 kriterleriyle kilitlididir.
>
> ~ **(2026-10-05):** "Gün 1–7" maddesinin **B↑ yarısı erkenden kapandı**
> (e2e+security kapıda + canlı yeşil, kanıt #20); G↑ (yedek geri alma provası) duruyor.
> Uzak CI kanıtı da B'de ayrı −10 olarak kaldı.

---

## 8️⃣ BÖLÜM 8 — DEFTERİN KENDİ DEĞİŞİM GÜNLÜĞÜ

| Tarih/saat | Değişiklik | Not |
|---|---|---|
| 2026-10-05 22:50 | Dosya kuruldu (Bölüm 0–5 + pano + seri + kanıt enventeri) | kurulum |
| 2026-10-05 22:56 | Bölüm 6–8 tamamlandı: YH formülü 82 doğrulandı, hedef/30-gün planı, bu günlük; pano/Bölüm 0 referansları Bölüm 6'ya çevrildi | devam |
| 2026-10-05 23:35 | 9.96 sonrası tazeleme: pano/seri YH 82→84 (ilk hesap, B 70→85) | sonradan düzeltildi (23:41) |
| 2026-10-05 23:46 | Hizalama: B 90 kanıtlandı (e2e 7/7 + security 20/20), YH 84 tek sayı oldu; §6.1, Bölüm 7, pano, iki seri | kanıt #20 |
| 2026-10-06 00:28 | 10-05 oturumu kapanışı: §6.1 T gerekçesi branch 76,4'e düzeltildi, kanıt #20 enventere işlendi, #1/#2/#18 tazelendi | saat buradan itibaren 10-06 |
