@echo off
REM  TOPRAK - Cihazdan sensor verisi gonder (device_token ister)
cd /d "%~dp0..\.."
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0add_sensor_data.ps1"