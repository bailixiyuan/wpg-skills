# 安装仓库内全部 wpg 技能到当前用户
# 用法：powershell -ExecutionPolicy Bypass -File .\install.ps1

$ErrorActionPreference = 'Stop'
$src = $PSScriptRoot
$destRoot = Join-Path $env:USERPROFILE '.trae-cn\skills'

if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
  Write-Host '未找到 python，请先安装 Python 3.9+ 并加入 PATH。' -ForegroundColor Red
  exit 1
}

New-Item -ItemType Directory -Force -Path $destRoot | Out-Null
Get-ChildItem $src -Directory | Where-Object { $_.Name -like 'wpg-*' } | ForEach-Object {
  $dest = Join-Path $destRoot $_.Name
  New-Item -ItemType Directory -Force -Path $dest | Out-Null
  Copy-Item -Path (Join-Path $_.FullName '*') -Destination $dest -Recurse -Force
  Write-Host "已安装 $($_.Name) -> $dest"
}

Write-Host '完成。首次使用时各技能会提示登录，凭据只保存在本机。'
