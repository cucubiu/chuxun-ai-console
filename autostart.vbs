' Local AI Console - silent autostart
' ASCII only on purpose: wscript reads .vbs as ANSI unless it is UTF-16,
' so no Chinese literals here. The packaged exe is located by scanning
' D:\AI\console-dist instead of hardcoding its (Chinese) file name.
Option Explicit

Dim sh, fso, base, distDir, exePath, py, script, logDir, cmd, subFolder, f

Set sh = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")

base = "D:\AI\console"
distDir = "D:\AI\console-dist"
py = "C:\Users\chuxun\AppData\Local\Programs\Python\Python312\pythonw.exe"
script = base & "\console_server.py"
logDir = base & "\logs"

If Not fso.FolderExists(logDir) Then
  fso.CreateFolder logDir
End If

' Already listening on 9000? Then do nothing (never start a second instance).
Dim probe
On Error Resume Next
Set probe = CreateObject("MSXML2.XMLHTTP")
probe.Open "GET", "http://127.0.0.1:9000/api/health", False
probe.Send
If Err.Number = 0 And probe.Status = 200 Then WScript.Quit 0
Err.Clear
On Error GoTo 0

' Prefer the packaged green build: <distDir>\<folder>\*.exe
exePath = ""
If fso.FolderExists(distDir) Then
  For Each subFolder In fso.GetFolder(distDir).SubFolders
    For Each f In subFolder.Files
      If LCase(fso.GetExtensionName(f.Name)) = "exe" Then
        exePath = f.Path
      End If
    Next
  Next
End If

If exePath <> "" Then
  cmd = "cmd /c cd /d """ & fso.GetParentFolderName(exePath) & """ && """ & exePath & _
        """ --no-browser >> """ & logDir & "\server.log"" 2>&1"
  sh.Run cmd, 0, False
  WScript.Quit 0
End If

' Fallback: run from source (dev flow must keep working).
If fso.FileExists(script) And fso.FileExists(py) Then
  cmd = "cmd /c cd /d """ & base & """ && """ & py & """ """ & script & _
        """ --no-browser >> """ & logDir & "\server.log"" 2>&1"
  sh.Run cmd, 0, False
  WScript.Quit 0
End If

WScript.Quit 1
