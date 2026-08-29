@echo off
echo MongoDB servis durumu kontrol ediliyor...
sc query MongoDB | find "RUNNING" >nul
if errorlevel 1 (
    echo MongoDB calismiyor, baslatiliyor...
    net start MongoDB
) else (
    echo MongoDB zaten calisiyor.
)
pause