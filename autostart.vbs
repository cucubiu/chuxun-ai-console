' 本地 AI 控制台 · 开机静默启动
' 不弹窗口、不开浏览器；日志写到 D:\AI\console\logs\server.log
Option Explicit

Dim sh, fso, base, py, script, logDir, cmd
Set sh = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")

base = "D:\AI\console"
py = "C:\Users\chuxun\AppData\Local\Programs\Python\Python312\pythonw.exe"
script = base & "\console_server.py"
logDir = base & "\logs"

If Not fso.FileExists(script) Then WScript.Quit 1
If Not fso.FileExists(py) Then WScript.Quit 1

If Not fso.FolderExists(logDir) Then
  fso.CreateFolder logDir
End If

' 已经有一个实例在监听 9000 就不再重复拉
Dim probe
probe = False
On Error Resume Next
Set probe = CreateObject("MSXML2.XMLHTTP")
probe.Open "GET", "http://127.0.0.1:9000/api/health", False
probe.Send
If Err.Number = 0 And probe.Status = 200 Then WScript.Quit 0
Err.Clear
On Error GoTo 0

cmd = "cmd /c cd /d """ & base & """ && """ & py & """ """ & script & """ --no-browser >> """ & logDir & "\server.log"" 2>&1"
sh.Run cmd, 0, False
