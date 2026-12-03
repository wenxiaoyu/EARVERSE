// 耳界 EARVERSE · Electron 主进程
// 职责：单实例 → 麦克风授权 → 启动后端 → 健康检查 → 原生窗口 → 托盘常驻 → 退出回收。
const { app, BrowserWindow, Tray, Menu, session, nativeImage, dialog, shell } = require("electron");
const path = require("path");
const fs = require("fs");
const backend = require("./backend");
const { checkForUpdate } = require("./update-check");

app.setName("EARVERSE");

let mainWindow = null;
let tray = null;
let isQuitting = false;
let port = 0;
let cleanedUp = false;

const gotLock = app.requestSingleInstanceLock();
if (!gotLock) {
  app.quit();
} else {
  app.on("second-instance", () => showWindow());

  // 安全基线：禁止新窗口、禁止导航到本地地址以外；外部 http(s) 链接用系统浏览器打开
  app.on("web-contents-created", (_e, contents) => {
    contents.setWindowOpenHandler(({ url }) => {
      if (/^https?:\/\//i.test(url)) {
        shell.openExternal(url);
      }
      return { action: "deny" };
    });
    contents.on("will-navigate", (event, url) => {
      if (!url.startsWith(`http://127.0.0.1:${port}`)) event.preventDefault();
    });
  });

  app.whenReady().then(async () => {
    // 麦克风/摄像头授权：只放行 media（录音）
    session.defaultSession.setPermissionRequestHandler((_wc, permission, callback) => {
      callback(permission === "media");
    });

    const dataDir = app.getPath("userData");
    const log = fs.createWriteStream(path.join(dataDir, "backend.log"), { flags: "a" });
    log.write(`\n[earverse] 启动 ${new Date().toISOString()}\n`);

    try {
      await backend.ensureRuntimeVenv(log);
      port = await backend.getFreePort();
      await backend.startBackend(port, dataDir, log);
      await backend.waitForHealth(port);
    } catch (err) {
      log.write(`[earverse] 启动失败：${err && err.message}\n`);
      log.end();
      dialog.showErrorBox(
        "启动失败",
        `后端服务未能启动：\n${(err && err.message) || err}\n\n日志：${path.join(dataDir, "backend.log")}`
      );
      app.quit();
      return;
    }

    createWindow(port);
    createTray();

    // 启动后延迟静默检查更新（仅在有新版本时弹窗）
    setTimeout(() => checkForUpdate({ silent: true }), 5000);
  });
}

function createWindow(p) {
  mainWindow = new BrowserWindow({
    width: 1200,
    height: 800,
    minWidth: 900,
    minHeight: 600,
    title: "耳界 EARVERSE",
    backgroundColor: "#171729",
    show: false,
    webPreferences: {
      preload: path.join(__dirname, "preload.js"),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true,
    },
  });

  mainWindow.once("ready-to-show", () => mainWindow.show());
  mainWindow.loadURL(`http://127.0.0.1:${p}`);

  mainWindow.on("close", (e) => {
    if (!isQuitting) {
      e.preventDefault();
      mainWindow.hide();
    }
  });
  mainWindow.on("closed", () => {
    mainWindow = null;
  });
}

function trayIcon() {
  const candidates = [
    path.join(__dirname, "build", "trayTemplate.png"),
    path.join(__dirname, "build", "icon.png"),
  ];
  for (const c of candidates) {
    if (fs.existsSync(c)) {
      const img = nativeImage.createFromPath(c);
      if (!img.isEmpty()) {
        const t = img.resize({ width: 16, height: 16 });
        if (process.platform === "darwin") t.setTemplateImage(true);
        return t;
      }
    }
  }
  return nativeImage.createEmpty();
}

function createTray() {
  const icon = trayIcon();
  tray = new Tray(icon);
  tray.setToolTip("耳界 EARVERSE");
  tray.setContextMenu(
    Menu.buildFromTemplate([
      { label: "打开耳界", click: () => showWindow() },
      { label: "检查更新", click: () => checkForUpdate() },
      { type: "separator" },
      {
        label: "退出",
        click: () => {
          isQuitting = true;
          app.quit();
        },
      },
    ])
  );
  tray.on("click", () => showWindow());
}

function showWindow() {
  if (!mainWindow) return;
  if (mainWindow.isMinimized()) mainWindow.restore();
  mainWindow.show();
  mainWindow.focus();
}

app.on("activate", () => showWindow());

// 常驻托盘：所有窗口关闭不退出（macOS/Windows 一致）
app.on("window-all-closed", () => {
  /* 保持运行，托盘可再次打开 */
});

app.on("before-quit", () => {
  isQuitting = true;
});

app.on("will-quit", (e) => {
  if (cleanedUp) return;
  e.preventDefault();
  backend.stopBackend().finally(() => {
    cleanedUp = true;
    app.quit();
  });
});
