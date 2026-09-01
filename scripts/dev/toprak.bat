@echo off
REM ============================================================
REM  TOPRAK - Ana Kontrol Menusu (Docker tabanli)
REM  Kullanim:  scripts\toprak.bat
REM  Eski starting_point betiklerinin yerine gecer.
REM ============================================================
cd /d "%~dp0.."
title TOPRAK Kontrol Paneli

:menu
cls
echo ============================================================
echo   TOPRAK - Akilli Tarim Izleme Platformu
echo ============================================================
echo.
echo   1. Baslat            (docker compose up -d)
echo   2. Durdur            (docker compose stop)
echo   3. Durum             (konteynerler + health + veri ozeti)
echo   4. Loglar            (api loglarini canli izle)
echo   5. Internete ac      (ngrok link + QR, generated\LINK.txt)
echo   6. Yedek al          (MongoDB dump - backups klasoru)
echo   7. Sayfa ac          (login / dashboard / mobil)
echo   8. Testleri calistir (pytest)
echo   9. Veritabanini SIFIRLA  (tum veriler silinir!)
echo   0. Cikis
echo.
set /p sec=  Secimin (0-9): 

if "%sec%"=="1" goto baslat
if "%sec%"=="2" goto durdur
if "%sec%"=="3" goto durum
if "%sec%"=="4" goto loglar
if "%sec%"=="5" goto internet
if "%sec%"=="6" goto yedek
if "%sec%"=="7" goto sayfa
if "%sec%"=="8" goto test
if "%sec%"=="9" goto sifirla
if "%sec%"=="0" exit /b 0
goto menu

:baslat
echo.
echo [..] Docker gelistirme ortami baslatiliyor...
docker compose up -d
if errorlevel 1 (
  echo HATA: Docker calismiyor! Docker Desktop'i acip tekrar deneyin.
  pause & goto menu
)
echo [..] API'nin ayaga kalkmasi bekleniyor (8 sn)...
timeout /t 8 /nobreak >nul
curl -s http://localhost:5000/health
echo.
echo Hazir!  Site:     http://localhost:5000
echo          Mobil:    http://localhost:5000/mobile
echo          DB panel: http://localhost:8081  (admin/admin123)
pause & goto menu

:durdur
echo.
docker compose stop
echo Konteynerler durduruldu (veriler korunur).
pause & goto menu

:durum
echo.
echo --- Konteynerler ---
docker compose ps
echo.
echo --- API saglik ---
curl -s http://localhost:5000/health
echo.
echo.
echo --- Veri ozeti ---
docker exec toprak-mongo mongosh tarim_web --quiet --eval "db.getCollectionNames().sort().forEach(function(c){print('  ' + c + ': ' + db.getCollection(c).countDocuments() + ' belge')})"
echo.
pause & goto menu

:loglar
echo.
echo API loglari izleniyor (cikmak icin Ctrl+C)...
docker compose logs -f api
goto menu

:internet
echo.
call "%~dp0start_remote.bat"
goto menu

:yedek
echo.
call "%~dp0backup_mongo.bat"
goto menu

:sayfa
echo.
echo   1. Giris sayfasi    2. Panel (dashboard)    3. Mobil (PWA)
set /p sayfa=  Hangisi (1-3): 
if "%sayfa%"=="1" start http://localhost:5000/login
if "%sayfa%"=="2" start http://localhost:5000/dashboard
if "%sayfa%"=="3" start http://localhost:5000/mobile
goto menu

:test
echo.
.venv\Scripts\python.exe -m pytest -q
echo.
pause & goto menu

:sifirla
echo.
echo  !! DIKKAT: tarim_web veritabanindaki TUM veriler silinecek !!
set /p onay=  Emin misin? (E/H): 
if /i not "%onay%"=="E" (
  echo Iptal edildi.
  pause & goto menu
)
docker exec toprak-mongo mongosh --quiet --eval "db.getSiblingDB('tarim_web').dropDatabase()"
echo Veritabani silindi. Kullanicilar yeniden kayit olmali.
pause & goto menu
