@echo off
echo === Veritabani Ozeti ===
mongosh "mongodb://localhost:27017" --eval "var db = db.getSiblingDB('tarim_web'); print('--- USERS ---'); db.users.find().forEach(printjson); print('--- DEVICES ---'); db.devices.find().forEach(printjson); print('--- FARMS ---'); db.farms.find().forEach(printjson); print('--- SON 5 SENSOR OKUMASI ---'); db.sensor_readings.find().sort({timestamp:-1}).limit(5).forEach(printjson);"
pause