@echo off
REM  TOPRAK - Giris yap, token'i token.txt'e kaydet
cd /d "%~dp0..\.."
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0get_token.ps1"