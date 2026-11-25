Set WshShell = CreateObject("WScript.Shell")
WshShell.CurrentDirectory = "C:\Users\Rhuan Coelho\Documents\fm-app"
WshShell.Run "cmd.exe /c ""C:\Users\Rhuan Coelho\Documents\fm-app\deploy\update.bat""", 0, True
