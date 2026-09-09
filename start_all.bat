@echo off
setlocal enabledelayedexpansion
chcp 65001 >NUL
title TOPRAK - Tek Tuş Başlatma
cd /d "%~dp0"

echo ============================================================
echo   TOPRAK Tarım Platformu - TEK TUŞ AYAGA KALDIRMA
echo ============================================================
echo.

REM ------------- Python interpreter seç (venv öncelikli) -------------
set "PY=python"
if exist ".venv\Scripts\python.exe" set "PY=.venv\Scripts\python.exe"

REM ------------- Ngrok domain ayarı -------------
set "NGROK_DOMAIN="
for /f "usebackq tokens=2 delims==" %%D in (`findstr /b /i "NGROK_DOMAIN" .env 2^>NUL`) do set "NGROK_DOMAIN=%%D"
if "%NGROK_DOMAIN%"=="" set "NGROK_DOMAIN=drilling-pavilion-badass.ngrok-free.dev"

REM ============================================================
REM  1) DOCKER SERVİSLERİ (mongo + redis)
REM ============================================================
echo [1/6] Docker servisleri başlatılıyor (mongo, redis)...
set "HAS_DOCKER=0"
where docker >NUL 2>NUL
if %errorlevel%==0 set "HAS_DOCKER=1"

if "%HAS_DOCKER%"=="1" (
    docker compose up -d mongo redis >NUL 2>NUL
    if !errorlevel!==0 (
        echo       OK: MongoDB + Redis konteynerleri çalışıyor.
    ) else (
        echo       [!] docker compose komutu hata verdi (mevcut durum korunuyor).
    )
) else (
    echo       Docker bulunamadı - MongoDB/Redis ayrı kurulduysa lokal kullanılır.
)
echo.

REM ============================================================
REM  2) API SAĞLIK KONTROLÜ (127.0.0.1:8090)
REM ============================================================
echo [2/6] API sağlık kontrolü bekleniyor (127.0.0.1:8090)...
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
echo       API 40 sn içinde yanıt vermedi - Docker imajı başlatılıyor...
echo       (İlk seferde derlenir, uzun sürebilir...)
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
echo       Docker API ayakta olamadı - Lokal sunucu başlatılıyor...
start "TOPRAK-API" /min cmd /c "%PY% run_server.py"
goto api_ok

:api_ok
echo       API sağlıklı (127.0.0.1:8090).
echo.

REM ============================================================
REM  3) NGROK TUNNEL (SABİT DOMAIN İLE)
REM ============================================================
echo [3/6] Ngrok hazırlanıyor (sabit domain: %NGROK_DOMAIN%)...

REM Ngrok zaten çalışıyor mu kontrol et
curl -s -o NUL http://127.0.0.1:4040/api/tunnels 2>NUL
if !errorlevel!==0 (
    echo       Ngrok zaten çalışıyor - mevcut tunnel korunuyor.
    goto ngrok_done
)

REM Ngrok başlat
echo       Ngrok başlatılıyor (127.0.0.1:8090 -> %NGROK_DOMAIN%)...
start "NGROK" /min cmd /c "ngrok http 127.0.0.1:8090 --domain=%NGROK_DOMAIN% --log=stdout --response-header-add=ngrok-skip-browser-warning:1"

REM Ngrok tunnel aktif olana kadar bekle (max 30 saniye)
set /a ngrok_tries=0
:ngrok_wait
timeout /t 2 /nobreak >NUL
curl -s -o NUL http://127.0.0.1:4040/api/tunnels 2>NUL
if !errorlevel!==0 goto ngrok_ok
set /a ngrok_tries+=1
if %ngrok_tries% geq 15 goto ngrok_fail
goto ngrok_wait

:ngrok_ok
echo       Ngrok tunnel aktif!
goto ngrok_done

:ngrok_fail
echo       [!] Ngrok başlamadı (30 sn içinde). Elle kontrol edin: http://127.0.0.1:4040

:ngrok_done
echo.

REM ============================================================
REM  4) PUBLIC LINK DOĞRULAMA
REM ============================================================
echo [4/6] Public link doğrulanıyor...

REM Ngrok URL'sini al
set "PUBLIC_URL="
for /f "tokens=*" %%A in ('curl -s http://127.0.0.1:4040/api/tunnels 2^>NUL ^| findstr /i "public_url"') do (
    for /f "tokens=2 delims=:" %%B in ("%%A") do (
        set "PUBLIC_URL=%%B"
        set "PUBLIC_URL=!PUBLIC_URL:~2,-1!"
    )
)

if not "!PUBLIC_URL!"=="" (
    echo       Public link: !PUBLIC_URL!
    
    REM Link'i dosyaya kaydet
    if not exist "generated" mkdir "generated"
    echo !PUBLIC_URL! > "generated\LINK.txt"
    echo !PUBLIC_URL!/admin/login > "generated\ADMIN_LINK.txt"
    
    REM Link'i tarayıcıda aç
    start "" "!PUBLIC_URL!"
    echo       Link tarayıcıda açıldı.
) else (
    echo       [!] Ngrok link alınamadı - ngrok aktif olmayabilir.
    if exist "generated\LINK.txt" (
        echo       Son bilinen link:
        type "generated\LINK.txt"
    )
)
echo.

REM ============================================================
REM  5) API ENDPOINT TESTİ
REM ============================================================
echo [5/6] API endpoint testi...
curl -s http://127.0.0.1:8090/health > nul 2>NUL
if !errorlevel!==0 (
    echo       /health     : OK
) else (
    echo       /health     : FAIL
)
curl -s http://127.0.0.1:8090/metrics > nul 2>NUL
if !errorlevel!==0 (
    echo       /metrics    : OK
) else (
    echo       /metrics    : FAIL
)
echo.

REM ============================================================
REM  6) DURUM ÖZETİ
REM ============================================================
echo [6/6] ÖZET
echo ------------------------------------------------------------
echo   API        : http://127.0.0.1:8090
echo   Mongo admin: http://127.0.0.1:8081
echo   Ngrok UI   : http://127.0.0.1:4040
echo   Ngrok domain: %NGROK_DOMAIN%
if exist "generated\LINK.txt" (
    echo   Public    :
    type "generated\LINK.txt"
)
if exist "generated\ADMIN_LINK.txt" (
    echo   Admin     :
    type "generated\ADMIN_LINK.txt"
)
echo ------------------------------------------------------------
echo   Ngrok dışarıdan erişim için: %NGROK_DOMAIN%
echo ------------------------------------------------------------
echo.
echo   Durdurmak için: docker compose down   ^|  ngrok: taskkill /im ngrok.exe
echo   Tekrar çalıştırmak için bu dosyayı çift tıklayın.
echo ============================================================
echo.
echo   Kapatmak için bir tuşa basın...
pause >NUL 2>NUL
endlocal    