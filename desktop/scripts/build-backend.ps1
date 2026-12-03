# 构建桌面后端运行时（Windows）：便携 Python（python-build-standalone）+ 依赖 wheels。
# 产物：
#   desktop/resources/python/   便携 Python 运行时
#   desktop/resources/wheels/   后端依赖 wheel
$ErrorActionPreference = "Stop"
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$DesktopDir = Split-Path -Parent $ScriptDir
$Res = Join-Path $DesktopDir "resources"

$PBS_VERSION = "3.12.16"
$PBS_RELEASE = "20261201"
$PBS_BASE = "https://github.com/astral-sh/python-build-standalone/releases/download"
$PBS_MIRROR = if ($env:EARVERSE_PBS_MIRROR) { $env:EARVERSE_PBS_MIRROR } else { "https://ghproxy.net/https://github.com" }

function Log($m) { Write-Host "[build-backend] $m" }

$arch = "x86_64"
if ($env:PROCESSOR_ARCHITECTURE -eq "ARM64") { $arch = "aarch64" }

$f = "cpython-$PBS_VERSION+$PBS_RELEASE-$arch-pc-windows-msvc-install_only.tar.gz"
$url = "$PBS_BASE/$PBS_RELEASE/$f"

# 1) 便携 Python
$PyDir = Join-Path $Res "python"
$PyExe = Join-Path $PyDir "python.exe"
if (-not (Test-Path $PyExe)) {
  $tmp = Join-Path ([System.IO.Path]::GetTempPath()) ("pbs-" + [guid]::NewGuid().ToString("N"))
  New-Item -ItemType Directory -Force -Path $tmp | Out-Null
  $tgz = Join-Path $tmp "py.tar.gz"
  Log "下载便携 Python：$f"
  try {
    Invoke-WebRequest -Uri $url -OutFile $tgz -UseBasicParsing
  } catch {
    Log "官方源失败，尝试镜像…"
    Invoke-WebRequest -Uri "$PBS_MIRROR/astral-sh/python-build-standalone/releases/download/$PBS_RELEASE/$f" -OutFile $tgz -UseBasicParsing
  }
  New-Item -ItemType Directory -Force -Path $Res | Out-Null
  if (Test-Path $PyDir) { Remove-Item -Recurse -Force $PyDir }
  New-Item -ItemType Directory -Force -Path $PyDir | Out-Null
  Log "解压便携 Python…"
  tar -xzf $tgz -C $tmp
  Copy-Item -Path (Join-Path $tmp "python\*") -Destination $PyDir -Recurse -Force
  Remove-Item -Recurse -Force $tmp
}
Log "便携 Python：$(& $PyExe --version 2>&1)"

# 2) 依赖 wheels
$Wheels = Join-Path $Res "wheels"
New-Item -ItemType Directory -Force -Path $Wheels | Out-Null
$Req = Join-Path $DesktopDir "..\app\backend\requirements.txt"
Log "下载依赖 wheels → $Wheels"
try {
  & $PyExe -m pip download --disable-pip-version-check -r $Req -d $Wheels `
    -i https://pypi.tuna.tsinghua.edu.cn/simple
} catch {
  & $PyExe -m pip download --disable-pip-version-check -r $Req -d $Wheels
}
Log "完成"
