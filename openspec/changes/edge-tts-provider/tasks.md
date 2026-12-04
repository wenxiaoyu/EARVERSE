# 任务：Edge-TTS 引擎

- [x] 1. `config.py`：新增 `EdgeTtsConfig`、`SpeechConfig.edge`、默认 `tts_provider="edge"`、`_apply_dict`/`apply_speech_patch` 支持 edge
- [x] 2. `speech/edge_voices.py`：新建 47 英文音色静态清单 + `list_edge_voices()`
- [x] 3. `speech/tts.py`：新增 `synthesize_edge()`
- [x] 4. `main.py`：TTS 分派 + `edge-voices` 路由 + 缓存 key 升级(v3) + `set_config` 写 edge
- [x] 5. `requirements.txt`：+`edge-tts>=7.0`
- [x] 6. `api.ts`：+`edgeVoices()`
- [x] 7. `voice.ts`：+`invalidateSpeechCache()`（epoch + 清缓存）
- [x] 8. `Settings.tsx`：TTS 引擎区（开关 + 音色下拉 + 高级滑条 + deepseek 条件显示）
- [x] 9. 验证：后端 pytest + 前端 tsc + 手工 edge 合成冒烟
