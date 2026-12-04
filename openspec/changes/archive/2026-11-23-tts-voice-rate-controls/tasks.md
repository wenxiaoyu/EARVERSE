# Tasks — tts-voice-rate-controls

## 1. 偏好层 [mode: standard]

- [x] 1.1 新增 `app/frontend/src/voicePrefs.ts`：`VoiceId`/`RateId` 枚举、`VOICE_PRESETS`/`RATE_PRESETS`、`getVoicePrefs()`/`setVoicePrefs()`/`subscribeVoicePrefs()`/`rateOf()`，localStorage key `aicoach.voice.prefs`，脏数据回落默认 <!-- files: app/frontend/src/voicePrefs.ts -->

## 2. 前端接线 [mode: standard]

- [x] 2.1 `voice.ts`：删除硬编码 `MIRA_VOICE`/`MIRA_RATE` 语义，`playMira`/`speak`/`prefetchSpeech` 从 `voicePrefs` 取音色与语速；`keyOf` 改为含 voice、不含 speed；`PlayOpts` 增加 `voice` 覆盖 <!-- files: app/frontend/src/voice.ts, deps: group-1 -->
- [x] 2.2 `api.ts`：`speechTts` / `speak` 包装改用当前偏好音色与语速，请求体去掉 speed <!-- files: app/frontend/src/api.ts, deps: group-1 -->
- [x] 2.3 `RecitationShare.tsx`：分享卡音频改用当前偏好音色 <!-- files: app/frontend/src/components/RecitationShare.tsx, deps: group-1 -->
- [x] 2.4 `Settings.tsx` 声音面板重构：音色二选一（seg）+ 语速三档（seg）+ 按当前偏好试听；文案去掉"固定音色/语速统一 0.96" <!-- files: app/frontend/src/views/Settings.tsx, deps: group-1 -->

## 3. 后端语速归一与缓存 [mode: standard]

- [x] 3.1 `speech/tts.py`：`build_tts_payload` / `synthesize` 移除 speed（DeepSeek 本就不用，OpenAI 分支避免双重变速）；新增 `effective_voice(cfg, requested)` 供缓存 key 解析实际音色 <!-- files: app/backend/app/speech/tts.py -->
- [x] 3.2 `speech/cache.py`：`CACHE_VERSION = "v2"`，`key(voice, style, text)` 去掉 speed <!-- files: app/backend/app/speech/cache.py, deps: group-3 -->
- [x] 3.3 `main.py` `/api/speech/tts`：用 `effective_voice` 做 key，不再传 speed（body 中 speed 字段忽略不报错） <!-- files: app/backend/app/main.py, deps: group-3 -->
- [x] 3.4 `tests/test_tts_cache.py`：key 签名与敏感性断言更新（speed 不再敏感、voice 敏感） <!-- files: app/backend/tests/test_tts_cache.py, deps: group-3 -->

## 4. 验证 [mode: standard]

- [x] 4.1 `cd app/frontend && npm run build` 通过（tsc + vite）
- [x] 4.2 `python -m pytest app/backend/tests -q` 通过
- [x] 4.3 冒烟：设置页切三档语速 + 两音色，试听与页面朗读跟随；`GET /api/speech/tts/stats` 不再因语速分裂新条目
- [x] 4.4 写 `verify-report.md`
