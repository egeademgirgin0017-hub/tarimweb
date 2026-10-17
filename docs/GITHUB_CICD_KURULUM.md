# TOPRAK — GitHub CI/CD Kurulum Rehberi

Bu belge, projenin GitHub Actions CI/CD boru hattını etkinleştirmek için gerekli adımları açıklar.

---

## 1. GitHub Deposu Bağlantısı

Proje zaten yerelde Git ile başlatılmıştır. GitHub'a yüklemek için:

```powershell
cd C:\Users\egead\PycharmProjects\tarimplatform

# GitHub deposu URL'sini ekle (kendi kullanıcı adınla değiştir)
git remote add origin https://github.com/KULLANICI_ADINIZ/tarimplatform.git

# Anaşubaya it
git branch -M main
git push -u origin main
```

---

## 2. GitHub Secrets Yapılandırması

GitHub deposunda **Settings → Secrets and variables → Actions** sayfasına gidin ve aşağıdaki secret'leri ekleyin:

| Secret | Açıklama | Örnek Değer | Zorunlu mu? |
|--------|----------|-------------|-------------|
| `STAGING_HOST` | Staging sunucu IP veya domain | `staging.tarim.com` | ❌ Hayır (deploy atlanır) |
| `DEPLOY_USER` | Staging SSH kullanıcı adı | `deploy` | ❌ Hayır |
| `DEPLOY_SSH_KEY` | Staging'e erişim için özel SSH anahtarı | `-----BEGIN OPENSSH PRIVATE KEY-----...` | ❌ Hayır |

**Not:** `GITHUB_TOKEN` zaten GitHub tarafından otomatik sağlanır, elle eklemenize gerek yok.

### SSH Anahtarı Oluşturma (Deploy için)

Staging deploy'u kullanmak istiyorsanız:

```powershell
# Yerelde SSH anahtarı oluştur
ssh-keygen -t ed25519 -f deploy_key -C "github-actions@tarim.com"

# Public kısmı staging sunucusuna ekle
ssh-copy-id -i deploy_key.pub deploy@staging.tarim.com

# Özel anahtarı GitHub Secret olarak ekle: DEPLOY_SSH_KEY
# Get-Content deploy_key | Set-Clipboard  (Windows)
```

---

## 3. CI/CD Boru Hattı İş Akışı

Her `push` (main) ve `pull_request` (main) olunda şu işler sırayla çalışır:

```
┌─────────┐     ┌─────────┐     ┌──────────┐     ┌─────────────┐
│  lint   │────▶│  test   │────▶│ security │────▶│ docker-build│
└─────────┘     └─────────┘     └──────────┘     └─────────────┘
                                              │
                                              ▼
                                       ┌─────────────┐
                                       │ deploy-stage│
                                       └─────────────┘
```

### İş Açıklamaları

| İş | Ne Yapar | Ne Zaman Çalışır |
|----|----------|------------------|
| **lint** | flake8, black, isort, mypy kontrolleri | Her PR / push |
| **test** | MongoDB + Redis ile 3.088 testi çalıştırır, coverage raporu üretir | Her PR / push (lint'den sonra) |
| **security** | bandit + pip-audit güvenlik taraması | Her PR / push (lint'den sonra) |
| **docker-build** | Üretim imajını GHCR'ye push'lar | Sadece main'e push (test+security'den sonra) |
| **deploy-staging** | Staging sunucusuna deploy eder | Sadece main'e push (docker-build'den sonra, STAGING_HOST varsa) |

---

## 4. Daily Quality Score (Günlük)

`.github/workflows/daily-score.yml` her gün saat 06:17 UTC'de çalışır:

- Tüm testleri yeniden çalıştırır
- Coverage ve test skorunu hesaplar
- `GUNLUK_KONTROL.md` dosyasını günceller ve commit'ler

Bu iş için ek bir secret gerekmez.

---

## 5. Dependabot (Otomatik Güncelleme)

`.github/dependabot.yml` zaten mevcut. Aşağıdaki paket ekosistemleri için haftalık/aylık kontrol yapar:

