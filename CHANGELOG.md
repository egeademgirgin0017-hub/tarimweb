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
