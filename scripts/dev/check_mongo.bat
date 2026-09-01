@echo off
REM  TOPRAK - MongoDB durumu (Docker)
cd /d "%~dp0..\.."
echo --- Konteyner durumu ---
docker ps --filter "name=toprak-mongo" --format "table {{.Names}}\t{{.Status}}"
echo.
echo --- Ping testi ---
docker exec toprak-mongo mongosh --quiet --eval "db.adminCommand({ping: 1}).ok == 1 ? 'MongoDB YANIT VERIYOR' : 'MongoDB SORUNLU'"
echo.
echo --- Koleksiyonlar ---
docker exec toprak-mongo mongosh tarim_web --quiet --eval "db.getCollectionNames().sort().forEach(function(c){print('  ' + c + ': ' + db.getCollection(c).countDocuments() + ' belge')})"
pause