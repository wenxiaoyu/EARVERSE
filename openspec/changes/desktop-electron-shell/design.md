# Design — 桌面应用化（Electron 壳）

## 1. 架构：Electron 主进程 + Python sidecar

```
双击 EARVERSE.app / EARVERSE.exe
        │
        ▼
Electron 主进程 (desktop/main.js)
   ├─ 1. requestSingleInstanceLock() 防多开
   ├─ 2. 取空闲端口（动态，避免 8000 冲突）
   ├─ 3. spawn 内置 Python → uvicorn app.main:app（127.0.0.1:port）
   ├─ 4. 轮询 /api/health 直到就绪
   ├─ 5. BrowserWindow 加载 http://127.0.0.1:port
   ├─ 6. 托盘常驻；关窗=隐藏到托盘
   └─ 7. 退出：SIGTERM → 超时 SIGKILL 回收 Python
```

前端 `app/frontend` 与后端 `app/backend` 业务代码零改动。FastAPI 继续托管 `dist` + `/api`，Electron 只把浏览器窗口替换为原生窗口。

## 2. 后端打包：便携 Python + venv（不用 PyInstaller）

**决策**：复用 install.sh 已验证的"下载便携 Python → 建 venv → pip install requirements"逻辑，把整套运行时打入安装包 `resources/`。

理由：
- PyInstaller 打 FastAPI + pydantic v2 + uvicorn 易踩隐藏导入/多进程坑，风险高、收益低。
- 现有 install.sh 已证明这套逻辑在 macOS / Windows 都可靠，直接复用。
- 体积 +60~100MB（Python 运行时 + venv），总包 ~200MB 量级，符合预期。

## 3. 端口：动态分配

主进程用 `net.createServer().listen(0)` 取一个空闲端口，关掉临时 server 后把端口号传给 uvicorn（`--port`）和 webview URL。不写死 8000。

## 4. 数据目录外置（唯一的后端改动）

现状：`app/backend/app/main.py` 中

```python
DB_PATH = Path(__file__).resolve().parents[2] / "backend" / "data" / "profiles.db"
RECITATION_AUDIO_DIR = DB_PATH.parent / "recitation_audio"
# tts-cache 与 env.config.json 均挂在 DB_PATH.parent 下
```

打包后 `.app`/`.exe` 内部只读（macOS 签名、Windows Program Files），用户数据必须外置。

**改动**：`main.py` 顶部读取环境变量：

```python
DATA_DIR = Path(os.environ["EARVERSE_DATA_DIR"]) if os.environ.get("EARVERSE_DATA_DIR") else None
DB_PATH = (DATA_DIR or Path(__file__).resolve().parents[2] / "backend" / "data") / "profiles.db"
RECITATION_AUDIO_DIR = DB_PATH.parent / "recitation_audio"
```

`load_config(DB_PATH.parent)` / `save_config(cfg, DB_PATH.parent)` / tts-cache 路径已挂在 `DB_PATH.parent`，自动跟随外置目录，无需逐处改。**未设置 `EARVERSE_DATA_DIR` 时行为与现状完全一致**（向后兼容，pytest 不受影响）。

桌面侧数据目录：
- macOS：`~/Library/Application Support/EARVERSE/`
- Windows：`%APPDATA%\EARVERSE\`
- 通过 Electron `app.getPath("userData")` 取得，spawn 后端时写入 `EARVERSE_DATA_DIR`。

## 5. 麦克风权限（选 Electron 的核心原因）

Electron 内 `getUserMedia` + Web Audio（AudioContext/ScriptProcessorNode/AnalyserNode）+ `MediaRecorder` 与 Chromium 行为一致，业务代码零改动。

- **macOS**：
  - `electron-builder.yml` 的 `mac.extendInfo.NSMicrophoneUsageDescription` 写明用途文案。
  - `entitlements.mac.plist` 加 `com.apple.security.device.audio-input = true`。
- **主进程**：`session.defaultSession.setPermissionRequestHandler((wc, permission, cb) => cb(permission === "media"))` 放行媒体权限。
- **Windows**：Chromium 走系统麦克风提示，无额外配置。

`speechSynthesis`（浏览器 TTS 兜底）在 Electron 里同样可用。

## 6. 生命周期

- **单实例**：`app.requestSingleInstanceLock()` 失败即退出，第二次启动时聚焦已有窗口。
- **关窗**：`window.on("close", e => { e.preventDefault(); window.hide(); })` 隐藏到托盘（除非用户从托盘"退出"）。
- **退出**：`before-quit` 置标志位；先 `child.kill("SIGTERM")`，超时 3s 未退出再 `SIGKILL`，防止孤儿 uvicorn。
- **macOS Dock**：窗口显示时 Dock 正常；`activate` 事件恢复窗口。

## 7. 打包（electron-builder）

```yaml
appId: com.earverse.app
productName: 耳界 EARVERSE
directories: { output: desktop/release }
files: [ "main.js", "backend.js", "preload.js", "build/**" ]
extraResources:
  - { from: "resources/python", to: "python" }      # 便携 Python + venv
  - { from: "../app", to: "app" }                   # 后端 + 前端 dist
mac:
  target: [ dmg, zip ]
  extendInfo: { NSMicrophoneUsageDescription: "..." }
  entitlements: build/entitlements.mac.plist
win:
  target: [ nsis ]
```

- macOS 产物在 macOS 上构建，Windows 在 Windows/CI（GitHub Actions 双 runner）上构建。
- 第一阶段**不签名**；macOS 用户右键"打开"绕过 Gatekeeper，后续再补签名/公证。

## 8. 构建脚本

- `desktop/scripts/build-backend.sh` / `.ps1`：下载便携 Python → 建 venv → `pip install -r app/backend/requirements.txt` → 产出 `desktop/resources/python/`。
- `desktop/scripts/build.sh` / `.ps1`：前端 `npm run build` → 调 build-backend → `electron-builder`。
- 开发态 `desktop/package.json` 提供 `npm run dev`（electron . 直接跑，backend.js 用本地 venv）。

## 9. 后端 spawn 细节

- 定位 Python：打包态在 `process.resourcesPath/python/...`，开发态在 `app/../.venv/bin/python`（复用现有 `.venv`）。
- `cwd` 设为 `app/backend`，`env` 注入 `EARVERSE_DATA_DIR`。
- stdout/stderr 转发到主进程日志（写到 userData 的 `backend.log`），便于排障。
- 健康检查：轮询 `GET http://127.0.0.1:port/api/health`（已有该端点），超时 30s 报错并弹提示。

## 10. 接口不变

后端 HTTP API 全部不变；唯一新增是环境变量 `EARVERSE_DATA_DIR`（可选，不影响现有调用方）。
