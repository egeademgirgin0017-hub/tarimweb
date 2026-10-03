@echo off
cd /d C:\Users\egead\PycharmProjects\tarimplatform
python -u -m pytest tests/test_rate_limiting.py tests/test_comprehensive.py tests/test_devices_service_branches.py -q --no-header -p no:cacheprovider --tb=line > d3.txt 2>&1
echo done> d3.done

