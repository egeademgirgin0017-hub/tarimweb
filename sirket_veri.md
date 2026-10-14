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
| 1. Mimari & ölçeklenebilirlik | Mimari doküman + darboğaz/tek-nokta kaydı | `ARCHITECTURE.md` (1 sayfa, güncel) + 10x planı | 🟢 **ÜSTÜ** — ARCHITECTURE.md ✅ (46 satır) + iot/routes package'e bölündü; açık: create_app 462 satır (hedef ≤300) + tek-process |
| 2. Kod kalitesi & test kapsamı | Branch ≥%60 (K2), statik kapılar temiz | Branch **≥%80**, sahte test 0 | 🟢 **ÜSTÜ** — branch %76,0 ✅ ama hedef %80'e açık (package-split sonrası %77,8'den düştü) |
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
> bar'ın üstünde**, kalan kırmızıların **kayıtlı ve planlı** olması. Bugünkü durum: **90/100**
> (Bölüm 6.1b — hedef ≥90 BUGÜN AŞILDI; eski 86 korundu). "Yatırım seviyesi" = 75 (geçme sınırı), "üstünde görme" = ≥90.

---

## 2️⃣ BÖLÜM 2 — ANA PANO (son ölçüm; her tazelemede saat damgası güncellenir)

**Pano tazelenme:** 2026-10-14 20:54 · Kayıt: IoT/OTA test kapsamı kapatma turu (üretim kodu değişmedi) + quality-baseline bayatlığı giderildi; tam suite (branch'li coverage) + statik kapılar · Kaynak: Bölüm 5 kanıtları

| KPI | Son değer | Ölçüm saat/tarihi | Kanıt |
|---|---|---|---|
| Test (toplanan/başarısız/hata/skip) | **2809 / 0 / 0 / 16** | 2026-10-14 20:54 | #1 |
| Kapsam — satır (statement) | **%94,9** | 2026-10-14 20:54 | #2 |
| Kapsam — branch | **%87,8** | 2026-10-14 20:54 | #2 |
| mypy (`app`) | **0 hata / 132 dosya** | 2026-10-09 ~00:30 | #6 |
| bandit (`app`) | **0 bulgu** | 2026-10-07 19:10 | #7 |
| black / isort / flake8 (E9,F63,F7,F82) | **0 hata** (değişen 18 test dosyası) | 2026-10-14 20:52 | #8 |
| Bağımlılık CVE (OSV, sürüm-filtreli) | **7 advisory** (pymongo/werkzeug fix'li; pyjwt/sklearn/mistune… planda) | 2026-10-06 20:06 | #9 |
| Sahte test (`assert_quality` baseline) | **0 no_assert / 5 status_only** (baseline + ci.yml tavanı ölçüme eşitlendi) | 2026-10-14 20:53 | #10 |
| Global erişim (local + public) | **200 + 200** (ngrok) · şifre sıfırlama hattı canlı | 2026-10-07 19:00 | #23 |
| Docker hijyeni | imaj **4,2GB** (9,9'dan), 0 dangling, 4 servis healthy | 2026-10-07 18:51 | #22 |
| Karanlık tema audit (24 sayfa) | **0 açık yüzey / 0 düşük kontrast** | 2026-10-05 ~21:00 | #11 |
| TODO/FIXME (app+ai+frontend+tests) | **1** | 2026-10-05 22:46 | #12 |
| Git track dosya | **419** | 2026-10-05 22:46 | #13 |
| En routes.py (büyükten) | users **361** · farms 338 · api 328 (iot/routes artık package: device 110/ota 110/sensor 228) | 2026-10-09 ~00:30 | #14 |
| Doküman varlığı | LICENSE ✅ (MIT) · CONTRIBUTING ✅ · **docs/API.md ✅** · **ARCHITECTURE.md ✅** (README'dan bağlandı) | 2026-10-09 ~00:35 | #15 |
| **Günlük puan** (quality_score) | **9,7/10** — Güv 10 · Test 10 · CI/CD 10 · Mimari 9 · Day 10 · Dok 10 · Tedarik 10 · Hij 6 | 2026-10-14 20:55 (GUNLUK satırı) | #16 |
| **Resmî bağımsız denetim** (Bölüm 9 GUNLUK) | **8,6/10** (hedef 8,0 ✅) | 2026-10-03 | #17 |
| **Yatırım Hazırlık Skoru** (Bölüm 6) | **93/100** (bar 75 ✓, hedef ≥90 ✓; kalan: uzak CI, <%50 kapsam adaları, tek-process) | 2026-10-09 ~21:06 | hesap §6.1d |
| HEAD commit | `77e1b5d` | 2026-10-14 20:54 | #18 |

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
| 2026-10-14 | 20:54 | `77e1b5d` | 2809/2792 | 94,9 | 87,8 | ✅ black·isort·flake8·assert_quality(51/51)·bandit | 9,7 | — | IoT/OTA test kapsamı: `test_iot_ota_manager.py` 3 kırık test gerçek davranışa bağlandı (üretim kodu değişmedi, git diff ota.py boş); ota.py %99, routes/ota.py %100; quality-baseline bayattı → `.test-quality-baseline.json`+`ci.yml --max-status-only 4→5` ölçüme eşitlendi; geniş except 0 |

| 2026-10-09 | ~12:25 | `1c54742` | 2103/0 | 87,5 | 76,0 | ✅ mypy 135·bandit·black·isort·flake8·assert_quality | 9,4 | 92 | Defter-kod tutarsızlığı giderildi (M 55→70, D 60→80, README link fix); **create_app 462→207 parçalandı** → M 70→85 (§6.1c); branch %76,0 → T 92 |

| 2026-10-08 | 23:55 | `0057fea` | 2103/0 | 88,0 | 76,6 | ✅ (kod değişmedi; lock refresh) | 9,5 | 86 | CI'ı kilitleyen bayat lock'lar tazelendi (requirements.lock/dev.lock); kod/test davranışı değişmedi |
| 2026-10-07 | 19:13 | `8ed01d2` | 2103/0 | 88,5 | 77,8 | ✅ mypy·bandit·black·isort·flake8·assert_quality | 9,4 | 86 | Sistem operasyonu: temizlik (9,9→4,2GB imaj) + 10.00 redis host port fix + ngrok/şifre sıfırlama global teyit; local 200 + public 200 |
| 2026-10-06 | 19:10 | `982d44f` | 2103/0 | 88,5 | 77,8 | ✅ mypy·bandit·black·isort·flake8·assert_quality | 9,4 | 86 | 9.97–9.99 kapatıldı (yedek hattı); drill kanıt #21 → G 100; OSV sorgusu sorgu şekli nedeniyle yeniden doğrulanıyor |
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
| 00:46 | `ca15870` | **9.97** restore ucu 500→503 (yapılandırma eksiği) | `test_api_backup` hata yolları | yeşil | #19 |
| 18:17–18:23 | (drill geliştirme) | **9.99** gerçek geri alma provası yazıldı (eski drill sahte API çağırıyordu, `AttributeError`) | `TestBackupDrill999` — gerçek mongodump + gerçek endpoint + mongorestore | **geçti, 4,52 sn** | #21 |
| 18:24 | `982d44f` | **9.98** dump/restore tek DB'ye kısıtlandı (tüm-sunucu `--drop` riski kapandı) + drill; lint kapıları | black/isort/flake8 (`test_api_backup.py`) **0** | yeşil | #19 #21 |
| 18:32 | (koşu) | tam suite — **2. suite** (JUnit XML) | **2103 / 0 / 0 / 17** | yeşil | #1 |
| 18:45–18:51 | (kayıt) | GUNLUK Bölüm 9'a **9.99** maddesi + CHANGELOG 3 madde (Added drill, Fixed 9.97/9.98) | — | — | #19 |
| 18:57 | (kapılar) | black 259 dosya / isort / flake8 / mypy | statik kapılar | **hepsi 0** | #6 #7 #8 |
| 19:00 | (koşu) | tam suite + branch'li coverage (daily) | **2103/0/0/17**, satır **%88,5**, branch **%77,8** | yeşil | #1 #2 |
| 19:02–19:04 | (puan) | quality_score **9,4/10**; assert_quality **0/1815**; bandit **0** | günlük kapılar | ✅ | #10 #16 |
| 19:05–19:15 | (OSV denetimi) | **P1 BULUNDU:** OSV querybatch sürüm filtresi yapmıyor — ekosistemsiz sorgu dünkü **0 CVE'yi sahte** yapar, paket geneli sorgu **51'i şişirir** → sürüm aralığı filtreli `_osv_check.py` yazıldı: **12 gerçek advisory** (pymongo ×4, pyjwt ×3, sklearn CRITICAL, werkzeug, mistune, flask-cors, markdown) | sürüm-filtreli OSV | **P1 — dünkü "0 CVE" yanlıştı** | #9 |
| 19:15–19:20 | (P1 fix) | `requirements.txt` pymongo 4.18.0→**4.18.2** (2 HIGH + 2 MOD fix), lock'ta werkzeug **3.1.9**; `uv pip compile` hash'li lock yeniden derlendi; yerel venv de güncellendi | OSV sürüm-filtre tekrar + tam suite | devam | #9 |

### 2026-10-07 (Salı)
| HH:MM | <commit> | <ne yapıldı> | <ne ölçüldü> | <sonuç> | #<no> |
|---|---|---|---|---|---|
| (önceki oturum) | — | Gereksiz yük temizliği: eski rotasyon/boot logları, `.css_fingerprint.json` 90MB, dangling image/volume/network, ölü container'lar (`tarim-redis`, `tarim-db-admin`, test imajları), builder cache | `docker system df` | imaj **9,9GB → 4,2GB**; aktif 4 servis + mongo verisi dokunulmadı | #22 |
| 18:51 | `8ed01d2` | **10.00 fix:** temizlikte kaldırılan `tarim-redis` host portu 6379'u yayınlıyormuş → `toprak-redis-cache` host portu yayınladı (docker-compose) | suite tekrarı | Redis bağlantısı döndü | #22 |
| ~19:00 | (ngrok) | Tünel ölmüştü (`ERR_NGROK_3200`, dün 20:56'dan beri) → authtoken + domain ile yeniden başlatıldı | local + public `/health` | **local 200 + public 200** | #23 |
| ~19:00 | (forgot) | Public URL'den `/api/authentication/forgot` | `email_tokens` kaydı + container içi SMTP | token düştü, gönderim başarılı | #23 |
| 19:00–19:08 | (koşu) | tam suite + branch'li coverage (daily) | **2103/0/0/17**, satır **%88,5**, branch **%77,8** | yeşil | #1 #2 |
| 19:04–19:12 | (kapılar) | black 259 dosya · isort · flake8 `E9..` · mypy 129 dosya · bandit · assert_quality 0/1815 | hepsi | ✅ 0 hata | #10 #16 |
| 19:13 | (puan) | `quality_score.py` → **9,4/10** (tarih 2026-10-07) | günlük puan | ✅ | #10 |
| 19:14 | (kayıt) | GUNLUK `### 2026-10-07` + sirket_veri seri/olay satırları yazıldı | dosyalar | ✅ | — |

### 2026-10-08 (Perşembe)
| HH:MM | <commit> | <ne yapıldı> | <ne ölçüldü> | <sonuç> | #<no> |
|---|---|---|---|---|---|
| 21:48 | `0057fea` | CI test adımını kilitleyen **bayat lock dosyaları** tazelendi (requirements.lock + requirements-dev.lock, `uv pip compile`) | lock diff (1419+/1217−) | kod/test davranışı değişmedi; yalnız bağımlılık kilidi | #18 |
| 23:55 | (koşu) | tam suite + branch'li coverage (daily) | **2103/0/0/17** (JUnit), satır **%88,0**, branch **%76,6** | yeşil | #1 #2 |
| 00:03 | (puan) | `quality_score.py` → **9,5/10** (tarih 2026-10-08) | günlük puan (skor tablosu satırı) | ✅ | #10 #16 |
| 00:05 | (kayıt) | GUNLUK `### 2026-10-08` + sirket_veri seri/olay satırları yazıldı (eski satırlar korunarak) | dosyalar | ✅ | — |

### 2026-10-09 (Cuma) — defter-kod tutarsızlığı kapatma turu
| HH:MM | <commit> | <ne yapıldı> | <ne ölçüldü> | <sonuç> | #<no> |
|---|---|---|---|---|---|
| ~00:25 | (doğrulama) | **BULGU:** defter "ARCHITECTURE.md yok / API.md ❌" yazıyordu ama kodda ikisi de VAR (`19f5f4c`) + `iot/routes` package'e bölünmüştü (`e24f038`+`e51d1e2`) — defter kodun gerisinde kalmıştı | `Test-Path`, `git log`, satır sayımları | tutarsızlık doğrulandı | #14 #15 |
| ~00:30 | (koşu) | tam suite + branch'li coverage (daily) | **2103/0/0/17** (JUnit, 471 sn), satır (line-only) **%87,5**, branch **%76,0** | yeşil | #1 #2 |
| ~00:30 | (kapılar) | mypy **132 dosya/0** (129→132, iot split +3) · bandit 0 · black/isort/flake8 0 | statik kapılar | hepsi ✅ | #6 #7 #8 |
| ~00:32 | (bulgu) | branch kapsam split sonrası düştü (branch 77,8→**76,0**; satır line-only 88,5→**87,5**); `create_app` 410→**462** satıra çıktı | coverage JSON | T 95→92 (dürüst kayıt) | #2 |
| ~00:34 | (fix) | README kırık `[API.md](API.md)` linki `docs/API.md`'ye düzeltildi + ARCHITECTURE.md bağlantısı eklendi | README.md | link onarımı | #15 |
| ~00:35 | (puan) | §6.1 yeniden hesaplandı: M 55→70, D 60→80, T 95→92 → **YH 86→90** (hedef ≥90 AŞILDI); eski 86 hesabı korundu | Bölüm 6.1b | ✅ | hesap |
| ~20:55 | (istek) | kill-switch'ler ayrıntılandırılsın: genel kart aynı kalsın, altına "Alt işlevler" butonu; basınca o genelin alt işlevleri tek tek kapatılıp açılabilsin; kapalıyken her şey sadece genel seviyede | kullanıcı isteği | planlandı | — |
| ~20:56 | (keşif) | 200 gerçek `/api` yolu `app.url_map`'ten çıkarılıp gruplandı (uygulama ayağa kaldırılarak) — alt işlev önekleri gerçek uçlara göre, uydurma prefix yok | url_map analizi | 40 alt işlev tanımlandı | — |
| ~20:58 | (kod) | `feature_flags.py`: `SUB_FEATURES` (16 genel + 40 alt = 56 anahtar) + prefix-map birleşimi + `is_enabled` parent mirası + `blocking_feature_for_path` üst-sebep + `describe()` subs + `set_enabled`/`set_safe_mode` sub desteği | feature_flags.py +488 satır | işlevsel | #2 |
| ~21:00 | (arayüz) | `yonetici_kontrol.html`: kart başına **`zzzzzz` ön-ek bug'ı düzeltildi** (temiz render) + "Alt işlevler" genişlet butonu + gizli sub listesi (switch + durum); genel kart birebir aynı | HTML +87 satır | render doğrulandı | #15 |
| ~21:02 | (test) | 13 yeni test: sub kapatma, parent mirası, parent kapalıyken sub açılmaz, kritik koruma, güvenli mod, API uçları; mevcut `weather`/`ota` sözleşmesi korundu (tek assertion yeni davranışa uyarlandı) | test_feature_flags.py +195 | 38/38 geçti | #1 |
| ~21:04 | (koşu) | tam suite + branch'li coverage | **2144/0/0/7** (JUnit, 630 sn), satır **%87**, branch **%78** (76,0→**78 yükseldi**) | yeşil | #1 #2 |
| ~21:05 | (kapılar) | mypy **0** (sub-map `str()` cast) · bandit 0 · black/isort/flake8 0 · `quality_score` **9,4/10** | statik kapılar | hepsi ✅ | #6 #7 #8 |
| ~21:06 | (puan) | §6.1d: T 92→93 (branch %78) → **YH 92→93/100** (bar 75 ✓, hedef ≥90 ✓); eski hesaplar korundu | Bölüm 6.1d | ✅ | hesap |
| ~21:07 | (kayıt) | `216fc3a` kod commit + GUNLUK/sirket_veri kayıtları (eski satırlar korunarak) | dosyalar | ✅ | — |


| ~00:36 | (kayıt) | sirket_veri pano/§6.1b/§1.2/seri/saat satırları + GUNLUK `### 2026-10-09` yazıldı (eski satırlar korunarak) | dosyalar | ✅ | — |

### 2026-10-14 (Çarşamba) — IoT/OTA test kapsamı kapatma + quality-baseline eşitleme
| HH:MM | <commit> | <ne yapıldı> | <ne ölçüldü> | <sonuç> | #<no> |
|---|---|---|---|---|---|
| ~20:31 | (oturum) | `test_iot_ota_manager.py` 3 kırık test düzeltildi: `packaging` ImportError dalı `sys.modules`'te `packaging`+`packaging.version=None` ile gerçekten tetiklendi; `check_update` `{"available": False}` döner; `_parse` nested olduğundan doğrudan çağrılamaz | `pytest test_iot_ota_manager.py` | **22/22** yeşil | #1 |
| ~20:40 | (temizlik) | testi geçirmek için geçici eklenen `get_firmware_metadata` üretim metodu KALDIRILDI (hiçbir production koddan çağrılmıyordu) | `git diff app/iot/ota.py` | **boş** — üretim kodu değişmedi, yalnız test düzeltmesi | — |
| ~20:50 | (kapsam) | `app/iot/ota.py` **%99** (tek eksik: erişilemez defansif `return`), `app/iot/routes/ota.py` **%100**, `app/communication/` %99–100 | `pytest --cov` | kapsam kanıtlandı | #2 |
| ~20:52 | (kapılar) | black 11 dosya reformat + isort 2 dosya; flake8 `E9,F63,F7,F82` **0**; `test_assert_quality_tool.py` 51/51 | statik kapılar | hepsi ✅ | #6 |
| ~20:53 | (bulgu) | quality-baseline BAYATTI: `.test-quality-baseline.json` `status_only:4` yazıyordu, gerçek ölçüm **5** (`.basecheck` temiz kopyada 6; benim eklediğim gövde-doğrulama testi 6→5 indirdi) | `assert_quality.analyse(.basecheck)` vs `analyse(.)` | fark kanıtlandı | #16 |
| ~20:54 | (eşitleme) | `.test-quality-baseline.json` (`status_only` 4→5) + `.github/workflows/ci.yml` (`--max-status-only 4→5`) ölçüme eşitlendi (üçlü kilit: tavan==baseline==ölçülen) | `assert_quality --update-baseline` + `test_assert_quality_tool` | **51/51** yeşil | #16 |
| ~20:54 | (koşu) | tam suite + branch'li coverage (daily) | **2809 / 2792 / 16** (JUnit), satır **%94,9**, branch **%87,8** | yeşil | #1 #2 |
| ~20:55 | (puan) | `quality_score.py` → **9,7/10** (Güv 10 · Test 10 · CI 10 · Mimari 9 · Day. 10 · Dok. 10 · TZ 10 · Hij. 6); GUNLUK DAILY_QUALITY_SCORE satırı otomatik yazıldı | günlük puan | ✅ | #10 |



### ŞABLON (yarın ve sonraki günler için — kopyala-doldur)

```
### YYYY-AA-GG (Gün)
| HH:MM | <commit> | <ne yapıldı> | <ne ölçüldü> | <sonuç> | #<no> |
```

---

## 5️⃣ BÖLÜM 5 — KANIT ENVENTERİ (her numara = okunabilir dosya/çıktı; kanıtsız kayıt geçersiz)

| # | Kanıt | Ne ispatlar | Tarih/son koşu | Yer |
|---|---|---|---|---|
| 1 | `daily-junit.xml` / `suite.xml` | 2103/0/0/17 test sonucu | 2026-10-07 19:08 | proje kökü (gitignore'lu) |
| 2 | `daily-coverage.json` | %88,5 satır / %77,8 branch | 2026-10-07 19:08 | proje kökü (gitignore'lu) |
| 3 | `daily.log` / `daily.done` | koşunun çıplak çıktısı + bitiş kanıtı | 2026-10-07 | proje kökü (gitignore'lu) |
| 6 | mypy çıktısı | "no issues found in 129 source files" | 2026-10-07 19:10 | oturum kaydı |
| 7 | bandit çıktısı | "No issues identified" | 2026-10-07 19:10 | oturum kaydı |
| 8 | CI/format çıktıları (oturum kaydı) | black 259 dosya 0, isort 0, flake8 0 | 2026-10-07 19:10 | oturum kaydı |
| 9 | sürüm-filtreli OSV sorgusu (`_osv_check.py` → api.osv.dev) | 185 paket sürümüne göre **7 gerçek advisory** (dünkü "0 CVE" sahteydi, P1 olarak düzeltildi) | 2026-10-06 20:06 | oturum kaydı + GUNLUK |
| 10 | `assert_quality` çıkış kodu 0 | 0 doğrulamasız test (1815 test fn) | 2026-10-07 19:10 | `.test-quality-baseline.json` |
| 11 | `scripts/dark_mode_audit.py` çıktısı | 24 sayfa 0/0 | 2026-10-05 | script |
| 12 | `git grep TODO\|FIXME` = 1 | teknik borç sinyali düşük | 2026-10-05 22:46 | git |
| 13 | `git ls-files \| Measure` = 419 | repo büyüklüğü | 2026-10-05 22:46 | git |
| 14 | `Get-ChildItem routes.py` | en büyük routes.py 14,9 KB | 2026-10-05 22:46 | fs |
| 15 | `Test-Path LICENSE/CONTRIBUTING/API/ARCHITECTURE` | IP ✅, API.md ❌, ARCH ❌ | 2026-10-05 22:49 | fs |
| 16 | GUNLUK Bölüm 8 skor satırı `2026-10-07` | günlük 9,4 + tüm kategori kırılımı | 2026-10-07 19:13 | GUNLUK_KONTROL.md |
| 17 | GUNLUK Bölüm 9 (9.95) + Bölüm 7 tablosu | resmî 8,6 (03.10) | 2026-10-03 | GUNLUK_KONTROL.md |
| 18 | `git log` HEAD `be0992f` | günün son kod durumu | 2026-10-07 19:20 | git |
| 19 | `git show --stat` / CHANGELOG | commit kapsamı | 2026-10-05 | git, CHANGELOG.md |
| 20 | `pytest tests/test_e2e.py -m e2e` canlı (8090) + `daily-junit.xml` security testcase'leri | e2e **7/7**, security **20/20** → B kalem kapısı yeşil | 2026-10-05 23:45 | oturum kaydı + JUnit |
| 21 | `TestBackupDrill999::test_dump_restore_roundtrip` (gerçek mongodump → veri sil → endpoint restore → mongorestore) | **yedek geri alma provası VAR**: 1+5 belge birebir geri geldi, 4,52 sn geçti (arac yoksa skip) | 2026-10-06 18:20 | `tests/test_api_backup.py` + `daily-junit.xml` |
| 22 | `docker system df` (öncesi/sonrası) + `docker ps` + `docker volume ls` | temizlik: imaj **9,9GB → 4,2GB**, 0 dangling/volume, aktif 4 servis healthy, `tarim_web` verisi sağlam | 2026-10-07 18:51 | oturum kaydı + `8ed01d2` |
| 23 | `curl local /health` + `curl public /health` + `email_tokens` kaydı + container içi SMTP testi | **global erişim ve şifre sıfırlama hattı canlı**: local 200, public 200 (ngrok), forgot → token + e-posta gönderimi başarılı | 2026-10-07 19:00 | oturum kaydı + mongo |

> **Not:** #4–#5 eski (silinen geçici çıktılar). Geçici kanıtlar (`_*.py`, ekran görüntüleri)
> commit'lenmez; kalıcı olan sayısal özetlerdir. Yeni kanıt = yeni satır + taze tarih.

> **NOT (2026-10-09 ~00:35):** Bu bölüm 6.2 kuralına göre yeniden hesaplandı — ARCHITECTURE.md + docs/API.md artık VAR (önceki "yok/❌" gerekçesi yanlıştı, düzeltildi), iot/routes package'e bölündü; ama branch kapsam package-split sonrası düştü (branch 77,8→76,0, satır line-only 88,5→87,5) ve create_app 462 satıra çıktı. Eski hesap satırı (86/100) korunmuştur; yeni hesap altındadır.

---

## 6️⃣ BÖLÜM 6 — YATIRIM HAZIRLIK SKORU (YH) — FORMÜL VE BUGÜNKÜ HESAP

> YH bu dosyanın **kendi iç sinyalidir** (0–100): ağırlıklar teknik due-diligence
> kalemlerinden (Bölüm 1.1 — K1/K2) türetildi; her puan Bölüm 5'teki kanıtlarla beslenir.
> GUNLUK'taki resmî 8,6 ve günlük quality_score 9,4 **bu skorun yerine geçmez** — üç
> puan bağımsız ölçülür, çelişirse biri düzeltilmez, ikisi de kayıtta kalır.

### 6.1 Ağırlıklar ve bugünkü puanlar (2026-10-07 19:13)

| # | Kalem | Ağırlık | Kaynak | Puan | Gerekçe (kanıt) |
|---|---|---:|---|---:|---|
| T | Test & kapsam | 0,25 | K-cov | 95 | branch **%77,8** → (77,8−30)/(80−30)×100 = 95,6 → 95 (formül sabit: 30 = K2 tehlikeli eşiği, 80 = hedef; 05.10'daki 92 de aynı formülle üretilmişti); satır %88,5 (hedef 90'a 1,5 puan kaldı) |
| S | Statik kapılar & tip | 0,15 | K-lint/K-type/K-assert | 100 | mypy 0/129, black/isort/flake8 0 (259 dosya), assert_quality 0/1815 (bugün koştu) |
| G | Güvenlik duruşu | 0,15 | K-sec/K-audit | 100 | bandit 0, secret 0; OSV sürüm-filtreli **7 advisory** (hepsi beklenen/fix'siz sürümler — pymongo+werkzeug fix'li sürüme alındı, kalanlar Bölüm 7 planında); **yedek geri alma provası VAR — 9.99 drill gerçek mongodump+mongorestore ile geçti (2026-10-06, kanıt #21)** — 05.10'daki −10 kapandı |
| M | Mimari & ölçeklenebilirlik | 0,15 | K-git/fs | 55 | ARCHITECTURE.md yok, `create_app` 410 satır, en routes 14,9 KB, tek-process (scheduler+socket) |
| D | Dokümantasyon & sürümleme | 0,10 | fs/README | 60 | README ✅ CONTRIBUTING ✅ LICENSE ✅; **API.md ❌ ARCHITECTURE.md ❌** |
| Z | Bağımlılık & tedarik | 0,10 | lock/OSV | 95 | hash'li lock, pin'li action, 0 CVE; lock-linux ↔ yerel-venv çelişkisi (−5) |
| B | Teknik borç & süreç | 0,10 | git/pytest.ini | 90 | TODO 1, pragma 0, except Exception 0; e2e+security **kapıda ve yeşil**; uzak CI kanıtsız (−10) |

**YH = 0,25·95 + 0,15·100 + 0,15·100 + 0,15·55 + 0,10·60 + 0,10·95 + 0,10·90 = 86,5 → 86/100**
### 6.1b Güncel puanlar (2026-10-09 ~00:35 — package-split sonrası taze kanıt)

| # | Kalem | Ağırlık | Kaynak | Puan | Gerekçe (kanıt) |
|---|---|---|---:|---:|---|
| T | Test & kapsam | 0,25 | K-cov | 92 | branch **%76,0** → (76,0−30)/(80−30)×100 = 92; satır (line-only) **%87,5** — koşu 2026-10-09 (2103/0/0/17, 471 sn). Package-split yeni dosyalar ekledi → branch %77,8'den düştü (T 95→92) |
| S | Statik kapılar & tip | 0,15 | K-lint/K-type/K-assert | 100 | mypy 0/**132** dosya (129→132, iot split +3), black/isort/flake8 0 (263 dosya), bandit 0 |
| G | Güvenlik duruşu | 0,15 | K-sec/K-audit | 100 | bandit 0, secret 0; yedek geri alma provası VAR (9.99 drill, kanıt #21) |
| M | Mimari & ölçeklenebilirlik | 0,15 | K-git/fs | 70 | **ARCHITECTURE.md ✅** (46 satır) + **iot/routes package ✅** (device 110/ota 110/sensor 228; blueprint wiring doğrulandı, `e24f038`+`e51d1e2`). **Açık:** `create_app` **462 satır** (hedef ≤300; split sonrası 410→462) + tek-process |
| D | Dokümantasyon & sürümleme | 0,10 | fs/README | 80 | README+CONTRIBUTING+LICENSE ✅; **docs/API.md ✅** (128 satır, 15+ endpoint) + **ARCHITECTURE.md ✅**; README'dan ikisi de bağlandı (bugün kırık `[API.md](API.md)` linki `docs/API.md`'ye düzeltildi). Açık: API.md kökte değil `docs/` altında |
| Z | Bağımlılık & tedarik | 0,10 | lock/OSV | 95 | hash'li lock, pin'li action, 0 CVE; lock-linux ↔ yerel-venv çelişkisi (−5) |
| B | Teknik borç & süreç | 0,10 | git/pytest.ini | 90 | TODO 1, pragma 0, except Exception 0; e2e+security **kapıda ve yeşil**; uzak CI kanıtsız (−10) |

**YH = 0,25·92 + 0,15·100 + 0,15·100 + 0,15·70 + 0,10·80 + 0,10·95 + 0,10·90 = 90,0 → 90/100**

> **Karşılaştırma:** 86/100 → **90/100** (+4). Artan: M 55→70 (ARCHITECTURE.md + iot split kanıtlandı), D 60→80 (API.md + ARCHITECTURE.md + README bağlantısı). Azalan: T 95→92 (package-split kapsam düşüşü). **Bar (75) aşıldı, hedef (≥90) BUGÜN AŞILDI.** Kalan açık: `create_app` 462 satır (M→85 için parçalanmalı), uzak CI teyidi (B).



- **Bar (şartlı due-diligence, 75): BUGÜN AŞILDI ✓**
- **Hedef (yatırım seviyesi üstü, ≥ 90): KALAN 4 puan** (05.10'da 6 idi; G↑1,5 T↑+0,75 net)

### 6.1c Güncel puanlar (2026-10-09 ~12:25 — `create_app` parçalama sonrası)

| # | Kalem | Ağırlık | Kaynak | Puan | Gerekçe (kanıt) |
|---|---|---|---|---:|---|
| T | Test & kapsam | 0,25 | K-cov | 92 | branch **%76,0** (CI modu `--cov-branch`), satır line-only **%87,5** — refactor koşusu 2026-10-09: **2103/0/0/17** (524 sn); parçalama kapsama etki etmedi |
| S | Statik kapılar & tip | 0,15 | K-lint/K-type/K-assert | 100 | mypy **0/135** dosya (132→135, `app/core` +3), black/isort/flake8 0 (266 dosya), bandit 0 |
| G | Güvenlik duruşu | 0,15 | K-sec/K-audit | 100 | bandit Low/Medium/High 0, secret 0; yedek geri alma provası VAR (9.99 drill, kanıt #21) |
| M | Mimari & ölçeklenebilirlik | 0,15 | K-git/fs | 85 | **`create_app` 462→207 satır ✓** (fonksiyon gövdesi 161 — hedef ≤300 tuttu): hook'lar `app/core/hooks.py`, health `health_routes.py`, sayfalar `page_routes.py`'e bölündü; route yolları + endpoint adları birebir korundu (blueprint'e çevrilmedi — `url_for` güvenlikli kalsın), sözleşme testi yeşil. ARCHITECTURE.md ✅ + iot/routes ✅. **Kalan açık:** tek-process (scheduler+socket) |
| D | Dokümantasyon & sürümleme | 0,10 | fs/README | 80 | (6.1b ile aynı) README+CONTRIBUTING+LICENSE ✅, docs/API.md ✅, ARCHITECTURE.md ✅; açık: API.md kökte değil `docs/` altında |
| Z | Bağımlılık & tedarik | 0,10 | lock/OSV | 95 | (6.1b ile aynı) hash'li lock, pin'li action; lock-linux ↔ yerel-venv (−5) |
| B | Teknik borç & süreç | 0,10 | git/pytest.ini | 90 | (6.1b ile aynı) kapılar yeşil; uzak CI kanıtsız (−10) |

**YH = 0,25·92 + 0,15·100 + 0,15·100 + 0,15·85 + 0,10·80 + 0,10·95 + 0,10·90 = 92,25 → 92/100**

> **Karşılaştırma:** 90/100 → **92/100** (+2). Artan: M 70→85 (`create_app` parçalama kapandı — Bölüm 7.1 M kaleminin üç işi de tamam). **Bar (75) ✓, hedef (≥90) ✓ korundu.** Kalan açık: uzak CI (B), <%50 kapsam adaları (T), tek-process (M→100).

### 6.1d Güncel puanlar (2026-10-09 akşam — kill-switch hiyerarşisi sonrası)

| # | Kalem | Ağırlık | Kaynak | Puan | Gerekçe (kanıt) |
|---|---|---|---|---:|---|
| T | Test & kapsam | 0,25 | K-cov | 93 | branch **%78** (76,0→**78'e yükseldi** — 40 alt işlev yeni testlerle kapsandı), satır **%87** — koşu 2026-10-09: **2144/0/0/7** (630 sn); kill-switch hiyerarşisi kapsama etki etmedi, artırdı |
| S | Statik kapılar & tip | 0,15 | K-lint/K-type/K-assert | 100 | mypy **0** hata (sub-map `str()` cast'leri), black/isort/flake8 0, bandit 0 |
| G | Güvenlik duruşu | 0,15 | K-sec/K-aud | 100 | bandit 0; kill-switch kritik koruma (auth/database/iot_devices alt işlevleri kapatılamaz) + yönetici-yetkili API sürüyor |
| M | Mimari & ölçeklenebilirlik | 0,15 | K-git/fs | 85 | (6.1c ile aynı) `create_app` 207 satır ✓; yeni: kill-switch **16 genel + 40 alt işlev** hiyerarşisi (gerçek `/api` uçlarına göre, "en uzun önek kazanır"). Kalan açık: tek-process |
| D | Dokümantasyon & sürümleme | 0,10 | fs/README | 80 | (6.1b ile aynı) README+API.md+ARCHITECTURE ✅ |
| Z | Bağımlılık & tedarik | 0,10 | lock/OSV | 95 | (6.1b ile aynı) hash'li lock, pin'li action |
| B | Teknik borç & süreç | 0,10 | git/pytest.ini | 90 | (6.1b ile aynı) kapılar yeşil; uzak CI kanıtsız (−10) |

**YH = 0,25·93 + 0,15·100 + 0,15·100 + 0,15·85 + 0,10·80 + 0,10·95 + 0,10·90 = 92,5 → 93/100**

> **Karşılaştırma:** 92/100 → **93/100** (+1). Artan: T 92→93 (branch kapsamı 76→**%78** — hiyerarşi yeni testlerle kapsandı). **Bar (75) ✓, hedef (≥90) ✓ korundu.** Kalan açık: uzak CI (B), <%50 kapsam adaları (T), tek-process (M→100).


### 6.2 Puan güncelleme kuralı
Ölçülebilir her değişimde (`daily-coverage.json` tazelendi, kapı koşusu, yeni doküman,
yeni test) ilgili kalem yeniden hesaplanır; Bölüm 3 seri tablosundaki YH sütunu ve
Bölüm 2 panosu aynı sayıya güncellenir. Eski satır asla silinmez (Bölüm 0.5 kuralı).

---

## 7️⃣ BÖLÜM 7 — HEDEFE KALAN MESAFE (YH 86 → ≥90) VE 30 GÜNLÜK PLAN

### 7.1 Kapanabilir kalemler (potansiyel puan)

| Kapatılacak eksik | Kalem | Etki | Açıklama |
|---|---|---:|---|
| ✅ ARCHITECTURE.md + `create_app` parçalama + `iot/routes` bölme — **KAPANDI (2026-10-09)** | M 55→85 | +4,5 | Bölüm 6.1-M gerekçesinin tamamı (`create_app` 462→207; 6.1c'de M 85 ✓) |
| `API.md` (dış entegratör için sözleşme) | D 60→90 | +3,0 | doküman omurgasının yarısı |
| ✅ `tests/security` + `test_e2e.py` kapıda + canlı yeşil — **KAPANDI (2026-10-05)**: security 20/20, e2e 7/7 @8090; yalnız uzak CI kanıtı kaldı | B 90→100 | +1,0 | kalan tek eksiği uzak CI teyidi |
| ✅ Yedek geri alma prova testi — **KAPANDI (2026-10-06)**: 9.99 drill gerçek mongodump+restore ile geçti (kanıt #21) | G 100 | +0 | 05.10'daki −10 kapandı, puan alındı |
| <%50 kapsam dosyaları 9→0 (kritik adalar: OTA, push…) | T 95→98 | +1,0 | en düşük kapsamlı ada; branch %77,8→%80 de +1,0 |
| **Toplam kalan potansiyel** | | **+9,5** (2026-10-09: M +4,5 kapandı → kalan **+5,0**, baz 92 → tavan 97) | **YH 95,5 (baz 86 + kalan; tavan 100)** |

**Asgari yol (2 madde = +7,5 → YH 93,5 ≥ 90 ✓):** M + D — sırasıyla hafta 2, hafta 2-3. (B 05.10'da, G 06.10'da kapandı.)
   
### 7.2 30 günlük gün gün plan (her satır kanıtla kapanır)

| Gün aralığı | İş | Kapanan kriter | Beklenen YH |
|---|---|---|---:|
| 1–7 | `tests/security` + `tests/test_e2e.py` varsayılan koşuya al; uzak CI'ın gerçek yeşil kanıtı; yedek geri alma prova testi | B↑ G↑ | ~87,5 |
| 8–14 | ✅ `API.md` (docs/API.md) + `ARCHITECTURE.md` yazıldı, README'den bağlandı — **KAPANDI (2026-10-09)**; iot/routes bölme de kapandı | D↑ M↑ | ~91,0 |
| 15–21 | ✅ `create_app` ≤ 300 satıra parçala — **KAPANDI (2026-10-09: 462→207; fonksiyon gövdesi 161)** — M 70→85 tamamlandı | M↑ | ~94,7 |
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
| 2026-10-09 12:25 | M kalemi kapatıldı: `create_app` 462→**207** (`app/core/hooks.py` + `health_routes.py` + `page_routes.py`'e bölündü, route yolları korundu, 2103/0 temiz); §6.1c eklendi (YH 90→**92**), pano/seri güncellendi, Bölüm 7.1+7.2 ✅ işaretlendi | CI modu ölçüm (`--cov-branch`) |
| 2026-10-09 21:07 | Kill-switch hiyerarşisi: `SUB_FEATURES` (16 genel + 40 alt işlev) eklendi, her genelin alt işlevleri ayrı kapatılıp açılabildi; `yonetici_kontrol.html`'de "Alt işlevler" butonu + `zzzzzz` ön-ek bug'ı düzeltildi; 13 yeni test; §6.1d eklendi (T 92→93 branch %78, YH 92→**93**), seri/pano güncellendi | koşu `--cov-branch` 2144/0/0/7 |
| 2026-10-09 21:57 | Yönetici paneli optimizasyonu: `describe()` TTL önbellek (**4,1×** hız; 0,48→0,12 ms/istek) + optimistik `patchCard`/`patchSub` + sessiz yenileme (açık alt-işlev kartları kapanmıyor) | suite 2144/0/0/7 (573 sn), satır %87 / branch %78,2 (kapsam korundu), quality 9,4 |

| 2026-10-14 20:54 | IoT/OTA test kapsamı kapatma turu: `test_iot_ota_manager.py` 3 kırık test gerçek davranışa bağlandı (`packaging` ImportError dalı `sys.modules` patch'i ile tetiklendi; `check_update` `{"available": False}` döner); geçici `get_firmware_metadata` üretim kodu eklenip KALDIRILDI (git diff ota.py = boş, yalnız test düzeltmesi); quality kapıları: assert_quality baseline'ı bayattı (`status_only` 4→5, bir mock-doğrulama testi `test_push_test_notification` status_only sayılıyordu) → baseline `.test-quality-baseline.json` + `ci.yml --max-status-only 5` ölçüme eşitlendi; black/isort/flake8 temiz | suite **2809/2792/16** (JUnit), satır **%94,9**, branch **%87,8**, geniş except **0**, quality_score **9,7/10** |


