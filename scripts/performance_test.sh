#!/bin/bash
# ============================================
# TOPRAK Platform - Performance Test Script
# ============================================
# Quick performance benchmarks

set -euo pipefail

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

HOST="${1:-http://localhost:8000}"
RESULTS_FILE="performance_results_$(date +%Y%m%d_%H%M%S).json"

echo -e "${BLUE}============================================${NC}"
echo -e "${BLUE}  TOPRAK Platform Performance Test${NC}"
echo -e "${BLUE}============================================${NC}"
echo ""
echo -e "Target: ${YELLOW}$HOST${NC}"
echo ""

# Initialize results
echo "{" > "$RESULTS_FILE"
echo "  \"timestamp\": \"$(date -u +%Y-%m-%dT%H:%M:%SZ)\"," >> "$RESULTS_FILE"
echo "  \"target\": \"$HOST\"," >> "$RESULTS_FILE"
echo "  \"tests\": {" >> "$RESULTS_FILE"

# ============================================
# TEST 1: Health Check Response Time
# ============================================
echo -e "${YELLOW}[1/5] Health Check Response Time...${NC}"

HEALTH_TIMES=()
for i in {1..10}; do
    START=$(date +%s%N)
    curl -s -o /dev/null "$HOST/health"
    END=$(date +%s%N)
    ELAPSED=$(( (END - START) / 1000000 ))
    HEALTH_TIMES+=($ELAPSED)
done

# Calculate average
HEALTH_AVG=0
for t in "${HEALTH_TIMES[@]}"; do
    HEALTH_AVG=$((HEALTH_AVG + t))
done
HEALTH_AVG=$((HEALTH_AVG / ${#HEALTH_TIMES[@]}))

echo -e "${GREEN}✓ Health check average: ${HEALTH_AVG}ms${NC}"

echo "    \"health_check\": {" >> "$RESULTS_FILE"
echo "      \"avg_ms\": $HEALTH_AVG," >> "$RESULTS_FILE"
echo "      \"min_ms\": $(printf '%s\n' "${HEALTH_TIMES[@]}" | sort -n | head -1)," >> "$RESULTS_FILE"
echo "      \"max_ms\": $(printf '%s\n' "${HEALTH_TIMES[@]}" | sort -n | tail -1)" >> "$RESULTS_FILE"
echo "    }," >> "$RESULTS_FILE"

# ============================================
# TEST 2: Concurrent Requests
# ============================================
echo -e "${YELLOW}[2/5] Concurrent Requests (50 parallel)...${NC}"

CONCURRENT_START=$(date +%s%N)
seq 50 | xargs -P 50 -I {} curl -s -o /dev/null "$HOST/health"
CONCURRENT_END=$(date +%s%N)
CONCURRENT_ELAPSED=$(( (CONCURRENT_END - CONCURRENT_START) / 1000000 ))

echo -e "${GREEN}✓ 50 concurrent requests: ${CONCURRENT_ELAPSED}ms${NC}"

echo "    \"concurrent_50\": {" >> "$RESULTS_FILE"
echo "      \"total_ms\": $CONCURRENT_ELAPSED," >> "$RESULTS_FILE"
echo "      \"avg_per_request_ms\": $((CONCURRENT_ELAPSED / 50))" >> "$RESULTS_FILE"
echo "    }," >> "$RESULTS_FILE"

# ============================================
# TEST 3: Static File Serving
# ============================================
echo -e "${YELLOW}[3/5] Static File Serving...${NC}"

STATIC_START=$(date +%s%N)
curl -s -o /dev/null "$HOST/static/css/main.css"
STATIC_END=$(date +%s%N)
STATIC_ELAPSED=$(( (STATIC_END - STATIC_START) / 1000000 ))

echo -e "${GREEN}✓ Static file response: ${STATIC_ELAPSED}ms${NC}"

echo "    \"static_file\": {" >> "$RESULTS_FILE"
echo "      \"response_ms\": $STATIC_ELAPSED" >> "$RESULTS_FILE"
echo "    }," >> "$RESULTS_FILE"

# ============================================
# TEST 4: API Endpoint (if authenticated)
# ============================================
echo -e "${YELLOW}[4/5] API Endpoint Response...${NC}"

API_START=$(date +%s%N)
API_STATUS=$(curl -s -o /dev/null -w "%{http_code}" "$HOST/api/weather/current?city=Istanbul")
API_END=$(date +%s%N)
API_ELAPSED=$(( (API_END - API_START) / 1000000 ))

echo -e "${GREEN}✓ API response (${API_STATUS}): ${API_ELAPSED}ms${NC}"

echo "    \"api_endpoint\": {" >> "$RESULTS_FILE"
echo "      \"status\": $API_STATUS," >> "$RESULTS_FILE"
echo "      \"response_ms\": $API_ELAPSED" >> "$RESULTS_FILE"
echo "    }," >> "$RESULTS_FILE"

# ============================================
# TEST 5: Throughput (Requests per Second)
# ============================================
echo -e "${YELLOW}[5/5] Throughput Test (10 seconds)...${NC}"

REQUEST_COUNT=0
TEST_DURATION=10
START_TIME=$(date +%s)

while [ $(( $(date +%s) - START_TIME )) -lt $TEST_DURATION ]; do
    curl -s -o /dev/null "$HOST/health" &
    REQUEST_COUNT=$((REQUEST_COUNT + 1))
done

wait

END_TIME=$(date +%s)
ACTUAL_DURATION=$((END_TIME - START_TIME))
RPS=$((REQUEST_COUNT / ACTUAL_DURATION))

echo -e "${GREEN}✓ Throughput: ${RPS} requests/second${NC}"

echo "    \"throughput\": {" >> "$RESULTS_FILE"
echo "      \"total_requests\": $REQUEST_COUNT," >> "$RESULTS_FILE"
echo "      \"duration_seconds\": $ACTUAL_DURATION," >> "$RESULTS_FILE"
echo "      \"requests_per_second\": $RPS" >> "$RESULTS_FILE"
echo "    }" >> "$RESULTS_FILE"

# ============================================
# SUMMARY
# ============================================
echo "  }," >> "$RESULTS_FILE"
echo "  \"summary\": {" >> "$RESULTS_FILE"
echo "    \"health_check_grade\": \"$([ $HEALTH_AVG -lt 100 ] && echo "A" || [ $HEALTH_AVG -lt 500 ] && echo "B" || echo "C")\"," >> "$RESULTS_FILE"
echo "    \"throughput_grade\": \"$([ $RPS -gt 1000 ] && echo "A" || [ $RPS -gt 500 ] && echo "B" || echo "C")\"" >> "$RESULTS_FILE"
echo "  }" >> "$RESULTS_FILE"
echo "}" >> "$RESULTS_FILE"

echo ""
echo -e "${BLUE}============================================${NC}"
echo -e "${GREEN}  Performance Test Complete!${NC}"
echo -e "${BLUE}============================================${NC}"
echo ""
echo -e "Results saved to: ${YELLOW}$RESULTS_FILE${NC}"
echo ""
echo -e "Quick Summary:"
echo -e "  Health Check: ${GREEN}${HEALTH_AVG}ms${NC}"
echo -e "  Throughput:   ${GREEN}${RPS} req/s${NC}"
echo ""
