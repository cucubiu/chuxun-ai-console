<#
  本地 AI 控制台 · 一键打包（绿色包）

  产物：D:\AI\console-dist\本地AI控制台\  （双击 exe → 浏览器打开面板）
  不改任何 /api/* 契约、不改 9000 端口、不动 config.py 里的服务路径。

  用法（在 D:\AI\console 下）：
    powershell -ExecutionPolicy Bypass -File .\build-package.ps1
    powershell -ExecutionPolicy Bypass -File .\build-package.ps1 -OutDir D:\AI\console-dist-test
    powershell -ExecutionPolicy Bypass -File .\build-package.ps1 -NoDeps     # 依赖已装好时跳过

  为什么不 pip install：本机 pip 的解包临时目录一旦落在工作区，
  会因 Windows 文件权限被 Errno 13 挡住；packaging\install_wheels.py 自己下 wheel 解包，
  全程只用标准库，也不污染全局 site-packages。
#>
[CmdletBinding()]
param(
    [string]$OutDir = "D:\AI\console-dist",
    [switch]$NoDeps,
    # self = 自用（模式卡、D:\AI 绝对路径照旧）；portable = 打包给别人（不预设模型、路径靠 settings.json）
    [ValidateSet("self", "portable")]
    [string]$Profile = "self"
)

$ErrorActionPreference = "Stop"
$Root = $PSScriptRoot
$Py = "C:\Users\chuxun\AppData\Local\Programs\Python\Python312\python.exe"
$Vendor = Join-Path $Root ".packenv\vendor"
$Name = "本地AI控制台"

if (-not (Test-Path $Py)) { throw "找不到 Python 解释器：$Py" }

# ---------------------------------------------------------------- 1) 依赖
if ($NoDeps -or (Test-Path (Join-Path $Vendor "PyInstaller"))) {
    Write-Host "[1/4] 打包依赖已就绪"
} else {
    Write-Host "[1/4] 安装打包依赖（下载 wheel 解包到 .packenv\vendor）"
    & $Py -B (Join-Path $Root "packaging\install_wheels.py")
    if ($LASTEXITCODE -ne 0) { throw "依赖安装失败（exit $LASTEXITCODE）" }
}

# ---------------------------------------------------------------- 2) 图标
$ico = Join-Path $Root "app.ico"
if (Test-Path $ico) {
    Write-Host "[2/4] 图标已存在：$ico"
} else {
    Write-Host "[2/4] 生成图标（需要 Pillow）"
    & $Py -B (Join-Path $Root "packaging\make_icon.py")
    if ($LASTEXITCODE -ne 0) { throw "图标生成失败（exit $LASTEXITCODE）" }
}

# ---------------------------------------------------------------- 3) 打包
Write-Host "[3/4] PyInstaller --onedir -> $OutDir"

# 正在运行的实例会锁住 _internal\*.dll：PyInstaller 删不掉 dist 会 WinError 5。
# 先请它自己停（--stop 按端口找 pid），停不掉再按进程名强制结束。
$runningExe = Join-Path (Join-Path $OutDir $Name) "$Name.exe"
if (Test-Path $runningExe) {
    & $runningExe --stop *> $null
    Start-Sleep -Milliseconds 800
}
$still = Get-Process -Name $Name -ErrorAction SilentlyContinue
if ($still) {
    Write-Host "      还有实例在跑，强制结束：$($still.Id -join ', ')"
    $still | Stop-Process -Force -ErrorAction SilentlyContinue
    Start-Sleep -Seconds 1
}

$env:PYTHONPATH = $Vendor
$env:PYTHONDONTWRITEBYTECODE = "1"
& $Py -m PyInstaller --noconfirm --onedir --clean `
    --name $Name `
    --icon $ico `
    --add-data "$Root\web;web" `
    --distpath $OutDir `
    --workpath (Join-Path $Root "build") `
    --specpath $Root `
    (Join-Path $Root "launcher.py")
if ($LASTEXITCODE -ne 0) { throw "PyInstaller 打包失败（exit $LASTEXITCODE）" }

$target = Join-Path $OutDir $Name
$exe = Join-Path $target "$Name.exe"
if (-not (Test-Path $exe)) { throw "打包后找不到 $exe" }

# 档位标记：程序启动时按它决定「自用」还是「给别人」的界面与路径策略
Set-Content -LiteralPath (Join-Path $target "profile.txt") -Value $Profile -Encoding ascii
Write-Host "      档位：$Profile"

if ($Profile -eq "portable") {
    $sample = @"
{
  "_说明": "把下面的路径改成你机器上的真实路径，保存为同目录的 settings.json 后重启本程序",
  "astrbot_root": "D:\\你的\\AstrBot-main"
}
"@
    Set-Content -LiteralPath (Join-Path $target "settings.example.json") -Value $sample -Encoding utf8BOM
}

# ---------------------------------------------------------------- 4) 说明书 + 停止入口 + 体积
$readme = @"
本地 AI 控制台 v0.4.0 · 绿色包
================================

怎么用
  双击桌面图标「本地AI控制台」→ 默认浏览器自动打开 http://127.0.0.1:9000/
  也可以直接双击本目录的「打开面板.vbs」，效果一样，而且不会闪一下黑窗口。
  （直接双击「$Name.exe」也能用，只是会留一个控制台窗口，关窗即停。）

开机自启
  开机时已经静默拉起（没有窗口、不开浏览器），由 autostart.vbs 负责。
  所以开机后直接双击图标就行，不用等它启动。

停止
  双击「停止控制台.bat」。
  开机静默启动的实例没有窗口可关，所以单独给了这个入口；
  如果是你自己双击 exe 起的（有一个黑色窗口），关窗即停。
  各 AI 服务（Ollama / ComfyUI / 工作台 / AstrBot / VCClient）不受影响。

重复双击
  不会起第二个实例：检测到已经在跑，只会帮你再开一次浏览器。

换端口（9000 被占用时）
  $Name.exe --port 9001

它做了什么
  只做三件事：并发探活 5 个服务（以端口为准）、聚合显存/内存、托管单页前端。
  后端零第三方依赖。

注意
  这个包不需要装 Python，但它读的服务路径来自 config.py 里的绝对路径
  （D:\AI\...）。换机器用之前，先把那些路径改成那边实际的路径。

重新打包
  在源码目录运行：powershell -ExecutionPolicy Bypass -File .\build-package.ps1
"@
if ($Profile -eq "portable") {
    $readme += @"

给别人用的这一份（portable 档）
  1. 把 settings.example.json 复制成 settings.json，把 astrbot_root 改成你机器上
     AstrBot 的安装目录（到包含 main.py 的那一层）
  2. 重启本程序，机器人面板会自动读出你自己 AstrBot 配置里的对话 provider，
     以及这条 provider 上真正可用的模型
  3. 不预设「聊天模式 / 游戏模式」：换模型就用面板上的「对话模型」下拉，切换后
     AstrBot 会自动重启生效
"@
}

$readmePath = Join-Path $target "使用说明.txt"
Set-Content -LiteralPath $readmePath -Value $readme -Encoding utf8BOM

# 停止入口：bat 内容保持纯 ASCII（cmd 处理 UTF-8 中文会丢参数，见交接文档），
# 用 %~dp0*.exe 找到旁边的可执行文件，不写死中文文件名。
$stopBat = @"
@echo off
rem ASCII only. Finds the exe next to this script and asks it to stop.
for %%f in ("%~dp0*.exe") do "%%f" --stop
timeout /t 3 >nul
"@
Set-Content -LiteralPath (Join-Path $target "停止控制台.bat") -Value $stopBat -Encoding ascii

# 打开面板：双击不闪黑窗口 —— 用 wscript 隐藏拉起 exe，exe 自己负责开浏览器。
# 同样纯 ASCII + 扫目录找 exe（中文文件名不写进脚本里）。
$openVbs = @'
' Open the console panel in the default browser. ASCII only.
Option Explicit
Dim sh, fso, here, f, exePath
Set sh = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
here = fso.GetParentFolderName(WScript.ScriptFullName)
exePath = ""
For Each f In fso.GetFolder(here).Files
  If LCase(fso.GetExtensionName(f.Name)) = "exe" Then exePath = f.Path
Next
If exePath = "" Then
  MsgBox "Console executable not found next to this script.", 16, "Local AI Console"
  WScript.Quit 1
End If
sh.Run """" & exePath & """", 0, False
'@
Set-Content -LiteralPath (Join-Path $target "打开面板.vbs") -Value $openVbs -Encoding ascii

$files = Get-ChildItem $target -Recurse -File
$size = ($files | Measure-Object Length -Sum).Sum
Write-Host ("[4/4] 完成：{0}" -f $exe)
Write-Host ("      体积 {0:N1} MB / {1} 个文件" -f ($size / 1MB), $files.Count)
Write-Host ""
Write-Host "验证命令（不要用 Get-NetTCPConnection，权限不足时会整条失败）："
Write-Host '  $c = New-Object System.Net.Sockets.TcpClient; $c.Connect("127.0.0.1",9000); $c.Close()'
Write-Host '  Invoke-WebRequest http://127.0.0.1:9000/api/health -UseBasicParsing'
