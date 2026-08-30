@echo off
REM ============================================================
REM  TOPRAK — İnternete Aç (ngrok) Başlatıcı  [Docker sürümü]
REM  Kullanım:  scripts\start_remote.bat
REM  Docker geliştirme ortamını başlatır, ngrok tüneli açar,
REM  çalışan linki http://127.0.0.1:4040 panelinde gösterir.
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

echo [3/3] ngrok baslatiliyor (HTTPS link olusturuluyor)...
taskkill /f /im ngrok.exe >nul 2>&1
start "TOPRAK-ngrok" /min cmd /c "ngrok http 5000 --log=stdout --response-header-add=ngrok-skip-browser-warning:1"

echo.
echo ============================================================
echo   TOPRAK Internet Linki asagida!
echo   http://127.0.0.1:4040  = ngrok paneli (linki burada gor)
echo ============================================================
echo.
echo   Telefonda mobil sayfa icin linkin sonuna /mobile ekleyin.
echo   Ornek: https://XXXX.ngrok-free.dev/mobile
echo.
echo   Not: ngrok linki her baslatista DEGISIR. Kalici adres icin
echo        VPS kurulumuna gecin (README: "Ucretsiz Sunucu Kurulumu").
echo.
pause