Set WshShell = CreateObject("WScript.Shell")
WshShell.CurrentDirectory = "C:\Users\egead\PycharmProjects\tarimplatform"
WshShell.Run "cmd /c run5000.bat", 0, False
Set WshShell = Nothing
