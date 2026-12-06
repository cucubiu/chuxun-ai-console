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
    [string]$Profile = "self",
    # 顺手打一个绿色版 zip（给别人发的时候用）
    [switch]$Zip
)

$ErrorActionPreference = "Stop"
$Root = $PSScriptRoot
$Vendor = Join-Path $Root ".packenv\vendor"
$Name = "本地AI控制台"

# ---------------------------------------------------------------- 0) 找 Python
# 顺序：CONSOLE_PYTHON → 本机固定路径 → PATH 上的 python / python3。
# GitHub Actions 上不存在 C:\Users\chuxun，必须能回落到 setup-python 装的那个，
# 否则脚本第 33 行直接 throw，整个 job 11 秒就红（2026-12-06 实测）。
$PyCandidates = @()
if ($env:CONSOLE_PYTHON) { $PyCandidates += $env:CONSOLE_PYTHON }
$PyCandidates += "C:\Users\chuxun\AppData\Local\Programs\Python\Python312\python.exe"
foreach ($cand in @("python", "python3")) {
    $cmd = Get-Command $cand -CommandType Application -ErrorAction SilentlyContinue
    if ($cmd) { $PyCandidates += $cmd.Source }
}
$Py = $null
$pyVer = ""
foreach ($cand in $PyCandidates) {
    if (-not (Test-Path $cand)) { continue }
    $v = & $cand -c "import sys;print('%d.%d.%d' % sys.version_info[:3])" 2>$null
    if ($LASTEXITCODE -eq 0 -and $v) { $Py = $cand; $pyVer = "$v"; break }
}
if (-not $Py) {
    throw "找不到可用的 Python（试过：$($PyCandidates -join ' / ')）。装 3.12，或用 CONSOLE_PYTHON 指向解释器。"
}
Write-Host "[0/4] Python $pyVer -> $Py"

# 5.1 没有 utf8BOM 这个 -Encoding 值；统一走 .NET，5.1 / 7 行为一致
function Write-Utf8Bom([string]$Path, [string]$Text) {
    [System.IO.File]::WriteAllText($Path, $Text, (New-Object System.Text.UTF8Encoding $true))
}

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
# 先请它自己停（--stop 按端口找 pid），停不掉再强行结束 —— 但**只收拾这份产物**：
# 别的 OutDir 里正在跑的实例（自用包）不能被牵连（2026-12-06 实测被误杀过一次）。
$targetExe = Join-Path (Join-Path $OutDir $Name) "$Name.exe"
if (Test-Path $targetExe) {
    & $targetExe --stop *> $null
    Start-Sleep -Milliseconds 800
}
$still = @()
foreach ($p in @(Get-Process -Name $Name -ErrorAction SilentlyContinue)) {
    $pPath = $null
    try { $pPath = $p.Path } catch { }
    if ($pPath -and $pPath.StartsWith($OutDir, [StringComparison]::OrdinalIgnoreCase)) { $still += $p }
}
if ($still.Count -gt 0) {
    Write-Host "      还有实例在跑（本产物目录），强制结束：$($still.Id -join ', ')"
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
  "_说明": "把下面的值改成你机器上的真实情况，保存为同目录的 settings.json 后重启本程序；用不到的键可以删掉",
  "astrbot_root": "D:\\你的\\AstrBot-main",
  "comfyui_output": "D:\\你的\\ComfyUI\\output",
  "ollama_port": 11434,
  "comfyui_port": 8188
}
"@
    Write-Utf8Bom (Join-Path $target "settings.example.json") $sample
}

# ---------------------------------------------------------------- 4) 说明书 + 停止入口 + 体积
$readme = @"
本地 AI 控制台 v0.5.2 · 绿色包
================================

怎么用
  先解压，再双击「打开面板.vbs」→ 默认浏览器自动打开 http://127.0.0.1:9000/
  （别在压缩包里直接双击运行；直接双击「$Name.exe」也行，只是会留一个控制台窗口，关窗即停。）

开机自启
  自用档：开机时已经静默拉起（没有窗口、不开浏览器），由 autostart.vbs 负责。
  这个包里不含自启脚本，也不会往系统里塞任何东西。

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
  这个包不需要装 Python。机器人（AstrBot）的目录通过 settings.json 指定；
  Ollama / ComfyUI 按默认端口探测（11434 / 8188），端口不同可以改 settings.json；
  「AI 工作台」和「VCClient」是本项目另一套自用程序，别人的机器上没有这两张卡片属正常。

重新打包
  在源码目录运行：powershell -ExecutionPolicy Bypass -File .\build-package.ps1
"@
if ($Profile -eq "portable") {
    $readme += @"

需要你自己先准备的（这个程序不替你装，也装不了）
  · Ollama（必需，用来跑模型）：装好后至少要拉一个对话模型，例如
      ollama pull qwen2.5:7b
  · ComfyUI（可选，只在要生图时需要）：自己启动它，本程序只负责发现和连接
  · AstrBot（可选，只在要 QQ 机器人时需要）：装好后把目录填进 settings.json

第一次打开的步骤
  1. 把 settings.example.json 复制成 settings.json
  2. 按你的情况填（用不到的键删掉即可）：
       astrbot_root    AstrBot 安装目录（到包含 main.py 的那一层）
       comfyui_output  ComfyUI 的 output 目录 —— 不填就看不到画廊里的图
       ollama_port     Ollama 端口，默认 11434
       comfyui_port    ComfyUI 端口，默认 8188
  3. 双击「打开面板.vbs」，页面顶部会显示「环境检测：几项就绪」，缺什么会直接
     告诉你下一步怎么做。改完 settings.json 后点一下横幅上的「重新检测」。

关于杀毒软件
  本程序没有数字签名（个人项目），PyInstaller 打出来的 exe 有一定概率被
  Windows Defender 或 360 误报。被拦时选「允许运行」/ 加入白名单即可；
  程序不会联网上传任何东西，所有操作都在本机 127.0.0.1 上。

这一份做了什么、没做什么
  做：并发探活各个本地服务（以端口为准）、聚合显存/内存、托管网页界面。
  没做：不打包 ComfyUI / Ollama / 模型，不带显卡驱动相关环境，
        不替你启动或安装任何服务（所以 N 卡、A 卡都能用，各跑各的环境）。
"@
}

$readmePath = Join-Path $target "使用说明.txt"
Write-Utf8Bom $readmePath $readme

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

if ($Zip) {
    $zipName = "$Name-绿色版.zip"
    $zipPath = Join-Path $OutDir $zipName
    if (Test-Path $zipPath) { Remove-Item $zipPath -Force }
    Compress-Archive -LiteralPath $target -DestinationPath $zipPath -CompressionLevel Optimal
    Write-Host ("      压缩包：{0}（{1:N1} MB）" -f $zipPath, ((Get-Item $zipPath).Length / 1MB))
}
Write-Host ""
Write-Host "验证命令（不要用 Get-NetTCPConnection，权限不足时会整条失败）："
Write-Host '  $c = New-Object System.Net.Sockets.TcpClient; $c.Connect("127.0.0.1",9000); $c.Close()'
Write-Host '  Invoke-WebRequest http://127.0.0.1:9000/api/health -UseBasicParsing'



