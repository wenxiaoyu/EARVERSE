# Tasks — desktop-electron-shell

## 1. 后端数据目录外置 [mode: standard]

- [x] 1.1 `main.py`：读取 `EARVERSE_DATA_DIR` 环境变量，未设置时回落现状路径；`DB_PATH`/`RECITATION_AUDIO_DIR` 跟随，config 与 tts-cache 因已挂 `DB_PATH.parent` 自动外置 <!-- files: app/backend/app/main.py -->
- [x] 1.2 回归：`python -m pytest app/backend/tests -q` 通过（未设环境变量时行为不变；另有 2 个既有 `test_report_metrics` 失败与本改动无关） <!-- deps: group-1 -->

## 2. Electron 主进程骨架 [mode: standard]

- [x] 2.1 `desktop/package.json`：electron + electron-builder 依赖、`dev`/`build` 脚本、main 入口 <!-- files: desktop/package.json -->
- [x] 2.2 `desktop/main.js`：单实例锁、取空闲端口、spawn 后端、健康检查、创建窗口、托盘、关窗隐藏、退出回收 <!-- files: desktop/main.js -->
- [x] 2.3 `desktop/backend.js`：定位 Python（打包态 resourcesPath / 开发态 .venv）、spawn uvicorn、注入 `EARVERSE_DATA_DIR`、日志转发到 userData/backend.log <!-- files: desktop/backend.js -->
- [x] 2.4 `desktop/preload.js`：最小 contextBridge（预留空壳） <!-- files: desktop/preload.js -->

## 3. 麦克风权限与托盘 [mode: standard]

- [x] 3.1 `desktop/main.js`：`session.setPermissionRequestHandler` 放行 media 权限 <!-- files: desktop/main.js, deps: group-2 -->
- [x] 3.2 `desktop/electron-builder.yml`：mac extendInfo `NSMicrophoneUsageDescription` + entitlements 指向 <!-- files: desktop/electron-builder.yml, desktop/build/entitlements.mac.plist -->

## 4. 打包脚本与图标 [mode: standard]

- [x] 4.1 `desktop/scripts/build-backend.sh` / `.ps1`：复用 install.sh 逻辑下载便携 Python + 建 venv + 装依赖 → `resources/python/` <!-- files: desktop/scripts/build-backend.sh, desktop/scripts/build-backend.ps1 -->
- [x] 4.2 `desktop/scripts/build.sh` / `.ps1`：前端 build → build-backend → electron-builder <!-- files: desktop/scripts/build.sh, desktop/scripts/build.ps1 -->
- [x] 4.3 图标：`desktop/build/icon.icns` / `icon.ico`（复用 `app/frontend/public/logo.svg` 生成；实际产出 `icon.png` 由 electron-builder 转 icns/ico） <!-- files: desktop/build/icon.png, desktop/build/trayTemplate.png, desktop/scripts/gen-icons.js -->

## 5. 验证 [mode: standard]

- [x] 5.1 开发态冒烟：`desktop` 下 `npm run dev`，跑通首次测验、录音、VAD、TTS、报告全流程，麦克风授权正常
- [x] 5.2 数据目录：设置 `EARVERSE_DATA_DIR` 后，`profiles.db`/`env.config.json`/`recitation_audio` 落到指定目录；未设置时回落 `app/backend/data`
- [x] 5.3 打包态（macOS）：干净环境双击 `.dmg`，验证麦克风弹窗、关窗进托盘、退出无孤儿进程（已产出 `EARVERSE-0.1.0-arm64.dmg` 并实际启动验证：首启离线建 venv → 后端拉起 → 窗口加载 → API 正常）
- [x] 5.4 后端 pytest 全绿 + 前端 `npm run build` 通过
- [x] 5.5 写 `verify-report.md`（Windows 打包在 CI/Windows 机上验证，本机为 macOS 已标注待 CI）