- **pip** — haftalık (Python bağımlılıkları)
- **github-actions** — aylık (GitHub Actions sürümleri)
- **docker** — aylık (Docker imajları, iki farklı dizin için)

Dependabot PR'ları otomatik olarak oluşturur ve CI boru hattından geçtiğinde merge edilebilir.

---

## 6. Gerekli GitHub Repository Ayarları

Aşağıdaki ayarların yapıldığından emin olun:

1. **Branches → Add branch rule** (main için):
   - ✅ Require a pull request before merging
   - ✅ Require status checks to pass before merging
   - ✅ Seçin: `lint`, `test`, `security`

2. **Settings → Environments → staging**:
   - `STAGING_HOST`, `DEPLOY_USER`, `DEPLOY_SSH_KEY` secret'leri buradan da yönetilebilir

---

## 7. CI/CD'yi Yerelde Test Etme

GitHub'a push etmeden önce yerelde doğrulayabilirsiniz:

```powershell
# Lint
.venv\Scripts\python.exe -m flake8 app tests scripts ai --select=E9,F63,F7,F82
.venv\Scripts\python.exe -m black --check app ai tests scripts wsgi.py
.venv\Scripts\python.exe -m isort --check-only app ai tests scripts
.venv\Scripts\python.exe -m mypy app --ignore-missing-imports

# Test (MongoDB ve Redis çalışıyor olmalı)
.venv\Scripts\python.exe -m pytest tests/ -q --cov=app --cov=ai --timeout=120

# Güvenlik
.venv\Scripts\python.exe -m bandit -r app -c pyproject.toml
.venv\Scripts\python.exe -m pip-audit -r requirements.lock

# Docker imajı derleme (isteğe bağlı)
docker build -f docker/Dockerfile.prod -t toprak-api:local .
```

---

## 8. Sorun Giderme

| Sorun | Olası Neden | Çözüm |
|-------|------------|-------|
| `pip install --require-hashes` hatası | `requirements.lock` ile `requirements.txt` uyuşmuyor | `uv pip compile --generate-hashes` ile lock dosyasını yeniden üret |
| Testlerde MongoDB bağlantı hatası | Servis sağlıklı değil | `services.mongo` health-check'ını kontrol et |
| Docker build hatası | `requirements.lock` eksik veya bozuk | `docker/Dockerfile.prod`'daki hash'leri doğrula |
| Staging deploy hatası | `STAGING_HOST` veya SSH anahtarı eksik | GitHub Secrets sayfasından ekle |

---

## 9. Dosya Haritası

| Dosya | Açıklama |
|-------|----------|
| `.github/workflows/ci.yml` | Ana CI/CD boru hattı (lint, test, security, docker, deploy) |
| `.github/workflows/daily-score.yml` | Günlük kalite skoru ve rapor |
| `.github/dependabot.yml` | Otomatik bağımlılık güncellemesi |
| `requirements.lock` | Hash-pinned production bağımlılıkları |
| `requirements-dev.lock` | Hash-pinned development bağımlılıkları |
| `docker/Dockerfile.prod` | Üretim imajı (multi-stage, ~500MB) |
| `docker-compose.yml` | Yerel / production compose |
| `docker-compose.test.yml` | Test ortamı compose |

---

## 10. Sonraki Adımlar

1. [ ] GitHub deposunu oluştur ve kodu push'la
2. [ ] GitHub Secrets'leri ekle (`STAGING_HOST`, `DEPLOY_USER`, `DEPLOY_SSH_KEY`)
3. [ ] Branch protection rules'ını etkinleştir
4. [ ] İlk PR'ı aç ve CI'nin yeşil geçtiğini doğrula
5. [ ] main'e merge yap, docker imajının GHCR'ye push'landığını kontrol et
6. [ ] Staging deploy'unun çalışıp çalışmadığını test et

---

**CI/CD boru hattı artık hazır.** İlk push'un ardından GitHub Actions sekmesinden ilerlemeyi takip edebilirsiniz.
