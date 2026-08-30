@echo off
REM ============================================================
REM  TOPRAK - MongoDB Yedekleme (gelistirme ortami, sifresiz mongo)
REM  Kullanim:  scripts\backup_mongo.bat
REM  Yedekler:  backups\mongo_YYYYMMDD_HHMM.archive
REM ============================================================
cd /d "%~dp0.."
if not exist backups mkdir backups

docker inspect -f "{{.State.Running}}" toprak-mongo 2>nul | findstr "true" >nul
if errorlevel 1 (
  echo HATA: toprak-mongo konteyneri calismiyor! Once scripts\toprak.bat ile baslatin.
  pause
  exit /b 1
)

REM Yerel dil bagimsiz zaman damgasi (PowerShell'ten alinir)
for /f %%i in ('powershell -NoProfile -Command "Get-Date -Format yyyyMMdd_HHmm"') do set STAMP=%%i

docker exec toprak-mongo mongodump --db tarim_web --archive > backups\mongo_%STAMP%.archive
if errorlevel 1 (
  echo HATA: Yedek alinamadi!
  pause
  exit /b 1
)
echo Yedek alindi: backups\mongo_%STAMP%.archive