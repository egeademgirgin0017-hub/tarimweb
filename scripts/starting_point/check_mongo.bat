@echo off
echo MongoDB servis durumu kontrol ediliyor...
sc query MongoDB | find "STATE"
pause