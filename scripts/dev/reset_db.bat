@echo off
REM  TOPRAK - Veritabanini SIFIRLA (tum veriler silinir!)
cd /d "%~dp0..\.."
echo  !! DIKKAT: tarim_web veritabanindaki TUM veriler silinecek !!
set /p onay=  Emin misin? (E/H): 
if /i not "%onay%"=="E" (echo Iptal edildi. & pause & exit /b 0)

docker exec toprak-mongo mongosh --quiet --eval "db.getSiblingDB('tarim_web').dropDatabase()"
echo Veritabani silindi. Kullanicilar yeniden kayit olmali.
pause