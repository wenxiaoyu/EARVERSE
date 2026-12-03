# 桌面应用化（Electron 壳）

## Why

当前产品是一个本地 Web 应用：React + Vite 前端由 FastAPI 托管，用户通过浏览器访问 `http://127.0.0.1:8000`。安装器（install.sh / install.ps1）会创建桌面图标并打开浏览器窗口，但本质仍是"浏览器标签页"，存在三个体验问题：

1. 浏览器地址栏/标签/UI 干扰沉浸式学习，没有"独立应用"的形态。
2. 依赖"先跑安装脚本再开浏览器"两段式，不是双击即用的单一安装包。
3. 常驻（launchd 自启 + 崩溃自愈）与浏览器窗口割裂，关掉浏览器可能遗留孤儿 uvicorn 进程。

目标：把产品打包成 macOS + Windows 的**原生桌面应用**，双击即用、单一安装包、麦克风/音频行为与现状一致。

## What Changes

1. **新增 `desktop/` Electron 壳**：主进程负责启动内置 Python 后端 → 健康检查 → 创建原生窗口加载本地服务 → 托盘常驻 → 退出回收子进程。
2. **后端 sidecar 打包**：复用现有 install.sh 的便携 Python 下载逻辑，把 Python 运行时 + venv（含 FastAPI 依赖）+ 前端 dist 一并打入安装包，用户无需预装 Python/Node。
3. **数据目录外置**：`main.py` 增加 `EARVERSE_DATA_DIR` 环境变量覆盖，把 `profiles.db` / `env.config.json` / `recitation_audio` / `tts-cache` 迁到系统标准用户数据目录（macOS `~/Library/Application Support/EARVERSE`，Windows `%APPDATA%\EARVERSE`）。
4. **麦克风权限**：macOS 配 entitlement（`device.audio-input`）+ `NSMicrophoneUsageDescription`，主进程 `setPermissionRequestHandler` 放行 media；Windows 走系统提示。
5. **打包分发**：electron-builder 产出 macOS `.dmg`、Windows `.exe`（NSIS），先出未签名包，签名/公证留作后续。

## Non-goals

- 不改任何前端业务逻辑（`app/frontend/src/*` 零改动）。
- 不改后端业务逻辑（仅 `main.py` 加数据目录覆盖）。
- 不引入 Rust/Tauri，不换掉 FastAPI 后端。
- 不做 macOS 签名/公证、不做自动更新（electron-updater），留作第二阶段。
- 不删除现有 `install.sh`/`install.ps1` Web 安装方式（保留作为开发/降级入口）。

## Impact

- 新增：`desktop/`（package.json、main.js、backend.js、preload.js、electron-builder.yml、entitlements、图标、build 脚本）
- 修改：`app/backend/app/main.py`（仅数据目录覆盖，约 5~10 行）
- 不改：`app/frontend/*`、`app/backend/app/*`（除 main.py）、`install.sh`
- 用户可见：双击 `.dmg`/`.exe` 安装后，得到独立窗口应用，关窗最小化到托盘，数据存系统用户目录。

## 关键决策（来自主会话确认）

- 平台：macOS + Windows
- 技术栈：Electron
- 形态：单一安装包双击即用
- 托盘：关闭窗口 = 最小化到托盘；托盘菜单可退出
- 保留 install.sh Web 安装方式
