@echo off
cd /d C:\Users\egead\PycharmProjects\tarimplatform
python -m uv pip compile --python-version 3.12 --python-platform linux --generate-hashes --output-file %TEMP%\ci-requirements.lock requirements.txt 2>&1 | tail -n 2
python -m uv pip compile --python-version 3.12 --python-platform linux --generate-hashes --output-file %TEMP%\ci-requirements-dev.lock requirements.txt requirements-dev.txt 2>&1 | tail -n 2
echo ---DIFF-MAIN---
python -c "a=open('requirements.lock',encoding='utf-8').read().splitlines()[2:]; b=open(r'%TEMP%\ci-requirements.lock',encoding='utf-8').read().splitlines()[2:]; print('MAIN-ESIT' if a==b else 'MAIN-FARKLI'); import difflib; print(''.join(list(difflib.unified_diff(a,b))[:30]))"
echo ---DIFF-DEV---
python -c "a=open('requirements-dev.lock',encoding='utf-8').read().splitlines()[2:]; b=open(r'%TEMP%\ci-requirements-dev.lock',encoding='utf-8').read().splitlines()[2:]; print('DEV-ESIT' if a==b else 'DEV-FARKLI'); import difflib; print(''.join(list(difflib.unified_diff(a,b))[:40]))"
