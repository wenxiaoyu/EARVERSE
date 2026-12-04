# 设计：Edge-TTS 引擎

## 1. edge-tts 能力基线（v7.4.2）

- 免费、无 Key；Azure 神经音色同源。
- 47 个英文音色（美/英/澳/加/新/爱/印/新加/港/菲/肯/尼/坦/南非，男女各半）。
- 参数：`rate`（`+N%`，建议 -50%~+100%）、`volume`（`+N%`，-100%~+100%）、`pitch`（`+NHz`，约 -50Hz~+50Hz）。
- 输出 mp3（24kHz 48kbps CBR）；内置重试（max_retries=2）；`Communicate.stream()` 为 async 生成器。

## 2. 配置模型（`config.py`）

```python
@dataclass
class EdgeTtsConfig:
    voice: str = "en-US-AriaNeural"   # 默认美音女声（贴近原 Stella）
    rate: str = "+0%"
    volume: str = "+0%"
    pitch: str = "+0Hz"

@dataclass
class SpeechConfig:
    tts_provider: str = "edge"        # "edge"(默认) | "openai"(DeepSeek/OpenAI 兼容)
    asr_provider: str = "whisper"
    edge: EdgeTtsConfig = field(default_factory=EdgeTtsConfig)
```

- 序列化进 `env.config.json` 的 `speech` 节点；`public_view` 通过 `asdict(cfg.speech)` 自动暴露（含 `edge`）。
- 新增 `apply_speech_patch(cfg, patch)`：写 `tts_provider`/`asr_provider` + `edge.{voice,rate,volume,pitch}`，空值不覆盖。

## 3. 后端 TTS 分派（`main.py` + `speech/tts.py`）

- `speech/tts.py` 新增 `synthesize_edge(text, edge_cfg) -> (bytes, "audio/mpeg")`：`edge_tts.Communicate(...)` + `async for` 累积音频；懒加载 `import edge_tts`。
- `speech/edge_voices.py` 新增静态音色清单 `list_edge_voices() -> [{name, gender, region, label}]`，label 由名称+地区+性别派生，不依赖运行时网络。
- `POST /api/speech/tts` 分派：
  - `tts_provider == "edge"` → `synthesize_edge`（无需 api_key）。
  - 否则 → 现有 `synthesize`（DeepSeek 老路，body.voice=stella/tide 语义不变）。
  - edge 失败且 `cfg.audio` 配了 Key → 回退 DeepSeek（不落缓存，避免 key 串味）。
- `GET /api/speech/edge-voices` → `{voices: [...]}`。
- **缓存 key 升级**：`CACHE_VERSION` 升至 `v3`；edge 模式下 key 的 voice 段用 `edge:{voice}:{rate}:{volume}:{pitch}` 复合串，避免不同参数串缓存；DeepSeek 老路不变。

## 4. 前端（`Settings.tsx` + `api.ts` + `voice.ts`）

- `api.ts` 新增 `edgeVoices()`。
- `Settings.tsx`「声音」面板：
  - 「TTS 引擎」seg：`Edge TTS（免费·默认）` / `DeepSeek（需 Key）`，切换即保存 + 试听。
  - edge 开启：音色 `<select>`（按 region 分组的 47 音色）；`<details>`「高级」折叠 rate/volume/pitch 滑条。
  - deepseek：显示原 stella/tide seg（`voicePrefs` 不变）。
  - 「语速」三档（回放变速不变调，localStorage `voicePrefs`）保持不变，跨引擎生效。
- `voice.ts` 新增 `invalidateSpeechCache()`：内部 `epoch` 计数 + 清空 Blob 缓存，`keyOf` 纳入 `epoch`。edge 配置变化后调用，避免客户端缓存串音色（edge 模式 body.voice 恒为 stella，若不失效会返回旧音色 Blob）。

## 5. 回退链

```
edge 合成失败
  → 配了 DeepSeek Key：回退 DeepSeek TTS
  → 否则：返回错误 → 前端 voice.ts 回退浏览器本机音色（既有逻辑，不中断）
```

## 6. 验证

- 后端：edge 无 Key 合成返回 mp3；`edge-voices` 返回 47 音色；切 deepseek 老路可合成；不同 rate/volume/pitch 缓存不串；edge 失败回退 deepseek。
- 前端：开关即时生效；音色/参数可调 + 试听生效；切回 deepseek 显示 stella/tide；改 edge 音色后试听无串音。
- 打包：`edge-tts` + `aiohttp` 经 `requirements.txt` 自动进 wheels（离线安装源）。
- 类型/单测：`npx tsc --noEmit`；后端 pytest（如有）。
