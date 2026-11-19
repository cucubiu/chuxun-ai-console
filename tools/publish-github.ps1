<#
  把仓库推到 GitHub（这个脚本只做"推送"，不碰你的代码）

  用法（VPN 打开后）：
    powershell -ExecutionPolicy Bypass -File .\tools\publish-github.ps1 -User <你的用户名>

  它会：
    1. 检查 github.com 能不能连上（连不上就直接告诉你，不会瞎试）
    2. 配置 origin（如果还没有）
    3. 推送 main 分支（首次推送会弹 GitHub 登录窗口，浏览器里授权一次即可）

  推送成功后，发布包（zip / 安装包）要手动上传到 Releases 页面：
    https://github.com/<用户名>/chuxun-ai-console/releases/new
    资产在 D:\AI\github-release\
#>
param(
    [Parameter(Mandatory = $true)][string]$User,
    [string]$Repo = "chuxun-ai-console",
    [string]$Branch = "main"
)

$ErrorActionPreference = "Stop"
$root = Split-Path $PSScriptRoot -Parent
Set-Location $root

function Test-GitHub {
    try {
        $response = Invoke-WebRequest "https://github.com" -UseBasicParsing -Method Head -TimeoutSec 8
        return $response.StatusCode -eq 200
    } catch {
        return $false
    }
}

Write-Host "[1/3] 检查 github.com 连通性…"
if (-not (Test-GitHub)) {
    Write-Host "  ✗ 连不上 github.com。请先开 VPN/代理，再重跑这个脚本。" -ForegroundColor Red
    Write-Host "    （api.github.com 通不代表能推送：git 走的是 github.com）"
    exit 1
}
Write-Host "  ✓ 可以连接"

$remote = "https://github.com/$User/$Repo.git"
$exists = git remote 2>$null | Select-String -Pattern '^origin$' -Quiet
if ($exists) {
    $current = git remote get-url origin
    Write-Host "[2/3] origin 已存在：$current"
    if ($current -ne $remote) {
        Write-Host "  改成：$remote"
        git remote set-url origin $remote
    }
} else {
    Write-Host "[2/3] 添加 origin：$remote"
    git remote add origin $remote
}

Write-Host "[3/3] 推送 $Branch → origin（首次会弹 GitHub 登录窗口，浏览器里授权一次）"
git push -u origin $Branch
if ($LASTEXITCODE -ne 0) {
    Write-Host ""
    Write-Host "推送失败。常见原因：" -ForegroundColor Yellow
    Write-Host "  · 仓库还没建：先去 https://github.com/new 建一个叫 $Repo 的空仓库（不要勾 README）"
    Write-Host "  · 登录没完成：重跑一次，登录窗口会再弹"
    exit $LASTEXITCODE
}

Write-Host ""
Write-Host "✓ 代码已推送：https://github.com/$User/$Repo"
Write-Host ""
Write-Host "最后一步：上传发布包"
Write-Host "  1. 打开 https://github.com/$User/$Repo/releases/new"
Write-Host "  2. Tag 填 v0.4.0，标题填「初寻AI控制 v0.4.0」"
Write-Host "  3. 说明贴 docs/RELEASE-0.4.0.md 里的内容"
Write-Host "  4. 附件拖入："
Get-ChildItem "D:\AI\github-release" -File -ErrorAction SilentlyContinue |
    ForEach-Object { Write-Host ("     - " + $_.FullName) }
