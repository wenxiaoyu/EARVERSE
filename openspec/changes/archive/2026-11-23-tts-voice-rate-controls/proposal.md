# TTS 音色与语速可选（3 档）

## Why

当前全站语音是"一个音色 + 一个语速"的硬编码状态，用户无法按自己的听力水平调整：

- 音色写死 `stella`（`voice.ts:MIRA_VOICE`），后端其实已支持 `stella`(女) / `tide`(男) 两个音色，但前端从不传第二个值，Settings 页面文案直接写"固定的英语女声"。
- 语速写死 `MIRA_RATE = 0.96`，三个视图都没有入口。听力薄弱的用户在连读处跟不上，已经会连读的用户觉得偏慢。
- 语速虽然打进服务端缓存 key，但 DeepSeek TTS 的 payload 根本不含 `speed` 字段 —— 同一句话按 0.8 / 0.96 / 1.15 各自合成一份**完全相同的音频**，白占 300MB 磁盘缓存配额。

## What Changes

1. **新增 `voicePrefs.ts`**：音色（stella/tide）+ 语速档位（slow/normal/fast → 0.8 / 0.96 / 1.15）存 localStorage，提供订阅机制，改动即时生效。
2. **`voice.ts` 接上偏好**：`playMira` / `speak` / `prefetchSpeech` 默认从偏好取音色与语速；前端 Blob 缓存 key 用真实音色（不再含 speed）。
3. **`Settings.tsx` 声音面板重构**：音色二选一 + 语速三档分段控件 + 带当前偏好的试听；去掉"固定音色 / 语速统一 0.96"文案。
4. **服务端语速归一**：`speech/tts.py` 不再把 `speed` 塞进请求（DeepSeek 本来就不用；OpenAI 兼容路径避免与前端 `playbackRate` 双重变速）。语速完全由前端 `audio.playbackRate`（`preservesPitch=true`，变速不变调）承担。
5. **缓存 key 去掉 speed**：`DiskTtsCache.key(voice, style, text)` + `CACHE_VERSION` 升到 v2；`main.py` 用解析后的实际音色做 key（DeepSeek 走 stella/tide 归一，其它供应商走配置音色），避免音色误分裂。
6. **旁路调用对齐**：`api.ts` 的 `speechTts` / `speak` 包装、`RecitationShare.tsx` 的分享卡音频改用当前偏好音色。

## Non-goals

- **不做连读/弱读强度档位**（原方案 C，本次不实现）。服务端 `style=real` 在 DeepSeek 分支依旧不生效，`RULES_SPOKEN` 改写在回退路径保持现状。
- 不开放第三个音色、不接新的 TTS 供应商。
- 不做滑杆式连续调速，只有三档。
- 不做逐页面独立语速（只有一处全局偏好）。

## Impact

- 前端：`src/voicePrefs.ts`（新增）、`src/voice.ts`、`src/api.ts`、`src/views/Settings.tsx`、`src/components/RecitationShare.tsx`
- 后端：`app/speech/tts.py`、`app/speech/cache.py`、`app/main.py`、`tests/test_tts_cache.py`
- 用户可见行为变化：设置页可选男声/女声与三档语速，全站朗读立即跟随；试听不再固定 stella + 0.96。
- 缓存：`CACHE_VERSION` 升级后旧音频全部失效（按文本重新合成一次），属预期。
