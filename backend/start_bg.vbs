Set fso = CreateObject("Scripting.FileSystemObject")
scriptDir = fso.GetParentFolderName(WScript.ScriptFullName)

Set WshShell = CreateObject("WScript.Shell")
WshShell.CurrentDirectory = scriptDir

' Executa o backend oculto (0 = sem janela, False = nao bloqueia)
WshShell.Run "cmd.exe /c """ & scriptDir & "\run_headless.bat""", 0, False
