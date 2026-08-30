@echo off
REM  TOPRAK - Sadece MongoDB'yi baslat (Docker)
cd /d "%~dp0..\.."
docker compose up -d toprak-mongo
if errorlevel 1 (echo HATA: Docker calismiyor! & pause & exit /b 1)
echo MongoDB hazir (konteyner: toprak-mongo).
pause