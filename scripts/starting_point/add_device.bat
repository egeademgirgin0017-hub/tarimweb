@echo off
REM  TOPRAK - Yeni cihaz ekle (once get_token.bat ile giris yap)
cd /d "%~dp0..\.."
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0add_device.ps1"