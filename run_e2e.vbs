Set WshShell = CreateObject("WScript.Shell")
WshShell.CurrentDirectory = "C:\Users\egead\PycharmProjects\tarimplatform"
WshShell.Run "cmd /c set E2E_BASE_URL=http://localhost:5000&& .venv312\Scripts\python.exe -m pytest tests\test_e2e.py -v -m e2e > e2e-run.log 2>&1", 0, False
Set WshShell = Nothing
