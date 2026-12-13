Set objShell = CreateObject("WScript.Shell")
Set objFSO = CreateObject("Scripting.FileSystemObject")
objShell.CurrentDirectory = objFSO.GetParentFolderName(WScript.ScriptFullName)
If objFSO.FileExists(".venv\Scripts\pythonw.exe") Then
    objShell.Run """.venv\Scripts\pythonw.exe"" ""comp.py""", 0, False
Else
    objShell.Run "py comp.py", 0, False
End If
