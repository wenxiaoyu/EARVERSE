// afterPack 钩子：本地/未签名构建时对 macOS .app 做 ad-hoc 签名。
// 让产物从「恶意软件」（Gatekeeper 硬拦截，右键也无法打开）降级为
// 「未验证开发者」（右键 → 打开 即可放行）。
// 仅当显式跳过签名（build.sh 设 CSC_IDENTITY_AUTO_DISCOVERY=false）时触发；
// CI 带证书签名时不触发，避免干扰正式签名。
const fs = require("fs");
const path = require("path");
const { execSync } = require("child_process");

exports.default = async function (context) {
  if (context.electronPlatformName !== "darwin") return;
  if (process.env.CSC_IDENTITY_AUTO_DISCOVERY !== "false") return;

  const apps = fs.readdirSync(context.appOutDir).filter((f) => f.endsWith(".app"));
  if (apps.length === 0) {
    console.log("[after-pack] 未找到 .app，跳过 ad-hoc 签名");
    return;
  }
  const appPath = path.join(context.appOutDir, apps[0]);
  console.log(`[after-pack] 对 ${appPath} 做 ad-hoc 签名（未签名构建 → 可右键打开）`);
  execSync(`codesign --force --deep --sign - "${appPath}"`, { stdio: "inherit" });
};
