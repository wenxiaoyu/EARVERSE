// 后端进程管理：定位 Python、引导运行时、spawn uvicorn、健康检查、回收。
// 打包态：便携 Python + 离线 wheels 在 userData 建 venv；开发态：复用仓库 .venv。
const { spawn } = require("child_process");
const net = require("net");
const http = require("http");
const fs = require("fs");
const path = require("path");
const { app } = require("electron");

let child = null;

function isPackaged() {
  return app.isPackaged;
}

function repoRoot() {
  return path.join(__dirname, "..");
}

function resourcesPath() {
  return process.resourcesPath;
}

// 内置/仓库 Python 解释器（不依赖 venv）
function bundledPython() {
  if (!isPackaged()) {
    const candidates = [
      path.join(repoRoot(), ".venv", "bin", "python"),
      path.join(repoRoot(), ".venv", "Scripts", "python.exe"),
    ];
    for (const c of candidates) {
      if (fs.existsSync(c)) return c;
    }
    return process.env.PYTHON || "python3";
  }
  const rp = resourcesPath();
  const candidates = [
    path.join(rp, "python", "bin", "python3"),
    path.join(rp, "python", "python.exe"),
  ];
  for (const c of candidates) {
    if (fs.existsSync(c)) return c;
  }
  throw new Error("内置 Python 运行时缺失（resources/python）");
}

function runtimeVenvDir() {
  return path.join(app.getPath("userData"), "runtime", "venv");
}

// 实际启动后端的解释器：打包态用 userData 下的运行时 venv，开发态用仓库 .venv
function runtimePython() {
  if (!isPackaged()) return bundledPython();
  const dir = runtimeVenvDir();
  const win = path.join(dir, "Scripts", "python.exe");
  const unix = path.join(dir, "bin", "python");
  return fs.existsSync(win) ? win : unix;
}

function backendSourceDir() {
  return isPackaged()
    ? path.join(resourcesPath(), "app", "backend")
    : path.join(repoRoot(), "app", "backend");
}

function run(log, cmd, args) {
  return new Promise((resolve, reject) => {
    const p = spawn(cmd, args, { stdio: ["ignore", "pipe", "pipe"] });
    if (log) {
      p.stdout.on("data", (d) => log.write(d));
      p.stderr.on("data", (d) => log.write(d));
    }
    p.on("error", reject);
    p.on("exit", (code) => {
      if (code === 0) resolve();
      else reject(new Error(`${cmd} ${args.join(" ")} 退出码 ${code}`));
    });
  });
}

// 打包态首次启动：用内置 Python 建 venv + 离线安装依赖（wheels 随包分发）。
// 注意：python -m venv 会把 venv/bin/python 做成指向内置 Python 的符号链接，
// 而内置 Python 位于 app 包内，app 一旦被移动/重装（如构建目录 → /Applications），
// 旧链接就断链。因此这里记录“创建时用的 basePython 路径”，每次启动校验：
// 路径变了或 venv 的 python 不可用，就删掉重建。
async function ensureRuntimeVenv(log) {
  if (!isPackaged()) return; // 开发态直接用仓库 .venv
  const dir = runtimeVenvDir();
  const done = path.join(path.dirname(dir), ".bootstrapped");
  const basePython = bundledPython();

  let marker = "";
  try {
    marker = fs.readFileSync(done, "utf8").trim();
  } catch {
    /* 无标记 */
  }
  const venvUsable = fs.existsSync(runtimePython());
  if (marker === basePython && venvUsable) return;

  if (fs.existsSync(dir)) {
    log.write("[backend] 运行时路径变化或 venv 失效，重建 venv …\n");
    fs.rmSync(dir, { recursive: true, force: true });
  }
  fs.rmSync(done, { force: true });

  log.write(`[backend] 首次启动：在 ${dir} 建立运行时 venv …\n`);
  await run(log, basePython, ["-m", "venv", dir]);

  const py = runtimePython();
  const wheels = path.join(resourcesPath(), "wheels");
  const req = path.join(backendSourceDir(), "requirements.txt");
  await run(log, py, [
    "-m", "pip", "install", "--disable-pip-version-check",
    "--no-index", "--find-links", wheels, "-r", req,
  ]);
  fs.writeFileSync(done, basePython);
  log.write("[backend] 运行时 venv 就绪\n");
}

function getFreePort() {
  return new Promise((resolve, reject) => {
    const srv = net.createServer();
    srv.unref();
    srv.on("error", reject);
    srv.listen(0, "127.0.0.1", () => {
      const port = srv.address().port;
      srv.close(() => resolve(port));
    });
  });
}

function startBackend(port, dataDir, log) {
  return new Promise((resolve, reject) => {
    const py = runtimePython();
    const cwd = backendSourceDir();
    const env = { ...process.env, EARVERSE_DATA_DIR: dataDir };
    const args = [
      "-m", "uvicorn", "app.main:app",
      "--host", "127.0.0.1", "--port", String(port),
    ];
    log.write(`[backend] ${py} ${args.join(" ")}\n`);
    child = spawn(py, args, { cwd, env, stdio: ["ignore", "pipe", "pipe"] });
    child.stdout.on("data", (d) => log.write(d));
    child.stderr.on("data", (d) => log.write(d));
    child.once("error", (err) => {
      child = null;
      reject(err);
    });
    child.once("exit", (code, signal) => {
      log.write(`[backend] 退出 code=${code} signal=${signal}\n`);
      child = null;
    });
    resolve();
  });
}

function stopBackend() {
  return new Promise((resolve) => {
    const p = child;
    child = null;
    if (!p) return resolve();
    let settled = false;
    const done = () => {
      if (!settled) {
        settled = true;
        resolve();
      }
    };
    p.once("exit", done);
    try {
      p.kill("SIGTERM");
    } catch (_) {
      /* 已退出 */
    }
    setTimeout(() => {
      if (!settled) {
        try {
          p.kill("SIGKILL");
        } catch (_) {
          /* ignore */
        }
      }
    }, 3000);
    setTimeout(done, 4000); // 兜底
  });
}

function waitForHealth(port, timeoutMs = 60000) {
  return new Promise((resolve, reject) => {
    const start = Date.now();
    const tryOnce = () => {
      const req = http.get(
        { host: "127.0.0.1", port, path: "/api/health", timeout: 2000 },
        (res) => {
          res.resume();
          if (res.statusCode === 200) return resolve();
          retry();
        }
      );
      req.on("error", retry);
      req.on("timeout", () => {
        req.destroy();
        retry();
      });
    };
    const retry = () => {
      if (Date.now() - start > timeoutMs) {
        return reject(new Error("后端服务启动超时（60s）"));
      }
      setTimeout(tryOnce, 500);
    };
    tryOnce();
  });
}

module.exports = {
  isPackaged,
  ensureRuntimeVenv,
  getFreePort,
  startBackend,
  stopBackend,
  waitForHealth,
};
