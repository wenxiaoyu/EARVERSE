# 设计：单词记忆法 v2

## 关键决策

| 决策点 | 结论 |
|--------|------|
| 统一测试范围 | 覆盖当天**全部词**（复习 + 新词），复习词同样验真实掌握 |
| 主观自评位置 | 每词测试答完后**即时弹四档**，客观结果预选建议档位 |
| 「完全掌握」 | 不加独立毕业按钮；easy 档 + 现有 SRS mastered 判定（reps≥6 且 interval≥30）足够推进 |
| 发音拆解数据来源 | **运行时 LLM 生成 + 内存缓存**（复用 `_remember`），不预生成进词库；llm 缺失/失败 → 返回 None → 前端隐藏 |
| 中英混合播报 | 后端返回 `{text, spoken}`（纯英文，两者相同）；中文拆解由「发音拆解」区块承担，Manbo 不重复 |

## 1. 发音拆解（phonics）

### 数据契约

`GET /api/words/{word}/phonics` → 200：

```json
{
  "syllables": "un-der-stand",
  "stress": "重音在第三个音节 stand",
  "parts": [
    {"part": "un", "sound": "/ʌn/", "hint": "元音 u 发 /ʌ/，弱读"},
    {"part": "der", "sound": "/dər/", "hint": "元音 e 弱读 /ə/"},
    {"part": "stand", "sound": "/stænd/", "hint": "元音 a 发 /æ/，重读"}
  ]
}
```

失败/无 LLM → `null`（前端隐藏区块）。

### 生成函数（`vocab/ai.py`）

```python
async def phonics(llm, entry) -> dict | None:
    # 缓存 key: phonics:{word}
    # LLM 输出 JSON，_extract_json 提取，校验 syllables/parts 字段
```

Prompt 要点：system「英语发音教学专家，擅长音节划分与自然拼读」；user 给 word + ipa，要求「按音节拆分，标出每音节元音/辅音读音 + 重音位置，输出 JSON」。temperature 0.6，max_tokens 400。

## 2. Manbo 讲解（有声发音拆解）

### 返回结构

`manbo_explain` 返回 `{text, spoken}`（两者相同，纯英文）：

- `text`：前端展示（纯英文讲解）
- `spoken`：前端 TTS 播报

中文发音拆解由「发音拆解」区块独立承担，Manbo **不重复中文**。

### 关键设计决策：TTS 不能读音标（IPA）

实测：edge-tts 无法正确读音标符号（`/æ/` 会被拼成 slash 或乱读）。
因此有声发音拆解**禁用 IPA**，改用「真实词参照」示范元音——
`"the a sounds like the a in cat"`、`"the er is a weak sound like the er in teacher"`，
让学习者直接听到正确发音。

实现：
1. prompt 明确禁止 IPA，要求「真实词参照」示范元音/重音；
2. `_strip_ipa()` 后处理：去除残留 `/.../` 音标（安全网）。

### Prompt 顺序

1) 按音节拆开示范读音（真实词参照，元音/辅音/重音）→ 2) 简单英文释义 → 3) 例句 → 4) 2-3 轮小对话。

## 3. 前端两阶段流程（`Words.tsx`）

### 状态机

```
mode: "memorize" | "test"
memorize：逐个词  learning → revealed → 下一个词（末词「开始测试 →」）
test：    逐个词  quiz → answered(四档自评) → 下一个词（末词「完成」）
```

- `queue = [...review, ...new_words]` 不变，`idx` 复用。
- 背诵阶段**不调 `wordsReview`**、不出题；揭晓后自动调 `wordsManbo` + `wordsPhonics` 并播放。
- 测试阶段每词 2 题（`quizTypes` 逻辑不变），答完弹四档自评，用户确认后 `wordsReview(word, rating)`。

### 四档自评（预选建议）

客观判分结果 → 建议档：`答对且反应快 → easy`、`答对 → good`、`答错 → again`。
UI 四个按钮 `again/hard/good/easy`，预选（高亮）建议档，用户可改选；点确认后按选中档提交。

### 中途退出

- 背诵阶段退出：不落库，下次从头背（学习信息无状态）。
- 测试阶段退出：已自评词已落库（逐个提交）；未测复习词仍在 due 队列、未测新词仍不在 `new_learned`，下次自然续上。无需额外持久化。

## 4. 接口清单

| 接口 | 变更 |
|------|------|
| `GET /api/words/{word}/phonics` | 新增 |
| `GET /api/words/{word}/manbo` | 返回结构 `str` → `{text, spoken}` |
| `POST /api/words/review` | 不变（已支持四档） |
| `GET /api/words/plan` | 不变 |

## 5. 验证（web-first）

1. 后端 pytest：`phonics` 生成函数可降级、`manbo_explain` 双字段契约。
2. 前端 `tsc` 类型检查通过。
3. Web 浏览器走通：背诵全部 → 统一测试 → 四档自评 → 完成统计；发音拆解区块 + Manbo 自动讲解播放；无 LLM 时区块隐藏、流程不崩。
4. 通过后才提交 + 桌面打包。
