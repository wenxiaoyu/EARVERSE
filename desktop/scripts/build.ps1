# 完整打包（Windows）：前端构建 → 后端运行时 → 图标 → electron-builder
$ErrorActionPreference = "Stop"
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$DesktopDir = Split-Path -Parent $ScriptDir
$Root = Split-Path -Parent $DesktopDir

function Log($m) { Write-Host "[build] $m" }

# 1) 前端构建
Log "构建前端…"
Push-Location (Join-Path $Root "app\frontend")
if (-not (Test-Path "node_modules")) { npm install }
npm run build
Pop-Location

# 2) 后端运行时
& (Join-Path $ScriptDir "build-backend.ps1")

# 3) 依赖安装 + 图标
Push-Location $DesktopDir
if (-not (Test-Path "node_modules")) { npm install }
npx electron scripts\gen-icons.js
Pop-Location

# 4) electron-builder
Log "electron-builder --win …"
Push-Location $DesktopDir
npx electron-builder --win
Pop-Location
Log "完成，产物在 $DesktopDir\release\"
