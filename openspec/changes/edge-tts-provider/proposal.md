# 提案：Edge-TTS 引擎（默认开启，可切回 DeepSeek）

## 为什么

当前朗读（TTS）走 DeepSeek `/v1/tools/tts`，用户不配 DeepSeek Key 就无法听朗读，成为核心使用门槛之一。微软 Edge 的在线 TTS（[rany2/edge-tts](https://github.com/rany2/edge-tts)，LGPLv3，12.7k star）免费、无需 Key、Azure 神经音色同源、音色丰富，可显著降低门槛并提升音质。

## 做什么

1. 后端新增 `edge-tts` TTS 引擎，作为**默认** TTS 供应商（免费、零配置）。
2. 保留 DeepSeek/OpenAI 老路：关闭 edge 时、或 edge 合成失败且配了 Key 时回退。
3. 前端「声音」面板新增 TTS 引擎开关 + edge 专属配置（47 个英文音色、语速/音量/音高，rate 折叠到「高级」）。
4. 全量用户可自由调整以上配置，默认值取 edge-tts 能力的安全基线。

## 影响范围

- 后端：`config.py`（配置模型）、`speech/tts.py`（edge 合成）、`speech/edge_voices.py`（新，音色清单）、`main.py`（TTS 分派 + 音色接口 + 缓存 key）、`requirements.txt`（+edge-tts）。
- 前端：`views/Settings.tsx`（引擎区）、`api.ts`（音色接口）、`voice.ts`（客户端缓存失效）。
- 打包：无需改脚本（各平台脚本均读取 `requirements.txt` 自动纳入 edge-tts 及 aiohttp 等依赖）。

## 非目标

- 不替换 ASR（edge-tts 无 ASR 能力）；发音评分的 ASR + 评分 LLM 仍走 DeepSeek。
- 不做自动更新/签名等桌面分发事项（已在其他 change 覆盖）。
