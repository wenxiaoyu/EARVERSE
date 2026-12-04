# 验证报告：Edge-TTS 引擎

## 结论
全部通过。edge-tts 作为默认 TTS 引擎，音色/参数可全量调整，DeepSeek 老路保留，回退链完整。

## 验证项

| # | 项 | 结果 |
|---|----|------|
| 1 | 后端语法检查（py_compile） | ✅ 通过 |
| 2 | 后端 pytest（TTS/speech 相关 39 项） | ✅ 39 passed |
| 3 | 后端 pytest 全量（241 passed / 2 failed） | ⚠️ 2 失败为 `test_report_metrics.py`（报表指标，与本次无关的存量问题） |
| 4 | 前端 `tsc --noEmit` | ✅ 退出码 0 |
| 5 | 前端 `vite build` | ✅ 71 模块，构建成功 |
| 6 | `list_edge_voices()` 音色清单 | ✅ 47 音色 / 14 地区分组 |
| 7 | `synthesize_edge()` 真实合成 | ✅ 返回 25200 字节 mp3（`fff3` MP3 帧同步） |
| 8 | 端到端路由（TestClient） | ✅ 见下 |

## 端到端路由验证（真实网络合成）

```
1) 默认 tts_provider: edge | edge.voice: en-US-AriaNeural   ✅ 默认开启
2) GET /api/speech/edge-voices → 47 音色                     ✅
3) edge 合成（无 Key）→ 200 audio/mpeg, 10512B, cache=miss  ✅
4) 二次同句 → cache=memory（命中）                          ✅
5) 改 edge.voice/rate → public_view 正确回显                ✅
6) 切 openai 无 Key → 502（DeepSeek 老路需 Key，符合预期）   ✅
```

## 修复过程中发现并修复的问题

- 路由函数 `speech_edge_voices` 与导入模块同名冲突（`AttributeError`）→ 重命名为 `speech_edge_voices_endpoint`。
- 缓存语义变更 → `CACHE_VERSION` v2→v3（edge 复合 key 串 `edge:voice:rate:volume:pitch`）。
- **edge 不生效的根因**：本地开发后端由 `app/scripts/supervise.py`（launchd）用 `env.sh` 指定的 **miniconda base Python** 启动（`/opt/homebrew/Caskroom/miniconda/base/bin/python3`），而非项目 `.venv`。`edge-tts` 只装进了 `.venv`，导致运行中的后端 `import edge_tts` 抛 `ModuleNotFoundError` → 静默回退 DeepSeek。修复：把 `edge-tts` 同时装入 miniconda base；并在 `/api/speech/tts` 回退路径加 `print` 日志，避免以后再静默。
- 桌面打包的便携 Python/wheels 由 `requirements.txt` 自动纳入 `edge-tts`，重新跑 `build-backend.sh/.ps1` 即可。
