@echo off
REM ============================================================
REM  TOPRAK - Internetten Aç (ngrok) Başlatıcı  [Docker sürümü]
REM  Kullanım:  scripts\start_remote.bat   (veya toprak.bat > 5)
REM  Docker geliştirme ortamını başlatır, ngrok tüneli açar,
REM  linki otomatik alır: LINK.txt + QR'lı link.html açılır.
REM ============================================================
cd /d "%~dp0.."

echo [1/3] Docker gelistirme ortami kontrol ediliyor...
docker compose up -d 2>&1 | findstr /v /c:"Running" >nul
if errorlevel 1 (
  echo       HATA: Docker calismiyor! Docker Desktop'i acip tekrar deneyin.
  pause
  exit /b 1
)
echo       Konteynerler hazir (toprak-mongo, toprak-api, toprak-db-admin).

echo [2/3] API saglik kontrolu (port 5000)...
timeout /t 3 /nobreak >nul
curl -s -o nul -w "health=%%{http_code}" http://localhost:5000/health
echo.

echo [3/3] ngrok baslatiliyor ve link otomatik aliniyor...
taskkill /f /im ngrok.exe >nul 2>&1
.venv\Scripts\python.exe scripts\publish_link.py
if errorlevel 1 (
  echo       HATA: Link alinamadi! ngrok kurulu mu? ^(ngrok version^)
  pause
  exit /b 1
)

echo.
echo ============================================================
echo   TOPRAK Internet Linki:  generated\LINK.txt dosyasinda!
echo   QR kodlu sayfa tarayicida acildi:  generated\link.html
echo   ngrok paneli:  http://127.0.0.1:4040
echo ============================================================
echo.
echo   Not: .env dosyasina NGROK_DOMAIN eklersen link ASLA
echo        degismez (dashboard.ngrok.com ^> Cloud Edge ^> Domains,
echo        ucretsiz sabit domain al).
echo.
pause