# 安装 wpg-create-jira skill 到当前用户，并完成首次登录
# 用法：右键“使用 PowerShell 运行”，或在终端执行：
#   powershell -ExecutionPolicy Bypass -File .\install.ps1

$ErrorActionPreference = 'Stop'
$src = $PSScriptRoot
$dest = Join-Path $env:USERPROFILE '.trae-cn\skills\wpg-create-jira'

if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
  Write-Host '未找到 python，请先安装 Python 3 并加入 PATH。' -ForegroundColor Red
  exit 1
}

if ($src -ne $dest) {
  New-Item -ItemType Directory -Force -Path $dest | Out-Null
  Copy-Item -Path (Join-Path $src '*') -Destination $dest -Recurse -Force
  Write-Host "已安装到 $dest"
} else {
  Write-Host "已位于安装目录 $dest"
}

Write-Host '首次使用请登录（只保存在你本机）：'
python (Join-Path $dest 'scripts\jira.py') login
