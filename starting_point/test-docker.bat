@echo off
setlocal enabledelayedexpansion

echo ============================================
echo   Tarim Platform - Docker Test Script
echo ============================================
echo.

echo [1/5] Container durumlari kontrol ediliyor...
docker compose ps
echo.

echo [2/5] tarim-database (MongoDB) saglik kontrolu...
docker inspect --format="{{.State.Health.Status}}" tarim-database 2>nul
if errorlevel 1 (
    echo   HATA: tarim-database container bulunamadi!
) else (
    echo   OK
)
echo.

echo [3/5] tarim-backend (Flask API) test ediliyor...
curl -s http://localhost:5000/health
echo.
if errorlevel 1 (
    echo   HATA: Backend'e erisilemedi!
) else (
    echo   OK - Backend calisiyor
)
echo.

echo [4/5] tarim-db-admin (Mongo Express) test ediliyor...
curl -s -o nul -w "  HTTP Durum Kodu: %%{http_code}\n" -u admin:admin123 http://localhost:8081
echo   Tarayicidan acabilirsin: http://localhost:8081  (admin / admin123)
echo.

echo [5/5] MongoDB icindeki koleksiyonlar listeleniyor...
docker exec tarim-database mongosh tarim_web --quiet --eval "db.getCollectionNames().forEach(function(c){print(' - ' + c + ' (' + db.getCollection(c).countDocuments() + ' belge)')})"
echo.

echo ============================================
echo   Test tamamlandi.
echo ============================================
pause
