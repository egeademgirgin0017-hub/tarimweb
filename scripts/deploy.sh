#!/bin/bash
# ============================================
# TOPRAK Platform - Deployment Script
# ============================================
# Usage: ./scripts/deploy.sh [staging|production]

set -euo pipefail

# Configuration
ENVIRONMENT="${1:-staging}"
COMPOSE_FILE="docker-compose.prod.yml"
PROJECT_NAME="tarim"
DEPLOY_DIR="/opt/tarim"
BACKUP_BEFORE_DEPLOY="${BACKUP_BEFORE_DEPLOY:-true}"

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

# Functions
log() {
    echo -e "${GREEN}[$(date +'%Y-%m-%d %H:%M:%S')]${NC} $1"
}

error() {
    echo -e "${RED}[$(date +'%Y-%m-%d %H:%M:%S')] ERROR:${NC} $1"
    exit 1
}

warn() {
    echo -e "${YELLOW}[$(date +'%Y-%m-%d %H:%M:%S')] WARNING:${NC} $1"
}

# ============================================
# PRE-DEPLOYMENT CHECKS
# ============================================
echo -e "${BLUE}============================================${NC}"
echo -e "${BLUE}  Deploying to: ${ENVIRONMENT}${NC}"
echo -e "${BLUE}============================================${NC}"
echo ""

# Check environment
if [ "$ENVIRONMENT" != "staging" ] && [ "$ENVIRONMENT" != "production" ]; then
    error "Invalid environment. Use 'staging' or 'production'"
fi

# Check if running as root (should not be)
if [ "$EUID" -eq 0 ]; then
    warn "Running as root is not recommended for security"
fi

# Check required commands
for cmd in docker docker-compose git; do
    if ! command -v $cmd &> /dev/null; then
        error "$cmd is required but not installed"
    fi
done

# Check .env file exists
if [ ! -f ".env" ]; then
    error ".env file not found. Copy .env.example and configure it."
fi

# Validate required environment variables
log "Validating environment variables..."
source .env

REQUIRED_VARS=("SECRET_KEY" "MONGO_ROOT_PASSWORD")
for var in "${REQUIRED_VARS[@]}"; do
    if [ -z "${!var:-}" ]; then
        error "Required variable $var is not set"
    fi
done

# Check SECRET_KEY strength
if [ ${#SECRET_KEY} -lt 32 ]; then
    warn "SECRET_KEY is shorter than 32 characters"
fi

# ============================================
# BACKUP BEFORE DEPLOY
# ============================================
if [ "$BACKUP_BEFORE_DEPLOY" = "true" ]; then
    log "Creating pre-deployment backup..."
    if [ -f "scripts/backup.sh" ]; then
        bash scripts/backup.sh pre-deploy || warn "Backup failed, continuing anyway"
    else
        warn "Backup script not found, skipping"
    fi
fi

# ============================================
# PULL LATEST CODE
# ============================================
log "Pulling latest code..."
git fetch origin
git checkout "$(git rev-parse --abbrev-ref HEAD)"
git pull origin "$(git rev-parse --abbrev-ref HEAD)"

# ============================================
# BUILD AND DEPLOY
# ============================================
log "Building Docker images..."
docker compose -f "$COMPOSE_FILE" -p "$PROJECT_NAME" build --no-cache

log "Running database migrations (if any)..."
# Add migration commands here if needed

log "Starting services..."
docker compose -f "$COMPOSE_FILE" -p "$PROJECT_NAME" up -d --remove-orphans

# ============================================
# POST-DEPLOYMENT CHECKS
# ============================================
log "Waiting for services to start..."
sleep 10

# Health check
log "Running health checks..."
MAX_RETRIES=10
RETRY_COUNT=0

while [ $RETRY_COUNT -lt $MAX_RETRIES ]; do
    HTTP_STATUS=$(curl -s -o /dev/null -w "%{http_code}" http://localhost:8000/health 2>/dev/null || echo "000")
    
    if [ "$HTTP_STATUS" = "200" ]; then
        log "✅ Health check passed"
        break
    fi
    
    RETRY_COUNT=$((RETRY_COUNT + 1))
    warn "Health check failed (attempt $RETRY_COUNT/$MAX_RETRIES), retrying in 5s..."
    sleep 5
done

if [ $RETRY_COUNT -eq $MAX_RETRIES ]; then
    error "Health check failed after $MAX_RETRIES attempts"
fi

# Check all containers are running
log "Checking container status..."
RUNNING_CONTAINERS=$(docker compose -f "$COMPOSE_FILE" -p "$PROJECT_NAME" ps --format json | grep -c '"State":"running"' || echo "0")
TOTAL_CONTAINERS=$(docker compose -f "$COMPOSE_FILE" -p "$PROJECT_NAME" ps --format json | grep -c '"Name"' || echo "0")

log "Running containers: $RUNNING_CONTAINERS/$TOTAL_CONTAINERS"

# ============================================
# CLEANUP
# ============================================
log "Cleaning up old images..."
docker image prune -af --filter "until=168h" 2>/dev/null || true

# ============================================
# NOTIFICATION
# ============================================
echo ""
echo -e "${BLUE}============================================${NC}"
echo -e "${GREEN}  Deployment Complete!${NC}"
echo -e "${BLUE}============================================${NC}"
echo ""
echo -e "Environment: ${YELLOW}$ENVIRONMENT${NC}"
echo -e "Containers: ${YELLOW}$RUNNING_CONTAINERS/$TOTAL_CONTAINERS running${NC}"
echo -e "Health: ${GREEN}✅ OK${NC}"
echo ""

# Send notification (if configured)
if [ -n "${SLACK_WEBHOOK_URL:-}" ]; then
    curl -X POST "$SLACK_WEBHOOK_URL" \
        -H "Content-Type: application/json" \
        -d "{\"text\": \"✅ Deployment to $ENVIRONMENT completed successfully\"}" \
        2>/dev/null || true
fi

if [ -n "${DISCORD_WEBHOOK_URL:-}" ]; then
    curl -X POST "$DISCORD_WEBHOOK_URL" \
        -H "Content-Type: application/json" \
        -d "{\"content\": \"✅ Deployment to $ENVIRONMENT completed successfully\"}" \
        2>/dev/null || true
fi
