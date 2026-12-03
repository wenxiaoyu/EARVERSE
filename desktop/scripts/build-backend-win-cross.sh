#!/usr/bin/env bash
# 在 Linux 上交叉构建「Windows」后端运行时（供 Gitee Go / Linux CI 产出 .exe 用）。
# 产物：
#   desktop/resources/python/   Windows 版便携 Python（python.exe）
#   desktop/resources/wheels/   Windows 版依赖 wheel（win_amd64）
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DESKTOP_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
RES="$DESKTOP_DIR/resources"

PBS_VERSION="3.12.16"
PBS_RELEASE="20261201"
PBS_BASE="https://github.com/astral-sh/python-build-standalone/releases/download"
PBS_MIRROR="${EARVERSE_PBS_MIRROR:-https://ghproxy.net/https://github.com}"

log() { printf '[build-backend-win] %s\n' "$*"; }

f="cpython-${PBS_VERSION}+${PBS_RELEASE}-x86_64-pc-windows-msvc-install_only.tar.gz"
url="$PBS_BASE/${PBS_RELEASE}/${f}"

# 1) Windows 便携 Python
PY_DIR="$RES/python"
if [ ! -f "$PY_DIR/python.exe" ]; then
  tmp="$(mktemp -d)"
  log "下载 Windows 便携 Python：$f"
  if ! curl -fSL --connect-timeout 10 --retry 2 --max-time 900 "$url" -o "$tmp/py.tar.gz" 2>/dev/null; then
    log "官方源失败，尝试镜像…"
    curl -fSL --connect-timeout 10 --retry 2 --max-time 900 \
      "$PBS_MIRROR/astral-sh/python-build-standalone/releases/download/${PBS_RELEASE}/${f}" \
      -o "$tmp/py.tar.gz" || { echo "下载失败" >&2; exit 1; }
  fi
  mkdir -p "$RES"
  rm -rf "$PY_DIR"
  tar -xzf "$tmp/py.tar.gz" -C "$tmp"
  mv "$tmp/python" "$PY_DIR"
  rm -rf "$tmp"
fi
log "Windows 便携 Python 就绪（python.exe）"

# 2) Windows 依赖 wheels（本机 pip 交叉下载 win_amd64 wheel）
WHEELS="$RES/wheels"
mkdir -p "$WHEELS"
REQ="$DESKTOP_DIR/../app/backend/requirements.txt"
log "下载 Windows 依赖 wheels → $WHEELS"
if ! python3 -m pip download --disable-pip-version-check \
    --platform win_amd64 --python-version 3.12 --only-binary=:all: \
    -r "$REQ" -d "$WHEELS" -i https://pypi.tuna.tsinghua.edu.cn/simple 2>/dev/null; then
  python3 -m pip download --disable-pip-version-check \
    --platform win_amd64 --python-version 3.12 --only-binary=:all: \
    -r "$REQ" -d "$WHEELS"
fi
log "完成"
