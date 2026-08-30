@echo off
REM ============================================================
REM  TOPRAK - Kurulum (yeni bilgisayarda bir kez calistirilir)
REM  Yapilanlar: Python sanal ortami + paketler + Docker konteynerleri
REM ============================================================
cd /d "%~dp0..\.."

echo [1/3] Python sanal ortami (.venv) kontrol ediliyor...
if not exist .venv (
  echo       .venv bulunamadi, olusturuluyor...
  python -m venv .venv || (echo HATA: Python kurulu mu? & pause & exit /b 1)
)

echo [2/3] Paketler kuruluyor...
.venv\Scripts\python.exe -m pip install -r requirements.txt
if errorlevel 1 (echo HATA: Paket kurulumu basarisiz. & pause & exit /b 1)

echo [3/3] Docker konteynerleri baslatiliyor...
docker compose up -d
if errorlevel 1 (echo HATA: Docker calismiyor! Docker Desktop'i ac. & pause & exit /b 1)

echo.
echo Kurulum tamamlandi!
echo   Site baslatmak icin : scripts\starting_point\start_all.bat  (veya scripts\toprak.bat)
echo   Internete acmak icin: scripts\toprak.bat ^> 5
pause