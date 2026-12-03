#!/bin/bash
# ============================================================
#  耳界 EARVERSE · macOS 信任脚本
#  作用：去掉 Gatekeeper 隔离属性 + ad-hoc 签名，让 app 能正常打开
#  用法：双击运行。若首次被拦截，右键 → 打开 → 再点「打开」
# ============================================================

APP=""
for p in "/Applications/EARVERSE.app" "$HOME/Applications/EARVERSE.app"; do
  if [ -d "$p" ]; then APP="$p"; break; fi
done

if [ -z "$APP" ]; then
  echo ""
  echo "❌ 没找到 EARVERSE.app"
  echo ""
  echo "请先安装："
  echo "  1. 双击 dmg 安装包"
  echo "  2. 把 EARVERSE.app 拖进「应用程序」文件夹"
  echo "  3. 再回来双击运行本脚本"
  echo ""
  read -p "按回车键退出…"
  exit 1
fi

echo ""
echo "🔧 正在信任：$APP"
echo "  ① 去掉隔离属性…"
xattr -dr com.apple.quarantine "$APP" 2>/dev/null || true
echo "  ② 重新签名…"
if codesign --force --deep --sign - "$APP" 2>/dev/null; then
  echo "  ✅ 签名完成"
else
  echo "  ⚠️ 签名失败，但仍会尝试打开"
fi

echo ""
echo "✅ 完成！正在打开耳界 EARVERSE…"
open "$APP"
echo ""
echo "以后双击 app 图标即可正常使用。"
echo "注意：每次升级安装新版后，重新双击运行本脚本一次即可。"
echo ""
read -p "按回车键退出…"
