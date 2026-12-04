# Verify Report: tts-voice-rate-controls

## Overall Verdict

**PASS**（新增/修改范围内全部通过；2 个失败为既有基线问题，与本变更无关）

## 构建

| 项 | 命令 | 结果 |
|---|---|---|
| 前端 | `cd app/frontend && npm run build`（tsc -b + vite build） | ✅ 通过，70 modules，产物 `index-DtvOReKN.js` |
| 后端 | `python -m pytest app/backend/tests -q` | ⚠️ 190 passed / 2 failed |

### 既有失败（非本变更引入，已用 git stash 回归基线确认）

```
FAILED app/backend/tests/test_report_metrics.py::test_metrics_and_delta
FAILED app/backend/tests/test_report_metrics.py::test_small_sample_is_low_confidence
```

把本变更的 `app/speech`、`main.py`、`tests` 全部 stash 后重跑，同样 2 failed → 基线红，属报表 metrics 模块历史问题，不在本次范围。

### 本次相关测试

```
python -m pytest app/backend/tests/test_tts_cache.py app/backend/tests/test_speech_and_ai.py -q
39 passed
```

新增断言：
- `test_key_ignores_speed`：旧四参 `key(voice, style, speed, text)` 抛 TypeError，语速不再进 key
- `test_key_stable_and_sensitive`：voice / style / text 敏感，首尾空白归一
- `test_tts_payload_has_no_speed`：DeepSeek 与 OpenAI 兼容两种 payload 都不含 speed
- `test_effective_voice_normalizes_for_cache_key`：DeepSeek 保留 stella/tide，OpenAI 兼容归一到配置音色

## 冒烟（FastAPI TestClient + 打桩 synthesize，无真实 Key 消耗）

| 请求 | 期望 | 实测 |
|---|---|---|
| `speed=0.8` stella | 首次合成 miss | `miss` ✅ |
| `speed=0.96` stella | 复用同一音频 memory 命中 | `memory` ✅ |
| `speed=1.15` stella | 复用同一音频 memory 命中 | `memory` ✅ |
| `voice=tide` | 新音频 miss | `miss` ✅ |
| 不传 voice（旧 dist） | 与 stella 共用缓存 | `memory` ✅ |

合成调用次数：**2 次**（stella 1 次 + tide 1 次）。变更前同一句三档语速会产生 3 次合成、3 份相同音频。
`GET /api/speech/tts/stats` → memory=2。

## 未覆盖 / 需人工确认

- 真实 DeepSeek TTS 音质与 `tide` 音色听感（无本机 Key，未发起付费合成）。
- 设置页 UI 交互只经 tsc 类型检查 + 产物构建，未做浏览器手点验收；建议首次启动时手动走一遍：切男声 → 切三档 → 试听 → 进「今天」页确认朗读跟随。
- 语速档位只在设置页，页面内快捷切换未做（按最小变更刻意留作后续）。
