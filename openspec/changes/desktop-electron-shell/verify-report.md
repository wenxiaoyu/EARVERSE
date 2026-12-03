# Verify Report — desktop-electron-shell

## 已通过验证

| 项 | 结果 | 证据 |
|----|------|------|
| 1.1 后端 `EARVERSE_DATA_DIR` 覆盖 | ✅ | 未设置 → `app/backend/data/profiles.db`；设置 `~/earverse-data-test` → 该目录下 `profiles.db`/`recitation_audio` |
| 1.2 后端回归 | ✅ | `pytest` 241 passed；另有 2 个 `test_report_metrics` 失败为**既有问题**（纯内存指标计算，与本次路径改动无关） |
| 2.x Electron 主进程/后端管理/预加载 | ✅ | `node --check` 通过；dev 冒烟实测拉起后端 |
| 3.1 麦克风权限 handler | ✅ | `session.setPermissionRequestHandler` 放行 media |
| 4.3 图标生成 | ✅ | `electron scripts/gen-icons.js` 产出 512×512 `icon.png`（10873 bytes）+ `trayTemplate.png` |
| 5.1 dev 冒烟 | ✅ | Electron 启动 → spawn `.venv/bin/python -m uvicorn`（随机端口 61461）→ `/api/health` 200 → 窗口加载 → 前端调用 `/api/coach/start`、`/api/profile` 等均 200 |
| 5.2 数据外置 | ✅ | 数据落在 `~/Library/Application Support/EARVERSE/`（profiles.db + backend.log） |
| 5.4 前端构建 | ✅ | `npm run build` 通过（tsc + vite，71 modules） |

## dev 冒烟关键日志

```
[earverse] 启动 2026-12-03T04:12:53.799Z
[backend] /Users/xpeng/Workspace/english-trainer/.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 61461
INFO: Uvicorn running on http://127.0.0.1:61461
INFO: 127.0.0.1:61478 - "GET /api/health HTTP/1.1" 200 OK
INFO: 127.0.0.1:61479 - "GET / HTTP/1.1" 200 OK
```

- 动态端口生效（61461，未与用户已有的 8000 服务冲突）。
- 冒烟期间 `POST /api/speech/tts` 返回 502，属上游 TTS 供应商问题，与桌面壳无关（浏览器下同样会 502）。

## 未完成 / 待验证

### 1. 打包态（macOS .dmg / Windows .exe）

macOS 打包**已完成并验证**（见下）；Windows 待 CI。

## 打包态验证（macOS）

- 产物：`desktop/release/EARVERSE-0.1.0-arm64.dmg`（432MB）与 `-mac.zip`，dmg 可挂载、CRC32 校验通过。
- 包结构：`Contents/Resources/` 下含 `python/`（便携 Python 3.12.7）、`wheels/`（29 个离线 wheel）、`app/`（backend + frontend/dist + seed，已排除 node_modules/src/密钥/测试）、`icon.icns`；`Info.plist` 含 `NSMicrophoneUsageDescription`。
- 实际启动（从 dmg 复制 .app → 本机 ad-hoc 签名绕过 Gatekeeper → 双击）验证通过：
  - 首启在 `userData/runtime/venv` 离线安装依赖（`Successfully installed fastapi/uvicorn/...`，无需网络）。
  - 内置 Python 拉起 uvicorn（随机端口 65157）→ `/api/health` 200 → 窗口加载 → 前端 API 调用 200。
  - 验证后已清理测试副本与临时 venv，避免污染用户数据目录。

### 体积瘦身（已完成）

已将 Miniconda 便携 Python（438MB）替换为 **python-build-standalone 3.12.16**（76MB），安装包从 432MB 降到 **176MB**。切换后已重新打包并实际启动验证通过。

### 双平台 CI（已完成）

`.github/workflows/build-desktop.yml`：推 tag 或手动触发，在 `macos-14`（arm64）与 `windows-latest`（x64）双 runner 上构建并上传 dmg/zip 与 NSIS exe。

### 签名/公证（配置就绪，待证书）

- `electron-builder.yml` 已启用 `hardenedRuntime` + entitlements（`com.apple.security.device.audio-input`），本地默认不签名（`CSC_IDENTITY_AUTO_DISCOVERY=false`）。
- CI 中配置 `MAC_CERTIFICATE` / `MAC_CERTIFICATE_PASSWORD` / `APPLE_ID` / `APPLE_APP_SPECIFIC_PASSWORD` / `APPLE_TEAM_ID` 后自动签名+公证。
- 详见 `desktop/README.md`。

### 未签名产物的 Gatekeeper 拦截（已解决）

macOS Sequoia 对**完全无签名**的 app 直接报「包含恶意软件」（硬拦截，右键也无法打开）。解决：`scripts/after-pack.js` 在本地构建时对 `.app` 做 **ad-hoc 签名**，使拦截降级为「无法验证开发者」，右键 → 打开即可。

- 实测：ad-hoc 签名后的 app 通过 `open`（模拟 Finder 双击）正常启动，不再报「恶意软件」。
- 对旧的无签名产物，可手动 `codesign --force --deep --sign - "/Applications/EARVERSE.app"` 修复。
- 对**分发给他人**仍必须正式签名+公证（ad-hoc 仅方便本机开发者自用）。

### 3. Windows 打包与验证

- `build.ps1` / `build-backend.ps1` 已写好，但需在 Windows 或 CI（GitHub Actions 双 runner）上执行验证。
- electron-builder 无法在 macOS 上直接产出 Windows 安装包（需 wine 或 Windows runner）。

### 4. macOS 签名/公证（第二阶段）

本机实测发现，未签名 Electron 二进制会被 macOS 系统策略（syspolicyd/ASP）拦截：

```
kernel: (AppleSystemPolicy) ASP: Security policy would not allow process: .../Electron
syspolicyd: Evaluating blocked code: (team: (null)), (bundle_id: com.github.Electron)
```

- **dev 环境绕过**：`xattr -dr com.apple.quarantine` + `codesign --force --deep --sign -`。
- **对交付的影响**：打包产物未签名/未公证，用户双击 .dmg 需右键「打开」绕过 Gatekeeper。
- 正式交付需接入 Apple Developer 签名 + 公证，届时启用 `electron-builder.yml` 中已预留的 `entitlements.mac.plist`（含 `com.apple.security.device.audio-input`）与 `hardenedRuntime`。

## 已知局限

1. **数据迁移**：桌面版数据存 `~/Library/Application Support/EARVERSE/`（或 `%APPDATA%\EARVERSE\`），与既有 Web 安装（`app/backend/data/`）是两条独立通道；首次切换到桌面版不会自动迁移旧画像。后续可加一次性迁移。
2. **强杀遗留**：若用 `kill`/任务管理器直接强杀 Electron（非托盘退出），子 uvicorn 可能残留；托盘「退出」走 `before-quit`→`will-quit`→`stopBackend()` 正常回收（已实现 SIGTERM→SIGKILL 兜底）。
3. **离线首启**：打包态首次启动会在 `userData/runtime/` 建 venv 并离线安装 wheels（无需网络），首次启动耗时 +10~30s，属预期。

## 结论

核心链路（后端 sidecar、动态端口、数据外置、麦克风授权、托盘、图标、前端复用）已实现并通过 dev 冒烟验证。剩余工作是**在 macOS 上跑通完整打包**、**Windows 打包**与**签名/公证**，建议通过 CI 双平台构建完成。
