# Deployment Guide

## Gereksinimler

- Docker 20.10+
- Docker Compose 2.0+

## Kurulum

```bash
# Repo klonlama
git clone https://github.com/egeademgirgin0017-hub/tarimweb.git
cd tarimweb

# Ortam değişkenleri
cp .env.example .env
# .env dosyasını düzenle

# Başlat
./scripts/deploy.sh
```

## Yedekleme

```bash
# MongoDB yedekleme
docker exec tarimplatform_mongo_1 mongodump --out /data/backup

# Geri yükleme
docker exec tarimplatform_mongo_1 mongorestore /data/backup
```

## Monitoring

```bash
# Logları izle
docker-compose -f docker/docker-compose.yml logs -f

# Servis durumu
docker-compose -f docker/docker-compose.yml ps
```

## SSL

Let's Encrypt ile otomatik SSL için certbot ekleyin.
