Set WshShell = CreateObject("WScript.Shell")
WshShell.CurrentDirectory = "C:\Users\egead\PycharmProjects\tarimplatform"
WshShell.Run "cmd /c .venv312\Scripts\python.exe -m playwright install chromium > pw-install.log 2>&1", 0, False
Set WshShell = Nothing
