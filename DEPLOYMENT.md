# TOPRAK Tarım Platformu — Production Deployment Runbook
# =========================================================

## 📋 Pre-Deployment Checklist

- [ ] Git branch'i `main` veya `production` olduğundan emin ol
- [ ] Tüm testler geçti: `pytest tests/ --cov=app`
- [ ] CI/CD pipeline başarılı
- [ ] Environment variables (.env.prod) hazırlandı
- [ ] SSL/TLS sertifikaları hazırlandı (Let's Encrypt)
- [ ] Veritabanı yedeklemesi alındı
- [ ] Backup restore plan test edildi
- [ ] Load test sonuçlarına bakıldı
- [ ] Security scan raporları incelendi

---

## 🚀 Deployment Adımları

### 1. Server Setup (First-Time Only)

```bash
# SSH ile sunucuya bağlan
ssh deploy@your-server.com

# Proje dizini oluştur
mkdir -p /opt/tarimplatform
cd /opt/tarimplatform

# Docker ve Docker Compose kurulu mu kontrol et
docker --version
docker-compose --version

# Git repository'yi klonla
git clone https://github.com/your-org/tarimplatform.git .
```

### 2. Environment Setup

```bash
# Production .env dosyasını hazırla
cp .env.prod .env.production

# Sayfayı aç ve değişkenleri güncelle
nano .env.production

# Kontrol et: SECRET_KEY, REDIS_PASSWORD, CORS_ORIGINS, SMTP_* vb.
```

### 3. SSL/TLS Certificates

```bash
# Let's Encrypt ile sertifika al (first-time)
docker run --rm -it -v /letsencrypt:/etc/letsencrypt \
  certbot/certbot certonly --standalone \
  -d yourdomain.com -d www.yourdomain.com \
  --email admin@yourdomain.com

# Sertifikaları docker/ssl klasörüne kopyala
sudo cp /letsencrypt/live/yourdomain.com/fullchain.pem docker/ssl/cert.pem
sudo cp /letsencrypt/live/yourdomain.com/privkey.pem docker/ssl/key.pem
sudo cp /letsencrypt/live/yourdomain.com/chain.pem docker/ssl/chain.pem

# DH parameter generate et (ilk kez, ~1-2 dk sürer)
openssl dhparam -out docker/ssl/dhparam.pem 2048

# Permissions
sudo chown -R deploy:deploy docker/ssl
chmod 400 docker/ssl/*.pem
```

### 4. Database Preparation

```bash
# Development'dan production verisini migrate et (varsa)
# UYARI: Bu step destructive olabilir — yedekle!

# MongoDB index'lerini optimize et
docker-compose -f docker-compose.prod.yml exec api python scripts/optimize_db.py

# Seed data ekle (opsiyonel — SADECE demo/staging, prod'da calistirma)
# Varsayilan hedef (Config.MONGO_DB_NAME) korunur: script uretim DB'sine yazmayi reddeder.
# Veri SILMEZ, ayni kayitlari idir (upsert) -> tekrar calistirilabilir.
docker-compose -f docker-compose.prod.yml exec api python scripts/seed_sample_data.py --db tarim_demo
```

> **Seed güvenliği:** `scripts/seed_sample_data.py` idempotenttir (upsert) ve hiçbir
> koleksiyonu `delete_many({})` ile boşaltmaz. Gerçek üretim veritabanına
> (`Config.MONGO_DB_NAME`) yazmayı reddeder ve çıkış kodu `2` ile durur. Bu yüzden
> yukarıdaki komutta `--db` ile **demo/staging** veritabanı adı zorunludur; `--db`
> verilmezse script güvenlik gereği hiçbir şey yazmaz. Kullanılan şema üretim
> şemasıyla birebir aynıdır (`password_hash`, `email_verified`,
> `device_token_hash`, `authorized`), dolayısıyla üretilen kayıtlar gerçekten
> giriş yapabilir ve cihazlar heartbeat gönderebilir.

### 5. Docker Build & Push (Optional - if using registry)

```bash
# Local build
docker build -f docker/Dockerfile.prod -t tarim-api:latest .

# Registry'ye push (opsiyonel)
docker tag tarim-api:latest your-registry.com/tarim-api:latest
docker push your-registry.com/tarim-api:latest
```

### 6. Start Services

```bash
# Production compose dosyasını kullan
docker-compose -f docker-compose.prod.yml up -d --build

# Kontrol et
docker-compose -f docker-compose.prod.yml ps

# Log'ları izle
docker-compose -f docker-compose.prod.yml logs -f api
```

### 7. Verify Deployment

```bash
# Health check
curl https://yourdomain.com/health

# API endpoint testi
curl https://yourdomain.com/api/admin/stats

# SSL certificate kontrol
curl -I https://yourdomain.com | grep "HTTP"

# Performance check
curl -w "Response time: %{time_total}s\n" https://yourdomain.com
```

---

## 🔄 Updates & Maintenance

### Zero-Downtime Deployment (Blue-Green)

```bash
# 1. Yeni container'ı parallel çalıştır
docker-compose -f docker-compose.prod.yml pull
docker-compose -f docker-compose.prod.yml up -d --no-deps api

# 2. Health check
sleep 5
docker-compose -f docker-compose.prod.yml exec api curl localhost:8000/health

# 3. Tests
docker-compose -f docker-compose.prod.yml exec api pytest tests/test_smoke.py

# 4. Nginx konfigürasyonunu güncelle (varsa)
docker-compose -f docker-compose.prod.yml exec nginx nginx -s reload

# 5. Old container'ı durdur
docker-compose -f docker-compose.prod.yml down
```

### Daily Backups

```bash
# Manual backup
docker-compose -f docker-compose.prod.yml exec api python scripts/backup_manager.py

# Veya APScheduler otomatik olarak yapacak (günde 2:00 UTC)
# Kontrol et:
docker-compose -f docker-compose.prod.yml logs api | grep "backup"
```

### Restore from Backup

```bash
# En son backup'ı bul
ls -lt backups/mongo/ | head -5

# Restore et
docker-compose -f docker-compose.prod.yml exec api \
  python -c "from scripts.backup_manager import BackupManager; \
  BackupManager.restore_mongodb('mongo_YYYYMMDD_HHMMSS.tar.gz')"
```

---

## 📊 Monitoring & Alerts

### Logs

```bash
# Real-time logs
docker-compose -f docker-compose.prod.yml logs -f api

# Error logs (last 100 lines)
docker-compose -f docker-compose.prod.yml logs --tail=100 api | grep ERROR

# Specific date range
docker-compose -f docker-compose.prod.yml logs api --since 2026-09-01 --until 2026-09-02
```

### Performance Metrics

```bash
# Container stats
docker stats tarim-api tarim-mongo tarim-redis

# Disk usage
docker system df

# Network latency
docker-compose -f docker-compose.prod.yml exec api ping -c 4 mongo
docker-compose -f docker-compose.prod.yml exec api ping -c 4 redis
```

### Prometheus Metrics (if enabled)

```bash
# Access Prometheus
curl http://localhost:9090/metrics

# Grafana dashboard
# URL: http://your-server:3000 (admin / ${GRAFANA_ADMIN_PASSWORD})
```

---

## 🚨 Troubleshooting

### Container Won't Start

```bash
# Logs kontrol et
docker-compose -f docker-compose.prod.yml logs api | tail -50

# Environment variables kontrol et
docker-compose -f docker-compose.prod.yml exec api env | grep FLASK

# Permissions kontrol et
docker-compose -f docker-compose.prod.yml exec api ls -la /app
```

### Database Connection Issues

```bash
# MongoDB connection test
docker-compose -f docker-compose.prod.yml exec api python -c \
  "from pymongo import MongoClient; \
  client = MongoClient('mongodb://mongo:27017/'); \
  print('MongoDB OK' if client.server_info() else 'MongoDB FAIL')"

# Redis connection test
docker-compose -f docker-compose.prod.yml exec api python -c \
  "import redis; \
  r = redis.from_url('redis://redis:6379/0'); \
  print('Redis OK' if r.ping() else 'Redis FAIL')"
```

### Out of Memory

```bash
# Container memory limit
docker stats tarim-api --no-stream

# Increase limit in docker-compose.prod.yml
# deploy:
#   resources:
#     limits:
#       memory: 2G

# Restart
docker-compose -f docker-compose.prod.yml down
docker-compose -f docker-compose.prod.yml up -d
```

### SSL Certificate Renewal

```bash
# 30 gün önce otomatik uyarı alırsınız
# Manual renewal:
docker run --rm -it -v /letsencrypt:/etc/letsencrypt \
  certbot/certbot renew --standalone

# Yeni sertifikayı deploy'a kopyala ve Nginx'i reload et
sudo cp /letsencrypt/live/yourdomain.com/fullchain.pem docker/ssl/cert.pem
sudo cp /letsencrypt/live/yourdomain.com/privkey.pem docker/ssl/key.pem
docker-compose -f docker-compose.prod.yml exec nginx nginx -s reload
```

---

## 📋 Rollback Procedure

Eğer deploy başarısız olursa:

```bash
# Son çalışan image'ı bul
docker images | grep tarim-api

# Eski image'ı çalıştır
docker-compose -f docker-compose.prod.yml pull <old_image_tag>
docker-compose -f docker-compose.prod.yml up -d --no-deps api

# Veya git'ten eski commit'e git
git log --oneline | head -10
git checkout <commit_hash>
docker-compose -f docker-compose.prod.yml up -d --build

# Kontrol et
docker-compose -f docker-compose.prod.yml exec api curl localhost:8000/health
```

---

## 📞 Escalation

| Problem | Owner | Slack Channel |
|---------|-------|--------------|
| App crashes | @backend-team | #deployments |
| Database down | @dba-team | #database |
| SSL issues | @devops-team | #infra |
| Performance degradation | @performance-team | #performance |

---

## 📝 Post-Deployment

- [ ] Slack'te team'ı notifiye et (#deployments)
- [ ] Metrics'ı izle (24 saat)
- [ ] User feedback topla
- [ ] Logs'ları kontrol et (errors/warnings)
- [ ] Database size ve disk space kontrol et
- [ ] Backup'ın başarılı olduğunu doğrula
