@echo off
cd /d C:\Users\egead\PycharmProjects\tarimplatform
python -m pytest tests -q --no-header -p no:cacheprovider --cov=app --cov=ai --cov-branch --cov-fail-under=78 --cov-report=json:refactor-coverage.json --junitxml=refactor-junit.xml --timeout=120 > refactor-suite.log 2>&1
echo done > refactor-suite.done
