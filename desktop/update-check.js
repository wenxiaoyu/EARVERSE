// 更新提醒：查 Gitee raw 上的 version.json → 百度网盘下载（国内直连，无需备案）。
// 版本文件：仓库根目录 version.json，形如
//   { "version": "0.1.1", "pan": "https://pan.baidu.com/s/xxx", "code": "abcd" }
const https = require("https");
const { app, dialog, shell, clipboard } = require("electron");

// raw.giteeusercontent.com 国内可访问；必要时自动跟随重定向
const VERSION_URL = "https://raw.giteeusercontent.com/fish/earverse/raw/main/version.json";

function versionParts(v) {
  return String(v || "")
    .trim()
    .replace(/^v/i, "")
    .split(".")
    .map((n) => parseInt(n, 10) || 0);
}

function isNewer(a, b) {
  const pa = versionParts(a);
  const pb = versionParts(b);
  for (let i = 0; i < 3; i++) {
    if (pa[i] > pb[i]) return true;
    if (pa[i] < pb[i]) return false;
  }
  return false;
}

function fetchJson(url, redirects = 3) {
  return new Promise((resolve, reject) => {
    const req = https.get(url, { timeout: 10000 }, (res) => {
      if (res.statusCode >= 300 && res.statusCode < 400 && res.headers.location) {
        res.resume();
        if (redirects <= 0) return reject(new Error("重定向次数过多"));
        return resolve(fetchJson(res.headers.location, redirects - 1));
      }
      if (res.statusCode !== 200) {
        res.resume();
        return reject(new Error(`HTTP ${res.statusCode}`));
      }
      let data = "";
      res.on("data", (c) => (data += c));
      res.on("end", () => {
        try {
          resolve(JSON.parse(data));
        } catch (e) {
          reject(e);
        }
      });
    });
    req.on("error", reject);
    req.on("timeout", () => {
      req.destroy();
      reject(new Error("请求超时"));
    });
  });
}

async function checkForUpdate({ silent = false } = {}) {
  let info;
  try {
    info = await fetchJson(VERSION_URL);
  } catch (e) {
    if (!silent) {
      dialog.showMessageBox({
        type: "info",
        title: "检查更新",
        message: "检查更新失败",
        detail: `无法获取版本信息：${e.message}`,
      });
    }
    return { error: e.message };
  }

  const latest = String((info && info.version) || "").trim();
  const current = app.getVersion();
  if (!latest) {
    if (!silent) {
      dialog.showMessageBox({
        type: "info",
        title: "检查更新",
        message: "检查更新失败",
        detail: "版本文件缺少 version 字段",
      });
    }
    return { error: "missing version" };
  }

  if (isNewer(latest, current)) {
    const pan = String((info && info.pan) || "").trim();
    const code = String((info && info.code) || "").trim();
    const { response } = await dialog.showMessageBox({
      type: "info",
      title: "发现新版本",
      message: `新版本 ${latest} 已发布`,
      detail: `当前版本 ${current}\n下载：百度网盘${code ? `（提取码 ${code}）` : ""}`,
      buttons: ["立即下载", "稍后"],
      defaultId: 0,
      cancelId: 1,
    });
    if (response === 0) {
      if (code) {
        try {
          clipboard.writeText(code);
        } catch (_) {
          /* 忽略剪贴板失败，提取码已显示在弹窗里 */
        }
      }
      if (pan) shell.openExternal(pan);
    }
    return { hasUpdate: true, latest };
  }

  if (!silent) {
    dialog.showMessageBox({
      type: "info",
      title: "检查更新",
      message: "已是最新版本",
      detail: `当前 ${current}`,
    });
  }
  return { hasUpdate: false, latest };
}

module.exports = { checkForUpdate };
