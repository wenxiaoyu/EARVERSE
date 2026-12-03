#!/usr/bin/env bash
# 构建桌面后端运行时：便携 Python（python-build-standalone，可重定位）+ 依赖 wheels（离线安装源）。
# 产物：
#   desktop/resources/python/   便携 Python 运行时（打包后首启时用于建 venv）
#   desktop/resources/wheels/   后端依赖 wheel（首启时离线安装）
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DESKTOP_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
RES="$DESKTOP_DIR/resources"

# python-build-standalone 版本与发布 tag
PBS_VERSION="3.12.16"
PBS_RELEASE="20261201"
PBS_BASE="https://github.com/astral-sh/python-build-standalone/releases/download"
# 国内镜像加速（可被 EARVERSE_CN=1 或 --cn 触发）
PBS_MIRROR="${EARVERSE_PBS_MIRROR:-https://ghproxy.net/https://github.com}"

log() { printf '[build-backend] %s\n' "$*"; }

os=""; arch=""; target=""
case "$(uname -s)" in
  Darwin) os="apple-darwin" ;;
  Linux)  os="unknown-linux-gnu" ;;
  *) echo "[build-backend] 暂不支持 $(uname -s)" >&2; exit 1 ;;
esac
case "$(uname -m)" in
  arm64|aarch64) arch="aarch64" ;;
  x86_64|amd64)  arch="x86_64" ;;
  *) echo "[build-backend] 暂不支持 $(uname -m)" >&2; exit 1 ;;
esac
target="${arch}-${os}"

f="cpython-${PBS_VERSION}+${PBS_RELEASE}-${target}-install_only.tar.gz"
url="$PBS_BASE/${PBS_RELEASE}/${f}"

# 1) 便携 Python
PY_DIR="$RES/python"
if [ ! -x "$PY_DIR/bin/python3" ]; then
  tmp="$(mktemp -d)"
  log "下载便携 Python：$f"
  if ! curl -fSL --connect-timeout 10 --retry 2 --max-time 900 "$url" -o "$tmp/py.tar.gz" 2>/dev/null; then
    log "官方源失败，尝试镜像…"
    curl -fSL --connect-timeout 10 --retry 2 --max-time 900 \
      "$PBS_MIRROR/astral-sh/python-build-standalone/releases/download/${PBS_RELEASE}/${f}" \
      -o "$tmp/py.tar.gz" \
      || { echo "[build-backend] Python 下载失败" >&2; exit 1; }
  fi
  mkdir -p "$RES"
  rm -rf "$PY_DIR"
  tar -xzf "$tmp/py.tar.gz" -C "$tmp"
  # 压缩包内顶层目录名为 python/，整体移动到目标位置
  mv "$tmp/python" "$PY_DIR"
  rm -rf "$tmp"
fi
log "便携 Python：$("$PY_DIR/bin/python3" --version 2>&1)"

# 2) 依赖 wheels（用便携 Python 的 pip 下载，保证与运行时 ABI 一致）
WHEELS="$RES/wheels"
mkdir -p "$WHEELS"
REQ="$DESKTOP_DIR/../app/backend/requirements.txt"
log "下载依赖 wheels → $WHEELS"
if ! "$PY_DIR/bin/python3" -m pip download --disable-pip-version-check \
    -r "$REQ" -d "$WHEELS" -i https://pypi.tuna.tsinghua.edu.cn/simple 2>/dev/null; then
  "$PY_DIR/bin/python3" -m pip download --disable-pip-version-check \
    -r "$REQ" -d "$WHEELS"
fi
log "完成"
