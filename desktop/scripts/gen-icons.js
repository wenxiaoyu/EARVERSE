// 用 Electron 渲染把 logo.svg 转成 512x512 的 icon.png + 32x32 托盘图。
// electron-builder 会从 icon.png 自动生成 mac icns / win ico。
const { app, BrowserWindow } = require("electron");
const fs = require("fs");
const path = require("path");

const desktopDir = path.join(__dirname, "..");
const svgPath = path.join(desktopDir, "..", "app", "frontend", "public", "logo.svg");
const buildDir = path.join(desktopDir, "build");
const SIZE = 512;

const svg = fs.readFileSync(svgPath, "utf8");
const html = `<!doctype html><html><head><style>
  html,body{margin:0;width:${SIZE}px;height:${SIZE}px;overflow:hidden;background:#171729}
  .box{width:${SIZE}px;height:${SIZE}px;display:flex;align-items:center;justify-content:center}
  .box svg{width:70%;height:70%}
</style></head><body><div class="box">${svg}</div></body></html>`;

async function main() {
  await app.whenReady();
  const win = new BrowserWindow({
    width: SIZE,
    height: SIZE,
    show: false,
    frame: false,
    webPreferences: { backgroundThrottling: false, offscreen: true },
  });
  await win.loadURL("data:text/html;charset=utf-8," + encodeURIComponent(html));
  await new Promise((r) => setTimeout(r, 1000));

  const image = await win.webContents.capturePage({ x: 0, y: 0, width: SIZE, height: SIZE });
  const png = image.toPNG();
  if (!png || png.length < 100) {
    console.error("[gen-icons] 捕获结果为空，退出");
    win.destroy();
    app.exit(1);
    return;
  }

  fs.mkdirSync(buildDir, { recursive: true });
  fs.writeFileSync(path.join(buildDir, "icon.png"), png);
  fs.writeFileSync(
    path.join(buildDir, "trayTemplate.png"),
    image.resize({ width: 32, height: 32 }).toPNG()
  );
  console.log(`[gen-icons] 已生成 build/icon.png (${png.length} bytes) 与 build/trayTemplate.png`);
  win.destroy();
  app.quit();
}

main().catch((err) => {
  console.error("[gen-icons] 失败：", err);
  app.exit(1);
});
