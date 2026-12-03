#!/bin/bash
# ============================================================
#  耳界 EARVERSE · macOS 一键安装
#  用法：解压 zip 后双击本脚本，自动完成：
#    挂载 dmg → 复制到「应用程序」→ 去隔离属性 → 签名 → 打开
#  若首次双击被拦截：右键 → 打开 → 再点「打开」
# ============================================================

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

# 1. 找同目录下的 dmg
DMG="$(ls -1 "$SCRIPT_DIR"/*.dmg 2>/dev/null | head -1)"
if [ -z "$DMG" ]; then
  echo ""
  echo "❌ 没找到 dmg 安装包。"
  echo "请确保本脚本和 dmg 解压到了同一个文件夹。"
  read -p "按回车键退出…"
  exit 1
fi

echo ""
echo "📦 挂载安装包：$(basename "$DMG")"
MOUNT_POINT="$(hdiutil attach "$DMG" -nobrowse -readonly 2>/dev/null | grep -o '/Volumes/.*' | tail -1 | sed 's/[[:space:]]*$//')"
if [ -z "$MOUNT_POINT" ]; then
  echo "❌ 挂载失败。"
  read -p "按回车键退出…"
  exit 1
fi

# 2. 找 .app
APP_SRC="$(find "$MOUNT_POINT" -maxdepth 1 -name '*.app' 2>/dev/null | head -1)"
if [ -z "$APP_SRC" ]; then
  echo "❌ dmg 里没找到 .app"
  hdiutil detach "$MOUNT_POINT" -quiet 2>/dev/null || true
  read -p "按回车键退出…"
  exit 1
fi

# 3. 复制到 /Applications
DEST="/Applications/$(basename "$APP_SRC")"
echo "📥 安装到：$DEST"
rm -rf "$DEST"
ditto "$APP_SRC" "$DEST"

# 4. 卸载 dmg
hdiutil detach "$MOUNT_POINT" -quiet 2>/dev/null || true
echo "📦 已卸载安装包"

# 5. 去隔离属性 + ad-hoc 签名
echo "🔧 去隔离属性 + 重新签名…"
xattr -dr com.apple.quarantine "$DEST" 2>/dev/null || true
codesign --force --deep --sign - "$DEST" 2>/dev/null || echo "  ⚠️ 签名失败（仍会尝试打开）"

# 6. 打开
echo "✅ 安装完成，正在打开耳界 EARVERSE…"
open "$DEST"
echo ""
echo "以后在「应用程序」里双击图标即可使用。"
echo "升级新版时：解压新 zip，重新双击运行本脚本即可。"
echo ""
read -p "按回车键退出…"
