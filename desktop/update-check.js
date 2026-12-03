// 更新提醒：启动时静默检查 + 托盘「检查更新」手动触发。
// 版本源按平台分流：macOS → GitHub Releases；Windows → Gitee Releases。
const https = require("https");
const { app, dialog, shell } = require("electron");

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

function sourceForPlatform() {
  if (process.platform === "darwin") {
    return {
      name: "GitHub",
      api: "https://api.github.com/repos/wenxiaoyu/EARVERSE/releases/latest",
      fallbackUrl: "https://github.com/wenxiaoyu/EARVERSE/releases/latest",
      headers: { "User-Agent": "EARVERSE-Desktop", Accept: "application/vnd.github+json" },
      pick: (rel) => ({ version: rel && (rel.tag_name || rel.name), url: (rel && rel.html_url) || null }),
    };
  }
  return {
    name: "Gitee",
    api: "https://gitee.com/api/v5/repos/fish/earverse/releases?per_page=1",
    fallbackUrl: "https://gitee.com/fish/earverse/releases",
    headers: {},
    pick: (arr) => {
      const rel = Array.isArray(arr) ? arr[0] : arr;
      return { version: rel && (rel.tag_name || rel.name), url: (rel && rel.html_url) || null };
    },
  };
}

function fetchJson(url, headers) {
  return new Promise((resolve, reject) => {
    const req = https.get(url, { headers, timeout: 8000 }, (res) => {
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

async function checkLatest() {
  const src = sourceForPlatform();
  try {
    const payload = await fetchJson(src.api, src.headers);
    const { version, url } = src.pick(payload);
    if (!version) return { source: src.name, error: "暂无已发布的版本" };
    return {
      source: src.name,
      latest: version,
      current: app.getVersion(),
      hasUpdate: isNewer(version, app.getVersion()),
      downloadUrl: url || src.fallbackUrl,
    };
  } catch (e) {
    return { source: src.name, error: e.message };
  }
}

// silent=true：只在有更新时弹窗（用于启动时后台检查）
async function checkForUpdate({ silent = false } = {}) {
  const info = await checkLatest();
  if (info.error) {
    if (!silent) {
      dialog.showMessageBox({
        type: "info",
        title: "检查更新",
        message: "检查更新失败",
        detail: `${info.source}：${info.error}\n（可能尚未发布任何版本）`,
      });
    }
    return info;
  }
  if (info.hasUpdate) {
    const { response } = await dialog.showMessageBox({
      type: "info",
      title: "发现新版本",
      message: `新版本 ${info.latest} 已发布`,
      detail: `当前版本 ${info.current}\n来源：${info.source}`,
      buttons: ["立即下载", "稍后"],
      defaultId: 0,
      cancelId: 1,
    });
    if (response === 0) shell.openExternal(info.downloadUrl);
  } else if (!silent) {
    dialog.showMessageBox({
      type: "info",
      title: "检查更新",
      message: "已是最新版本",
      detail: `当前 ${info.current}（${info.source}）`,
    });
  }
  return info;
}

module.exports = { checkForUpdate };
