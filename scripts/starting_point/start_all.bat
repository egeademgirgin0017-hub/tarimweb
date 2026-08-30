@echo off
echo === TOPRAK Platform Baslatiliyor ===

echo [1/3] MongoDB servisi kontrol ediliyor...
sc query MongoDB | find "RUNNING" >nul
if errorlevel 1 (
    echo MongoDB baslatiliyor, yonetici izni gerekebilir...
    net start MongoDB
) else (
    echo MongoDB zaten calisiyor.
)

echo [2/3] Flask sunucusu baslatiliyor (yeni pencerede)...
start "TOPRAK Server" cmd /k "cd /d C:\Users\egead\PycharmProjects\tarimplatform && call .venv\Scripts\activate.bat && python -m app.main"

echo [3/3] 5 saniye bekleniyor, sunucu ayaga kalkiyor...
timeout /t 5 /nobreak

echo Tarayici aciliyor...
start http://127.0.0.1:5000/login

echo.
echo === Sistem hazir ===
pause