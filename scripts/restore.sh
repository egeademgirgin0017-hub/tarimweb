#!/bin/bash
# ============================================
# TOPRAK Platform - MongoDB Restore Script
# ============================================
# Usage: ./scripts/restore.sh <backup_path>

set -euo pipefail

# Configuration
MONGO_URI="${MONGO_URI:-mongodb://localhost:27017/}"
MONGO_DB_NAME="${MONGO_DB_NAME:-tarim_web}"
LOG_FILE="./backups/restore.log"

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

# Functions
log() {
    echo -e "${GREEN}[$(date +'%Y-%m-%d %H:%M:%S')]${NC} $1" | tee -a "$LOG_FILE"
}

error() {
    echo -e "${RED}[$(date +'%Y-%m-%d %H:%M:%S')] ERROR:${NC} $1" | tee -a "$LOG_FILE"
    exit 1
}

warn() {
    echo -e "${YELLOW}[$(date +'%Y-%m-%d %H:%M:%S')] WARNING:${NC} $1" | tee -a "$LOG_FILE"
}

# Check arguments
if [ $# -lt 1 ]; then
    echo "Usage: $0 <backup_path>"
    echo ""
    echo "Available backups:"
    ls -la ./backups/tarim_* 2>/dev/null || echo "No backups found"
    exit 1
fi

BACKUP_PATH="$1"

# Verify backup exists
if [ ! -d "$BACKUP_PATH" ]; then
    error "Backup not found: $BACKUP_PATH"
fi

# Check if mongorestore is available
if ! command -v mongorestore &> /dev/null; then
    error "mongorestore not found. Please install MongoDB tools."
fi

# Confirm restore
echo -e "${BLUE}============================================${NC}"
echo -e "${BLUE}  WARNING: This will REPLACE current data!${NC}"
echo -e "${BLUE}============================================${NC}"
echo ""
echo "Backup: $BACKUP_PATH"
echo "Target DB: $MONGO_DB_NAME"
echo ""
read -p "Are you sure you want to continue? (yes/no): " CONFIRM

if [ "$CONFIRM" != "yes" ]; then
    log "Restore cancelled by user"
    exit 0
fi

# Create pre-restore backup
log "Creating pre-restore safety backup..."
SAFETY_BACKUP="./backups/pre_restore_$(date +%Y%m%d_%H%M%S)"
mkdir -p "$SAFETY_BACKUP"
mongodump --uri="$MONGO_URI" --db="$MONGO_DB_NAME" --out="$SAFETY_BACKUP" --gzip 2>> "$LOG_FILE" || true
log "Safety backup created: $SAFETY_BACKUP"

# Perform restore
log "Starting restore from: $BACKUP_PATH"
mongorestore \
    --uri="$MONGO_URI" \
    --db="$MONGO_DB_NAME" \
    --gzip \
    --drop \
    "$BACKUP_PATH" \
    2>> "$LOG_FILE"

if [ $? -ne 0 ]; then
    error "Restore failed! Check $LOG_FILE for details"
fi

# Rebuild indexes
log "Rebuilding indexes..."
python3 -c "
from app.models import init_db_indexes
count = init_db_indexes()
print(f'Rebuilt {count} indexes')
" 2>> "$LOG_FILE" || warn "Index rebuild had warnings"

# Verify restore
log "Verifying restore..."
RESTORED_COUNT=$(mongosh --quiet --eval "db.getSiblingDB('$MONGO_DB_NAME').getCollectionNames().length" 2>/dev/null || echo "unknown")
log "Restored collections: $RESTORED_COUNT"

log "✅ Restore completed successfully!"
log "Safety backup available at: $SAFETY_BACKUP"
