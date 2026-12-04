# Design — TTS 音色与语速可选

## 1. 语速归属：前端唯一真相源

**决策**：`speed` 只影响前端 `audio.playbackRate`，不再参与服务端合成。

理由：
- DeepSeek `/v1/tools/tts` 的 payload 不含 speed（现在代码里塞了也没用），实际变速一直是前端 `playbackRate` 在起作用。
- OpenAI 兼容分支同时接受 `speed` 参数，若继续下传就会和前端 `playbackRate` **双重缩放**（0.8 × 0.8 = 0.64），档位语义失真。
- 语速不再进音频字节，因此**不能进缓存 key**，否则同一句按三档各存一份完全相同的音频。

代价：非 DeepSeek 供应商失去"合成层降速"（合成层降速音质更好）。当前产品只支持 DeepSeek，可接受；将来接新供应商时如需合成层降速，应改为由该供应商分支自己把 speed 烧进音频并把 speed 放回 key。

`audio.preservesPitch = true` 保持现状 —— 降速不变调。

## 2. 档位取值

| 档位 | rate | 定位 |
|---|---|---|
| slow | 0.80 | 连读/弱读处听得清，跟读用 |
| normal | 0.96 | 当前全站默认，保持不变（迁移零感知） |
| fast | 1.15 | 接近自然母语语速，冲刺用 |

`normal = 0.96` 保证已装用户升级后听感不变。

## 3. 音色

`stella`（女，默认）/ `tide`（男）—— 后端 `deepseek_voice()` 已支持，只需前端传值 + UI。

**缓存 key 用"解析后的实际音色"**：`main.py` 先算出 `effective_voice = deepseek_voice(cfg, requested) if is_deepseek else cfg.tts_voice`，再用它做 key。否则非 DeepSeek 供应商下 `stella`/`tide` 会各存一份同音频。

## 4. 缓存

```python
CACHE_VERSION = "v2"
key(voice: str, style: str, text: str) -> str
```

`speed` 从 key 移除。v1 → v2 版本号变更让旧音频自然失效（key 结构变了也会全部 miss，版本号只是显式声明）。

前端 Blob 缓存 key 同步改为 `${voice}|${style}|${text}`（去掉 speed，加 voice —— 之前没有 voice，切音色会串音，属顺带修的 bug）。

## 5. 偏好存储

`localStorage["aicoach.voice.prefs"] = { voice: "stella"|"tide", rate: "slow"|"normal"|"fast" }`

- 读失败/脏数据 → 回落默认 `{stella, normal}`，不抛错。
- 订阅机制与 `tts.ts` 的 `listeners` 同构，`App` 无需重渲染即可让下一次朗读生效。
- 不复用 `tts.ts` 的 `aicoach.tts`（那是浏览器回退路径的 voiceURI/rate/pitch/reduce，语义不同，混用会让回退分支误读服务端音色名）。

## 6. 接口不变

`POST /api/speech/tts` 的 body 仍接受 `{text, style, voice}`，`speed` 字段保留兼容但被忽略（老 dist 发来不报错）。
