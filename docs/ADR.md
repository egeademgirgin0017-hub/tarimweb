# Architecture Decision Records

## 2024-01-01 - MongoDB Seçimi

**Durum:** Kabul edildi

**Bağlam:** Esnek şema gereksinimi, sensör verilerinin yapısı değişken.

**Karar:** PostgreSQL yerine MongoDB kullanılacak.

**Sonuç:**
- Artı: Esnek şema, yatay ölçeklenebilirlik
- Eksi: İlişkisel sorgular sınırlı

---

## 2024-01-02 - Flask Framework

**Durum:** Kabul edildi

**Bağlam:** Hafif ve genişletilebilir framework gerekiyor.

**Karar:** Django yerine Flask kullanılacak.

**Sonuç:**
- Artı: Minimal, özelleştirilebilir
- Eksi: Manuel yapılandırma gerekli

---

## 2024-01-03 - WebSocket Gerçek Zamanlı

**Durum:** Kabul edildi

**Bağlam:** Sensör verilerinin anlık gösterilmesi gerekiyor.

**Karar:** REST + SocketIO kullanılacak.

**Sonuç:**
- Artı: Düşük gecikme
- Eksi: Bağlantı yönetimi karmaşıklığı

---

## 2026-09-23 - JWT Tek Modülü (Denetim P1-1)

**Durum:** Kabul edildi

**Bağlam:** Aynı işi yapan 3 ayrı JWT implementasyonu (`core.security`, `authentication.routes::_make_token`, `core.auth::verify_token`) vardı; `jti`/revocation bazı yollarda yoktu, `admin_required` logout edilen token'ları reddetmiyordu.

**Karar:** Tüm encode/decode/revocation tek modülde: `app.core.security` (`encode_auth_token`, `decode_token`/`decode_token_strict`, `verify_token`, `revoke_token`, `is_token_revoked`). Diğer dosyalar yalnızca import eder; `jwt.encode`/`jwt.decode` uygulama içinde sadece bu modülde çağrılır.

**Sonuç:**
- Artı: Tek doğrulama + tek revocation kaynağı; drift (güvenlik açığı) imkânsızlaşır
- Eksi: `core.security` merkezi önem kazandı — değişikliği herkes test etmeli (kapı: auth test grubu)

---

## 2026-09-23 - 2 Dockerfile + Tek Entry-Point (Denetim P1-4)

**Durum:** Kabul edildi

