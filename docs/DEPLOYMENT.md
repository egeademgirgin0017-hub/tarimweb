# Deployment Guide

## Gereksinimler

- Python 3.10+ (geliştirme) / Docker 20.10+ (üretim)
- Docker Compose 2.0+
- MongoDB 7+ ve Redis 7+ (Docker container önerilir)

## 1. Lokal Kurulum

```bash
# Repo klonlama
git clone https://github.com/egeademgirgin0017-hub/tarimweb.git
cd tarimweb

# Sanal ortam
python -m venv venv
# Windows: venv\Scripts\activate   |   Linux/macOS: source venv/bin/activate

pip install -r requirements.txt
pip install -r requirements-dev.txt   # test/lint araçları

# Ortam değişkenleri
cp .env.example .env
# .env dosyasını düzenle (SECRET_KEY, MONGO_URI, REDIS_URL, ...)
```

### Servisleri başlatma

```bash
# 1) MongoDB + Redis (Docker)
docker run -d --name tarim-mongo -p 27017:27017 mongo:7
docker run -d --name tarim-redis -p 6379:6379 redis:7-alpine

# 2) Flask uygulaması (tek entry-point; port 8090 — GUNICORN_BIND ile değişir)
gunicorn -c docker/gunicorn.conf.py wsgi:app
# Sağlık kontrolü
curl http://localhost:8090/health
```

## 2. Docker (Üretim)

```bash
docker compose -f docker-compose.prod.yml up -d --build
docker compose -f docker-compose.prod.yml ps
docker compose -f docker-compose.prod.yml logs -f app
```

## 3. CI/CD (GitHub Actions)

- `ci.yml` iş akışı: lint (flake8/black/isort) → test (Mongo+Redis servisleriyle) → bandit → Docker build & push (ghcr.io) → deploy.
- Tüm GitHub Actions referansları immutable commit SHA ile pinlidir; tag güncellemeleri manuel ve incelenerek yapılmalıdır.
- Production imajı Buildx ile `sbom: true` ve `provenance: true` attestation'larıyla GHCR'a yayınlanır.
- **Otomatik deploy** için repoda aşağıdaki GitHub Secrets tanımlayın:
  - `DEPLOY_HOST` — sunucu IP/adresi (örn. `185.199.108.153`)
  - `DEPLOY_USER` — SSH kullanıcısı (örn. `deploy`)
  - `DEPLOY_SSH_KEY` — sunucuya erişim için özel anahtar
  - `SLACK_WEBHOOK` — (opsiyonel) deploy bildirimi

Secrets tanımlı değilse deploy adımı otomatik atlanır (build yine çalışır).

## 4. Yedekleme (Otomasyon)

```bash
# Manuel
./scripts/backup.sh daily          # Yedek al
./scripts/restore.sh ./backups/daily/tarim_web_*.gz   # Geri yükle

# Cron (günde 03:30, haftada Pazar 04:00)
crontab -e
30 3 * * *  cd /opt/tarimplatform && ./scripts/backup.sh daily >> logs/backup.log 2>&1
0  4 * * 0  cd /opt/tarimplatform && ./scripts/backup.sh weekly >> logs/backup.log 2>&1
```

Ayrıca `scripts/backup.py` ile Python tarafında, yedeklerin belirli bir
kotada tutulmasını da yapılandırabilirsiniz (bkz. `scripts/backup.py --help`).

## 5. Monitoring

```bash
# Uygulama sağlığı
curl http://localhost:8090/health
curl http://localhost:8090/health/detailed

# Prometheus metrikleri
curl http://localhost:8090/metrics

# Admin paneli
# Tarayıcı:  http://SUNUCU:/admin/dashboard
```

## 6. Tarayıcı / Nginx (SSL)

- `SESSION_COOKIE_SECURE=true` ve `FORCE_HTTPS=true` yapın.
- Let's Encrypt (certbot) ile otomatik SSL sertifikası önerilir.
- `TRUST_PROXY=true` ayarını Nginx arkasında açtığınızdan emin olun.

## 7. Yeni Sürüm Yayınlama

```bash
git checkout main && git pull
git tag vX.Y.Z && git push origin vX.Y.Z
# Build + deploy, ci.yml tarafından otomatik tetiklenir
```