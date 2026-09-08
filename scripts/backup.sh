#!/bin/bash
# MongoDB Backup Script
# Usage: ./scripts/backup.sh [daily|weekly|monthly]

set -euo pipefail

# Configuration
BACKUP_DIR="${BACKUP_DIR:-./backups}"
MONGO_URI="${MONGO_URI:-mongodb://localhost:27017/}"
MONGO_DB_NAME="${MONGO_DB_NAME:-tarim_web}"
RETENTION_DAYS="${RETENTION_DAYS:-30}"
TIMESTAMP=$(date +%Y%m%d_%H%M%S)
BACKUP_TYPE="${1:-daily}"

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

log_info() {
    echo -e "${GREEN}[INFO]${NC} $(date '+%Y-%m-%d %H:%M:%S') - $1"
}

log_warn() {
    echo -e "${YELLOW}[WARN]${NC} $(date '+%Y-%m-%d %H:%M:%S') - $1"
}

log_error() {
    echo -e "${RED}[ERROR]${NC} $(date '+%Y-%m-%d %H:%M:%S') - $1"
}

# Create backup directory
mkdir -p "${BACKUP_DIR}/${BACKUP_TYPE}"

# Backup filename
BACKUP_FILE="${BACKUP_DIR}/${BACKUP_TYPE}/${MONGO_DB_NAME}_${TIMESTAMP}.gz"

log_info "MongoDB yedekleme baslatildi..."
log_info "Veritabani: ${MONGO_DB_NAME}"
log_info "Dosya: ${BACKUP_FILE}"

# Perform backup
if mongodump --uri="${MONGO_URI}" --db="${MONGO_DB_NAME}" --archive="${BACKUP_FILE}" --gzip; then
    log_info "Yedekleme basarili!"
    
    # Get backup size
    BACKUP_SIZE=$(du -h "${BACKUP_FILE}" | cut -f1)
    log_info "Yedek boyutu: ${BACKUP_SIZE}"
    
    # Create checksum
    sha256sum "${BACKUP_FILE}" > "${BACKUP_FILE}.sha256"
    log_info "Checksum olusturuldu"
else
    log_error "Yedekleme basarisiz!"
    exit 1
fi

# Cleanup old backups
log_info "Eski yedekler temizleniyor (${RETENTION_DAYS} gun)..."
find "${BACKUP_DIR}" -name "*.gz" -mtime +${RETENTION_DAYS} -delete
find "${BACKUP_DIR}" -name "*.sha256" -mtime +${RETENTION_DAYS} -delete

# List current backups
log_info "Mevcut yedekler:"
ls -lh "${BACKUP_DIR}/${BACKUP_TYPE}/" 2>/dev/null || true

log_info "Yedekleme islemi tamamlandi!"
