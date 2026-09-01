@echo off
REM ============================================================
REM  TOPRAK - Her Seyi Baslat (Docker surumu)
REM  MongoDB + API + DB panelini Docker'da kaldirir, tarayici acar.
REM ============================================================
cd /d "%~dp0..\.."

echo [1/3] Docker gelistirme ortami baslatiliyor...
docker compose up -d
if errorlevel 1 (
  echo HATA: Docker calismiyor! Docker Desktop'i acip tekrar deneyin.
  pause & exit /b 1
)

echo [2/3] Sunucunun ayaga kalkmasi bekleniyor (8 sn)...
timeout /t 8 /nobreak >nul
curl -s http://localhost:5000/health
echo.

echo [3/3] Tarayici aciliyor...
start http://localhost:5000/login
echo.
echo   Site:     http://localhost:5000
echo   DB panel: http://localhost:8081  (admin/admin123)
pause