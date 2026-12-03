// 预加载脚本：以最小面暴露桌面信息给渲染进程（如需更多能力再扩展）。
const { contextBridge } = require("electron");

contextBridge.exposeInMainWorld("earverseDesktop", {
  platform: process.platform,
  versions: {
    electron: process.versions.electron,
    chrome: process.versions.chrome,
  },
});
