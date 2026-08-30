@echo off
REM ============================================================
REM  TOPRAK - Docker Ortam Testi
REM  Konteyner adlari: toprak-mongo / toprak-api / toprak-db-admin
REM ============================================================
cd /d "%~dp0..\.."
echo ============================================
echo   TOPRAK - Docker Test Betigi
echo ============================================
echo.
echo [1/5] Konteyner durumlari...
docker compose ps
echo.
echo [2/5] toprak-mongo saglik kontrolu...
docker inspect --format="  Durum: {{.State.Health.Status}}" toprak-mongo 2>nul || echo   HATA: toprak-mongo bulunamadi!
echo.
echo [3/5] API testi (health)...
curl -s http://localhost:5000/health
echo.
echo.
echo [4/5] Mongo Express paneli (admin/admin123)...
curl -s -o nul -w "  HTTP Durum Kodu: %%{http_code}\n" -u admin:admin123 http://localhost:8081
echo   Tarayicidan: http://localhost:8081  (admin / admin123)
echo.
echo [5/5] Koleksiyonlar ve belge sayilari...
docker exec toprak-mongo mongosh tarim_web --quiet --eval "db.getCollectionNames().sort().forEach(function(c){print('  - ' + c + ' (' + db.getCollection(c).countDocuments() + ' belge)')})"
echo.
echo ============================================
echo   Test tamamlandi.
echo ============================================
pause