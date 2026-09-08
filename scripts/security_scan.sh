#!/bin/bash
# Security scanning script
# Runs Bandit, Safety, and Trivy scans

set -euo pipefail

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

REPORT_DIR="./security_reports"
TIMESTAMP=$(date +%Y%m%d_%H%M%S)

log_info() { echo -e "${GREEN}[INFO]${NC} $1"; }
log_warn() { echo -e "${YELLOW}[WARN]${NC} $1"; }
log_error() { echo -e "${RED}[ERROR]${NC} $1"; }
log_section() { echo -e "\n${BLUE}=== $1 ===${NC}"; }

mkdir -p "${REPORT_DIR}"

log_info "Guvenlik taramasi baslatildi: ${TIMESTAMP}"

# 1. Bandit - Python security linter
log_section "Bandit Taramasi (Python Guvenlik)"
if command -v bandit &> /dev/null; then
    bandit -r app/ -f json -o "${REPORT_DIR}/bandit_${TIMESTAMP}.json" || true
    bandit -r app/ -ll || log_warn "Bandit dusuk/orta seviye sorunlar buldu"
    log_info "Bandit raporu: ${REPORT_DIR}/bandit_${TIMESTAMP}.json"
else
    log_warn "Bandit kurulu degil. Kurulum: pip install bandit"
fi

# 2. Safety - Dependency vulnerability check
log_section "Safety Taramasi (Bagimlik Guvenligi)"
if command -v safety &> /dev/null; then
    safety check --json --output "${REPORT_DIR}/safety_${TIMESTAMP}.json" || true
    safety check || log_warn "Safety guvenlik acigi buldu"
    log_info "Safety raporu: ${REPORT_DIR}/safety_${TIMESTAMP}.json"
else
    log_warn "Safety kurulu degil. Kurulum: pip install safety"
fi

# 3. Trivy - Container vulnerability scan
log_section "Trivy Taramasi (Docker Image Guvenligi)"
if command -v trivy &> /dev/null; then
    trivy image --format json --output "${REPORT_DIR}/trivy_${TIMESTAMP}.json" tarimplatform:latest || true
    trivy image tarimplatform:latest || log_warn "Trivy guvenlik acigi buldu"
    log_info "Trivy raporu: ${REPORT_DIR}/trivy_${TIMESTAMP}.json"
else
    log_warn "Trivy kurulu degil. Kurulum: https://trivy.dev"
fi

# 4. Secret detection
log_section "Secret Detection"
if command -v detect-secrets &> /dev/null; then
    detect-secrets scan --all-files --exclude-files '\.git/' > "${REPORT_DIR}/secrets_${TIMESTAMP}.json" 2>/dev/null || true
    log_info "Secret taramasi tamamlandi"
else
    log_warn "detect-secrets kurulu degil. Kurulum: pip install detect-secrets"
fi

# 5. Check for common security issues
log_section "Manuel Guvenlik Kontrolleri"

# Check for hardcoded secrets
log_info "Sifre/secret araniyor..."
if grep -r "password\|secret\|api_key\|token" --include="*.py" app/ | grep -v "os.getenv\|config\|environ\|# " | head -5; then
    log_warn "Olasi sifre/secret buluyor - manual kontrol onerilir"
else
    log_info "Temiz - sifre/secret bulunamadi"
fi

# Check for debug mode
log_info "Debug modu kontrol ediliyor..."
if grep -r "DEBUG\s*=\s*True\|debug\s*=\s*True" --include="*.py" app/ | head -3; then
    log_warn "Debug modu acik olabilir"
else
    log_info "Temiz"
fi

# Summary
log_section "Tarama Ozeti"
log_info "Raporlar: ${REPORT_DIR}/"
ls -lh "${REPORT_DIR}/" 2>/dev/null || true

log_info "Guvenlik taramasi tamamlandi!"
