#!/usr/bin/env bash
# TOPRAK — MongoDB Otomatik Yedekleme (üretim / VPS)
#
# Kullanım:    bash scripts/backup_mongo.sh
# Cron önerisi (her gece 03:00, son 14 yedeği tutar):
#   crontab -e
#   0 3 * * * cd /root/toprak && bash scripts/backup_mongo.sh >> backups/cron.log 2>&1
set -euo pipefail
cd "$(dirname "$0")/.."

BACKUP_DIR="backups"
KEEP=14
mkdir -p "$BACKUP_DIR"

# .env'den MONGO_USER / MONGO_PASSWORD / MONGO_DB_NAME oku
set -a; source .env 2>/dev/null || true; set +a

STAMP=$(date +%Y%m%d_%H%M%S)
OUT="$BACKUP_DIR/mongo_$STAMP.gz"

docker exec toprak-mongo mongodump \
  -u "${MONGO_USER:-toprak}" -p "${MONGO_PASSWORD:?MONGO_PASSWORD .env dosyasinda olmali}" \
  --authenticationDatabase admin \
  --db "${MONGO_DB_NAME:-tarim_web}" \
  --archive | gzip > "$OUT"

# Son KEEP adet yedek dışını sil
ls -1t "$BACKUP_DIR"/mongo_*.gz 2>/dev/null | tail -n +$((KEEP + 1)) | xargs -r rm --

echo "Yedek tamam: $OUT ($(du -h "$OUT" | cut -f1))"
