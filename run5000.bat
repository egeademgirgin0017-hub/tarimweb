@echo off
set FLASK_PORT=5000
set FLASK_DEBUG=false
.venv312\Scripts\python.exe -u wsgi.py > app-run5000.log 2>&1

