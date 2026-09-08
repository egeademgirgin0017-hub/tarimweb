@echo off
setlocal enabledelayedexpansion
chcp 65001 >NUL
title TOPRAK - Tek Tus Baslatma
cd /d "%~dp0"

echo ============================================================
echo   TOPRAK Tarim Platformu - TEK TUS AYAGA KALDIRMA
echo ============================================================
echo.

REM ------------- Python interpreter sec (venv oncelikli) -------------
set "PY=python"
if exist ".venv\Scripts\python.exe" set "PY=.venv\Scripts\python.exe"

REM ------------- 1) DOCKER SERVISLERI (mongo + redis) -------------
set "HAS_DOCKER=0"
where docker >NUL 2>NUL
if %errorlevel%==0 set "HAS_DOCKER=1"

if "%HAS_DOCKER%"=="1" (
    echo [1/5] Docker servisleri baslatiliyor ^(mongo, redis^)...
    docker compose up -d mongo redis >NUL 2>NUL
    if !errorlevel!==0 (
        echo       OK: MongoDB + Redis konteynerleri calisiyor.
    ) else (
        echo       [!] docker compose komutu hata verdi ^(mevcut durum korunuyor^).
    )
) else (
    echo [1/5] Docker bulunamadi - MongoDB/Redis ayri kurulduysa lokal kullanilir.
)

echo.

REM ------------- 2) API SAGLIK KONTROLU (127.0.0.1:8090) -------------
echo [2/5] API saglik kontrolu bekleniyor (127.0.0.1:8090)...
set /a api_tries=0

:api_wait
curl -s -o NUL http://127.0.0.1:8090/health 2>NUL
if %errorlevel%==0 goto api_ok
set /a api_tries+=1
if %api_tries% geq 40 goto api_try_docker
timeout /t 1 /nobreak >NUL
goto api_wait

:api_try_docker
if "%HAS_DOCKER%"=="0" goto api_try_local
echo       API 40 sn icinde yanit vermedi - Docker imaji baslatiliyor.
echo       (Ilk seferde derlenir, uzun surebilir...)
docker compose up -d --build api
set /a api_tries=0

:api_wait2
curl -s -o NUL http://127.0.0.1:8090/health 2>NUL
if %errorlevel%==0 goto api_ok
set /a api_tries+=1
if %api_tries% geq 60 goto api_try_local
timeout /t 2 /nobreak >NUL
goto api_wait2

:api_try_local
echo       Docker API ayakta olamadi - Lokal sunucu baslatiliyor...
start "TOPRAK-API" /min cmd /c "%PY% run_server.py"
goto api_ok

:api_ok
echo       API saglikli (127.0.0.1:8090).
echo.

REM ------------- 3) NGROK (SABIT DOMAIN ILE) -------------
set "NGROK_DOMAIN="
for /f "usebackq tokens=2 delims==" %%D in (`findstr /b /i "NGROK_DOMAIN" .env 2^>NUL`) do set "NGROK_DOMAIN=%%D"
if "%NGROK_DOMAIN%"=="" set "NGROK_DOMAIN=drilling-pavilion-badass.ngrok-free.dev"

echo [3/5] NGROK hazirlaniyor (sabit domain: %NGROK_DOMAIN%)...
curl -s -o NUL http://127.0.0.1:4040/api/tunnels 2>NUL
if !errorlevel!==0 (
    echo       NGROK zaten calisiyor - mevcut tunnel korunuyor.
) else (
    echo       NGROK baslatiliyor ^(127.0.0.1:8090 -^> %NGROK_DOMAIN%^)...
    start "NGROK" /min cmd /c "ngrok http 127.0.0.1:8090 --domain=%NGROK_DOMAIN% --log=stdout --response-header-add=ngrok-skip-browser-warning:1"
    echo       NGROK baslatma sinyali gonderildi ^(link 5-10 sn icinde hazir^).
)
echo.

REM ------------- 4) LINK GUNCELLE + TARAYICIDA AC -------------
echo [4/5] Public link cekiliyor ve guncelleniyor...
"%PY%" scripts/setup/publish_link.py
if !errorlevel! neq 0 (
    echo       [!] publish_link.py hata verdi - LINK.txt elle kontrol edilebilir.
)
echo.

REM ------------- 5) DURUM OZETI -------------
echo [5/5] OZET
echo.------------------------------------------------------------
echo   API        : http://127.0.0.1:8090
echo   Mongo admin: http://127.0.0.1:8081
echo   ngrok UI   : http://127.0.0.1:4040
echo -----------------------------------------------------------
if exist "generated\LINK.txt" (
    echo   Public    :
    type "generated\LINK.txt"
)
if exist "generated\ADMIN_LINK.txt" (
    echo   Admin     :
    type "generated\ADMIN_LINK.txt"
)
echo -----------------------------------------------------------
echo   Tekrar calistirmak icin bu dosyayi cift tiklayin.
echo   Durdurmak icin: docker compose down   ^|  ngrok: taskkill /im ngrok.exe
echo ============================================================
echo   Kapatmak icin bir tusa basin...
pause >NUL 2>NUL
endlocal