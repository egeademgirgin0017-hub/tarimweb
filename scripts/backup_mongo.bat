@echo off
REM ============================================================
REM  TOPRAK - MongoDB Yedekleme (gelistirme ortami, sifresiz mongo)
REM  Kullanim:  scripts\backup_mongo.bat
REM  Yedekler:  backups\mongo_YYYYMMDD_HHMM.archive
REM ============================================================
cd /d "%~dp0.."
if not exist backups mkdir backups

set STAMP=%date:~6,4%%date:~3,2%%date:~0,2%_%time:~0,2%%time:~3,2%
set STAMP=%STAMP: =0%

docker exec toprak-mongo mongodump --db tarim_web --archive > backups\mongo_%STAMP%.archive
if errorlevel 1 (
  echo HATA: Yedek alinamadi! toprak-mongo konteyneri calisiyor mu?
  exit /b 1
)
echo Yedek alindi: backups\mongo_%STAMP%.archive