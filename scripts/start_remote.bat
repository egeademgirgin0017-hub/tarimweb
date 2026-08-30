@echo off
REM ============================================================
REM  TOPRAK — İnternete Aç (ngrok) Başlatıcı
REM  Kullanım:  scripts\start_remote.bat
REM  Bu script Flask'i ve ngrok'u başlatır, çalışan linki gösterir.
REM ============================================================
cd /d "%~dp0.."

echo [1/3] MongoDB kontrol ediliyor...
sc query MongoDB | findstr /i "RUNNING" >nul
if errorlevel 1 (
  echo       MongoDB servisi calismiyor, baslatiliyor...
  net start MongoDB >nul 2>&1
) else (
  echo       MongoDB calisiyor.
)

echo [2/3] Flask baslatiliyor (port 5000)...
start "TOPRAK-Flask" /min cmd /c ".venv\Scripts\python.exe -m app.main"
timeout /t 4 /nobreak >nul

echo [3/3] ngrok baslatiliyor (HTTPS link olusturuluyor)...
start "TOPRAK-ngrok" /min cmd /c "ngrok http 5000 --log=stdout --response-header-add=ngrok-skip-browser-warning:1"

echo.
echo ============================================================
echo   TOPRAK Internet Linki asagida!
echo   http://127.0.0.1:4040  = ngrok panel (linki burada da gor)
echo ============================================================
echo.
echo Telefonda mobil sayfa icin linkin sonuna /mobile ekle.
echo Ornek: https://XXXX.ngrok-free.dev/mobile
echo.
echo Not: ngrok linki her baslatista DEGISIR. Kalici adres icin
echo       Tailscale kullanin (bkz. README).
echo.
pause