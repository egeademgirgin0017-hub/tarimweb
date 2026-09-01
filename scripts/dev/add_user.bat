@echo off
REM  TOPRAK - Yeni kullanici kaydet
cd /d "%~dp0..\.."
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0add_user.ps1"