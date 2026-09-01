@echo off
REM  TOPRAK - Yeni kullanici kaydi (add_user ile ayni islev)
cd /d "%~dp0..\.."
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0add_user.ps1"