**Bağlam:** 4 Dockerfile (kök = prod kopyası, legacy hash'siz, prod, test) ve 3 entry (`run_server.py`, `wsgi.py`, `app/main.py`); hangisinin production olduğu dokümanda bile tutarsızdı.

**Karar:** Kalıcı set = `docker/Dockerfile.prod` (compose+CI, hash-pinned lock) + `docker/Dockerfile.test` (dev/test). Tek entry = `wsgi.py`: yerel `python wsgi.py` (Windows dahil çalışır), üretim `gunicorn -c docker/gunicorn.conf.py wsgi:app` (imaj CMD'si ile birebir aynı).

**Sonuç:**
- Artı: Dev/prod aynı imaj (fark = env); README ↔ Dockerfile CMD tutarlı; Windows yerel geliştirme korunur
- Eksi: Yerel mod Werkzeug ile koşar (üretim davranışının tek doğruluk kaynağı yine gunicorn/imajdır)

---

## 2026-09-23 - Branch Coverage Eşiklenmeden Rapordanır (Denetim P0-5)

**Durum:** Kabul edildi

**Bağlam:** `--cov-fail-under=70` yalnızca satır coverage'ını ölçerken branch hiç ölçülmüyordu; branch açık ölçülürse kombine oran %68,6 (<70) CI'ı kırardı.

**Karar:** Ayrı ve `continue-on-error`'lü "Branch coverage report" adımı: branch metriği görünür + kayıtlı, eşik uygulanmaz; satır eşiği (70) eski adımda korunur. Branch eşiği yalnızca yanma takibinde kademeli zorlanır (30/60/90: ≥%57/≥%61/≥%65).

**Sonuç:**
- Artı: Dürüst metrik + kırılmayan gate; regresyonlar takipte görünür
- Eksi: Branch regresyonu CI'ı tek başına kıramaz (kabul edilen bilinçli fedakârlık)

---

## 2026-09-24 - Immutable CI Actions ve BuildKit SBOM/Provenance (Denetim P2)

**Durum:** Kabul edildi

**Bağlam:** GitHub Actions etiketleri (`@v4`, `@v5`, `@v3`, `@v6`, `@v0.36.0`) mutable olduğu için aynı workflow'un farklı commitlerinde farklı kod çalışabiliyordu. Docker imajı da provenance/SBOM attestation'ı olmadan GHCR'a push ediliyordu.

**Karar:** Workflow'taki tüm üçüncü taraf action'lar doğrulanmış 40 karakterlik Git commit SHA'larına pinlendi; etiket adı yalnız `# vX` açıklama olarak korundu. `docker/build-push-action` için `sbom: true` ve `provenance: true` etkinleştirildi.

**Sonuç:**
- Artı: Üçüncü taraf action kodunun değişmezliği ve imajın build provenance/SBOM izlenebilirliği sağlanır.
- Eksi: Action güncellemeleri manuel SHA güncellemesi + review gerektirir; SBOM/provenance registry'de ek metadata oluşturur.

---

## 2026-09-24 - Güvenlik Sınırlarında Domain Exception Yaklaşımı (Denetim P0-7)

**Durum:** Kabul edildi (yedi dilim; P0-7 kapandı)

**Bağlam:** `except Exception` blokları backup, GDPR, external health ve token lookup akışlarında programlama hatalarını da yakalayıp HTTP 500'e dönüştürüyordu; bu, hata sınıfını ve olay kaydını kaybettiriyordu.

**Karar:** Güvenlik, veri işlemleri, opsiyonel entegrasyon, ML fallback, uygulama startup, sensör input, e-posta ve route boundary akışlarında yalnızca bilinen domain sınıfları yakalanır: backup için OS/timeout, veri katmanı için PyMongo/Redis, HTTP için requests/circuit-breaker, opsiyonel bileşenler için ImportError/AttributeError/RuntimeError, model yükleme için OSError/EOF/Pickle/veri tipi hataları, SMTP için SMTPException/OSError, QR için ImportError/DataOverflow/görüntü hataları. JSON/ObjectId doğrulaması 400, veritabanı/Redis/serileştirme hataları 500/503 sınırlandı. AST kontrolü `Exception` değerini doğrudan ve tuple içinde yakalar. `tests/test_error_boundaries.py` kümülatif hedef dosyalarda broad catch reintroduksiyonunu, `tests/test_domain_error_boundaries.py` ise davranış sınırlarını engeller.

**Sonuç:**
- Artı: Beklenmeyen programlama hataları görünür kalır; güvenlik, veri ve non-critical bildirim akışlarında hata sınıfları açıktır.
- Doğrulama: `app/` + `ai/` ağacında semantik broad catch **125 → 0**; repo-geneli AST regresyonu ve davranış testleriyle kilitlendi.

---

## 2026-09-24 - Günlük Deterministik Kalite Skoru (Denetim takibi)

**Durum:** Kabul edildi

**Bağlam:** Puan kartı aylık olarak yeniden değerlendirilirken günlük değişikliklerin gerçekten kaliteyi artırıp azalttığı görünmüyordu. Manuel günlük puan yazımı kanıtsız şişmeye açıktı.

**Karar:** Resmi ay sonu puanı korunur; ayrıca her gün 06:17 UTC’de `daily-score.yml` tam test/coverage ölçer. `scripts/quality_score.py` yalnız repository kanıtından (test sonucu, coverage, broad catch, CI pin/gate, route/Docker/entrypoint, doküman ve lock/SBOM) 8 kategoride 0–10 puan üretir. `GUNLUK_KONTROL.md` içindeki 90 günlük tablo aynı günü idempotent günceller; resmi puan tablosu otomatik olarak değiştirilmez.

**Sonuç:**
- Artı: Her gün ölçülebilir ve tekrarlanabilir kalite sinyali; aylık bağımsız puanın yerine geçmez.
- Sınırlar: GitHub Actions zamanlaması platform kuyruğuna bağlıdır; test job’ı kırılırsa kanıt güncellenir fakat workflow kırmızı biter. Günlük commit `[skip ci]` taşıyarak deploy zincirini tetiklemez.
