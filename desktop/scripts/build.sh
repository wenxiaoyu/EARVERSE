#!/usr/bin/env bash
# 完整打包（macOS）：前端构建 → 后端运行时 → 图标 → electron-builder
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DESKTOP_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
ROOT="$(cd "$DESKTOP_DIR/.." && pwd)"

log() { printf '[build] %s\n' "$*"; }

# 1) 前端构建
log "构建前端…"
cd "$ROOT/app/frontend"
if [ ! -d node_modules ]; then npm install; fi
npm run build

# 2) 后端运行时（便携 Python + wheels）
"$SCRIPT_DIR/build-backend.sh"

# 3) 依赖安装 + 图标
cd "$DESKTOP_DIR"
if [ ! -d node_modules ]; then npm install; fi
npx electron scripts/gen-icons.js

# 4) electron-builder（本地默认不签名；CI 中带证书时自动签名+公证）
export CSC_IDENTITY_AUTO_DISCOVERY=false
log "electron-builder --mac …"
npx electron-builder --mac
log "完成，产物在 $DESKTOP_DIR/release/"
