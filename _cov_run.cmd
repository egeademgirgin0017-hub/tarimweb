@echo off
set MONGO_URI=mongodb://localhost:27017/
set MONGO_DB_NAME=tarim_test
set REDIS_URL=redis://localhost:6379/0
set RATELIMIT_STORAGE_URI=redis://localhost:6379/1
set SECRET_KEY=test-secret-key
set TRUST_PROXY=true
set TESTING=1
cd /d C:\Users\egead\PycharmProjects\tarimplatform
.venv\Scripts\python.exe -m pytest tests -q --cov=app --cov=ai --cov-branch --cov-report=term-missing:skip-covered --cov-report=json:_cov.json --timeout=300 > _cov_run.log 2>&1
echo DONE_EXIT=%ERRORLEVEL% >> _cov_run.log
