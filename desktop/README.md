# 耳界 EARVERSE · 桌面应用打包

Electron 壳 + Python(FastAPI) 后端 sidecar。双击即用，无需预装 Python/Node。

## 本地打包（macOS，未签名）

```bash
cd desktop
./scripts/build.sh          # 前端构建 → 便携 Python + wheels → 图标 → electron-builder --mac
```

产物在 `desktop/release/`：`EARVERSE-0.1.0-arm64.dmg`。

本地构建的 app 会做 **ad-hoc 签名**（`scripts/after-pack.js`）。它未过 Apple 公证，首次打开会提示「无法验证开发者」，**右键 → 打开**（或「系统设置 → 隐私与安全性 → 仍要打开」）即可放行，之后不再提示。

> 若看到「包含恶意软件」的硬拦截，说明是**完全无签名**的旧产物（ad-hoc 签名缺失）。重新构建，或手动执行：
> ```bash
> codesign --force --deep --sign - "/Applications/EARVERSE.app"
> ```

## macOS 一键安装（未签名）

macOS 未签名 app 从网页下载后会带隔离属性，Sequoia 会拦截。因此把 **dmg + 安装脚本**打包成一个 zip，一键搞定：

1. 下载 `EARVERSE-macOS-*.zip`（Mac）或 `EARVERSE-Windows-*.exe`（Windows）
2. 解压 → 双击 `install.command`
3. 脚本自动：挂载 dmg → 安装到应用程序 → 去隔离 + 签名 → 打开

> 首次双击脚本若被拦截：右键 → 打开 → 打开。升级新版时解压新 zip 重跑一次即可。

## CI 打包（macOS + Windows）

### GitHub Actions（主）

推 tag（`v*`）或手动触发 `.github/workflows/build-desktop.yml`，产出：

- `earverse-macos-arm64`（dmg）
- `earverse-windows-x64`（NSIS 安装器 exe）

推 tag 时还会**自动创建 GitHub Release**（附 dmg + exe），用户在 `https://github.com/wenxiaoyu/EARVERSE/releases` 下载；手动触发（workflow_dispatch）则只出 Artifacts、不发布 Release。

### Gitee Go（Windows only）

Gitee Go 仅提供 Linux runner，**无法构建 macOS dmg**；`.workflow/build-windows.yml` 在 Linux 上通过 wine 交叉构建 Windows .exe。

> dmg 必须在 macOS 上构建：用 GitHub Actions 或本地 `./scripts/build.sh`。

## 更新提醒

桌面应用内置**更新提醒**（不做自动更新，未签名无法自动更新）：

- 启动后延迟静默检查一次；托盘菜单里也有「检查更新」
- 统一读 Gitee raw 上的 `version.json`（国内可访问、小文件稳定）
- 发现新版本 → 弹窗提示，点「立即下载」直接打开 **GitHub Release 对应平台的安装包直链**

### 版本文件（仓库根目录 `version.json`）

```json
{
  "version": "0.1.6",
  "pan": "https://github.com/wenxiaoyu/EARVERSE/releases/latest"
}
```

> `pan` 字段仅用于兼容旧版客户端（旧版把它当下载链接）；新版按 `version` 自动构造 GitHub Release 直链（macOS zip / Windows exe）。

### 发版流程

1. 升版本号 + 打 tag `v*` → GitHub Actions 出包并自动创建 GitHub Release
2. 更新 `version.json` 的 `version` → 提交推送（Gitee + GitHub）
3. 用户端自动收到更新提醒，点「立即下载」走 GitHub Release 直链

## macOS 签名 + 公证（正式分发必做）

在 GitHub 仓库 Secrets 中配置：

| Secret | 说明 |
|--------|------|
| `MAC_CERTIFICATE` | Developer ID Application 证书的 `.p12`（base64 编码） |
| `MAC_CERTIFICATE_PASSWORD` | p12 导出密码 |
| `APPLE_ID` | Apple 开发者账号邮箱 |
| `APPLE_APP_SPECIFIC_PASSWORD` | App 专用密码（appleid.apple.com 生成） |
| `APPLE_TEAM_ID` | 开发者 Team ID |

配置后 CI 自动走「签名 + 公证」分支（`hardenedRuntime` + `com.apple.security.device.audio-input` entitlement 已内置）。

## 目录与体积

- `resources/python/`：便携 Python（python-build-standalone 3.12，约 76MB 解压后）
- `resources/wheels/`：后端依赖 wheel（首启离线安装，无需网络）
- 打包体积约 176MB；若要进一步瘦身可换 `install_only_stripped` 变体（Windows 端约可再省一半 Python 体积）。

## 关键文件

| 文件 | 职责 |
|------|------|
| `main.js` | Electron 主进程：单实例、麦克风授权、窗口、托盘、生命周期 |
| `update-check.js` | 更新提醒：平台分流查 GitHub/Gitee Release + 弹窗 |
| `backend.js` | 后端进程管理：定位/引导 Python、spawn uvicorn、健康检查、回收 |
| `preload.js` | 最小 contextBridge |
| `electron-builder.yml` | 打包配置（含 entitlements、数据/密钥过滤） |
| `scripts/build-backend.sh` / `.ps1` | 下载便携 Python + wheels |
| `scripts/build.sh` / `.ps1` | 完整打包编排 |
| `scripts/gen-icons.js` | logo.svg → icon.png / 托盘图 |
