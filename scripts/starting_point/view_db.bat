@echo off
REM  TOPRAK - Veritabani ozeti (Docker icinden, mongosh kurulu olmasina gerek yok)
cd /d "%~dp0..\.."
docker exec toprak-mongo mongosh tarim_web --quiet --eval ^
 "print('--- USERS ---'); db.users.find().forEach(printjson); print('--- DEVICES ---'); db.devices.find().forEach(printjson); print('--- FARMS ---'); db.farms.find().forEach(printjson); print('--- SON 5 SENSOR OKUMASI ---'); db.sensor_readings.find().sort({timestamp:-1}).limit(5).forEach(printjson);"
pause