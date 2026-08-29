@echo off
echo === DIKKAT: Bu islem tum veritabanini SILECEK ===
echo Devam etmek istediginden emin misin? (E/H)
set /p onay=

if /i "%onay%"=="E" (
    echo Veritabani siliniyor...
    mongosh "mongodb://localhost:27017" --eval "db.getSiblingDB('tarim_web').dropDatabase()"
    echo Veritabani silindi.
) else (
    echo Iptal edildi.
)
pause