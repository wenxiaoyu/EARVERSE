# Design — 单词记忆功能（词根 + 间隔重复）

## 1. 数据资产

### 1.1 词库 `app/seed/words.json`

```json
[
  {
    "word": "inspect",
    "ipa": "/ɪnˈspekt/",
    "zh": "检查；审视",
    "pos": "v.",
    "freq": 1842,
    "example": "Let me inspect the report before we send it.",
    "example_zh": "发送之前让我先检查一下报告。",
    "root": "spect",
    "root_meaning": "看",
    "prefix": "in-",
    "suffix": null,
    "breakdown": "in-（向内）+ spect（看）= 向内仔细看 → 检查",
    "mnemonic": "警察（in-spector）'向内看'案发现场——检查",
    "etymology": "拉丁语 inspicere（in 向内 + specere 看），17 世纪进入英语",
    "difficulty": 3
  }
]
```

- `word` 全局唯一（约 3000 条）。
- `freq`：按真实英语交流频率 1..3000 排序（1 = 最高频）。
- `prefix`/`suffix` 可为 null；`breakdown` 是词根拆解讲解，`mnemonic` 是记忆口诀，`etymology` 是词源故事（后两者 AI 生成）。
- **加载时**构建内存索引：`word -> entry`、`root -> [words]`（词根归簇）。

### 1.2 词根库 `app/seed/roots.json`

```json
[
  {
    "root": "spect",
    "meaning": "看",
    "family": ["inspect", "respect", "prospect", "spectator", "suspect"],
    "examples": "inspect(检查) / respect(尊重) / prospect(前景) / spectator(观众)"
  }
]
```

- 约 200 词根；`family` 为词库中实际存在的家族词（生成后由脚本校验，缺失词自动剔除）。
- 覆盖率目标：3000 词中 ≥ 70% 有词根归属；无词根的词（如高频虚词、不可拆词）`root=null`，归入「零散词」组。

### 1.3 生成脚本 `app/scripts/generate_vocab.py`

- 调用 `app/backend/app/llm/client.py` 的 DeepSeek 客户端，按**真实英语交流常用词汇**分批生成（30 批 × 100 词，按频率区间 1-100 / 101-200 … 2901-3000）。
- prompt 硬约束：只出真实高频交流词、避免超低频/学术偏词；每词返回结构化 JSON（字段同 1.1）；口诀要「音形义联想法」、词源要「一句话来源」。
- **幂等重试 + 增量落盘**：每批成功即写入临时文件并合并；失败重试最多 3 次；已生成的批次跳过。
- **校验**：word 唯一、字段非空、freq 连续、词根覆盖统计；不达标批次重生成。
- 脚本是**一次性运维工具**，不进入运行时路径；运行时只读 words.json / roots.json（离线可用）。

## 2. SRS 算法（`app/backend/app/vocab/srs.py`）

### 2.1 状态字段

```python
WORD_STATE_NEW = "new"          # 未学
WORD_STATE_LEARNING = "learning"  # 学习中（reps 少）
WORD_STATE_REVIEWING = "reviewing"# 复习中
WORD_STATE_MASTERED = "mastered"  # 已掌握

# 每词 entry（profile.words.entries[word]）：
{
  "interval": 0,      # 天（0=当天再练）
  "ease": 2.5,        # SM-2 难度系数
  "reps": 0,          # 连续成功次数
  "lapses": 0,        # 累计遗忘次数
  "due_at": "ISO",    # 下次到期时间
  "state": "learning",
  "introduced_at": "ISO",
  "last_review_at": "ISO",
}
```

### 2.2 评分 → 更新规则（4 档自评）

| 自评 | rating | 效果 |
|------|--------|------|
| 忘记 | `again` | `lapses+1`、`interval=1`、`ease=max(1.3, ease-0.2)`、`reps=0`、`state=learning` |
| 困难 | `hard` | `interval=round(interval*1.2)`、`ease=max(1.3, ease-0.15)`、`reps+1` |
| 良好 | `good` | `interval = (interval==0 ? 1 : round(interval*ease))`、`reps+1` |
| 轻松 | `easy` | `interval = (interval==0 ? 3 : round(interval*ease*1.3))`、`ease=min(2.8, ease+0.15)`、`reps+1` |

- 间隔上限 `MAX_INTERVAL = 90` 天。
- 首个新词：`good` → 1 天，`easy` → 3 天（近似遗忘曲线首次间隔）。
- `mastered` 判定：`reps >= 6 and interval >= 30`。
- `due_at = now + interval 天`（`interval==0` 时次日 0 点）。

### 2.3 到期队列（`due_words`）

```
due_words(entries, now, limit):
  候选 = state in (learning, reviewing) and due_at <= now
  排序 = due_at 升序（最久未复习优先）→ lapses 降序（易忘词优先）
  返回前 limit 个
```

## 3. 画像数据域 `words`（`models.py` 扩展）

```python
profile["words"] = {
  "entries": {},          # word -> SRS entry
  "daily_new_count": 20,  # 每日新词配额
  "settings": {"daily_new_count": 20},
  "today": {"date": "YYYY-MM-DD", "new_learned": [], "reviewed": []},
}
```

- 通过 `ensure_words(profile)` + `setdefault` 初始化，兼容老画像（无 DB 迁移，SCHEMA_VERSION 不变）。
- **与现有 `vocab` 完全隔离**：单词页只读写 `profile.words`，不触碰 `profile.domains[*].vocab`。
- 函数：`words_plan(profile, limit)`（到期 + 新词）、`observe_word_review(profile, word, rating)`（更新 SRS）、`words_stats(profile)`、`next_new_words(profile, roots_index, n)`（按词根家族顺序取未学新词）。

## 4. 后端 API（`app/backend/app/vocab/service.py` + `main.py` 挂载）

| 方法/路径 | 入参 | 出参 |
|-----------|------|------|
| `GET /api/words/plan` | — | `{review: [entry+word详情], new_words: [word详情]}` |
| `POST /api/words/review` | `{word, rating}` | `{entry, next_due_in_days}` |
| `GET /api/words/roots` | — | `[root{root,meaning,family,count}]` |
| `GET /api/words/roots/{root}` | — | `{root,meaning,family:[word详情]}` |
| `GET /api/words/stats` | — | `{learned,reviewing,mastered,total,roots_progress,today_new,today_reviewed}` |
| `GET /api/words/{word}` | — | 单词详情（含 mnemonic/etymology/breakdown） |

- 词库/词根库在启动时由 `seeddata.py` 加载进内存（只读、单例），API 直接查内存索引。
- `POST /api/words/review` 同时维护 `words.today.reviewed`（去重）用于统计。

## 5. 前端（`app/frontend/src/views/Words.tsx`）

- `App.tsx` 新增一级导航 `tab="words"`，label「单词」，与「背诵」平级。
- 页面三个区块（Tab 切换）：
  1. **学习**：当日计划卡片流。复习卡/新词卡统一为「主动回忆」交互——先显示英文（点击可 TTS 发音，复用 `app/frontend/src/tts.ts`），点「显示释义」揭晓 zh + 例句 + 词根拆分 + 口诀 + 词源故事，再出 4 档自评按钮（忘记/困难/良好/轻松）→ 调 `/api/words/review` 进入下一卡。
  2. **词根**：词根列表（含义 + 家族词数），点入家族页显示家族词。
  3. **统计**：进度数字 + 词根家族进度条。
- 状态管理走 `api.ts` 现有模式（fetch + useState），无新依赖。

## 6. 关键决策

- **AI 生成后落盘为静态资产**：LLM 只在生成脚本里一次性运行；运行时零 LLM 依赖（符合项目「可降级」原则，且 3000 词口诀/故事实时生成不现实）。
- **独立 `words` 域**：不与现有听辨 `vocab` 混用——「看到认识（读）」与「听到懂（听）」是两个维度，各自画像、各自毕业。
- **SM-2 简化而非完整 Anki**：够用、可测、无外部依赖；4 档自评而非 Anki 的 6 档，降低认知负担。
- **每日新词默认 20**：3000 词约 5 个月，契合项目「3~6 个月」节奏；配额可配。
- **词根归簇优先引入新词**：新词按词根家族顺序引入，学一个词根带一串词，记忆效率最高。

## 7. 兼容性

- 纯增量：新增 `words` 域（setdefault）、新增 API、新增页面；现有 `/api/*`、`vocab` 四态、四步编排均不变。
- 老画像直接可用；`words.json`/`roots.json` 不存在时单词页显示「词库未生成」提示（不崩溃）。

## 8. AI 记忆增强层（`vocab/ai.py`）

4 个函数，全部「可降级」：`llm is None` 或调用失败返回 `None`，前端隐藏区块。带内存缓存（`{kind}:{word}` 为 key，FIFO 上限 500）。

| 函数 | 语言 | 用途 | prompt 要点 |
|------|------|------|------------|
| `context_card(llm, entry)` | 英文 | 3-4 句真实对话嵌入该词 | 口语化、只输出英文、体现典型用法 |
| `root_lecture(llm, root, meaning, family)` | 中文 | 词根故事串起家族词 | 来源→推导每个词→口诀，150 字内 |
| `memory_hook(llm, entry, lapses)` | 中文 | 答错时换角度联想钩子 | 音近/形近/场景/拆分，60 字内 |
| `manbo_explain(llm, entry)` | 英文 | Manbo 简单英语讲解 | 只说英语、基础词汇、<60 词、温暖鼓励 |

### API（挂载于 main.py，均在 `/api/words/{word}` 之前定义保证路由顺序）

| 端点 | 返回 |
|------|------|
| `GET /api/words/{word}/context` | `{text}`（英文对话） |
| `GET /api/words/{word}/manbo` | `{text}`（英文讲解） |
| `GET /api/words/{word}/hook?lapses=2` | `{text}`（中文钩子） |
| `GET /api/words/roots/{root}/lecture` | `{text}`（中文串讲） |

### 前端交互（Words.tsx）

- **语境卡**：揭晓后自动加载，英文对话 + `ZhHint` 点看中文。
- **Manbo 讲解**：按钮点击 → 调 `manbo` 端点 → `speak()` TTS 朗读 + 文本 + `ZhHint`；再次点击重播。
- **记忆钩子**：评分「忘记/困难」时加载，显示在卡片底部。
- **词根串讲**：进入词根家族页后加载，显示在家族词列表上方。

### 关键决策

- **文字版与 Manbo 版并行，非替代**：文字版（语境卡/串讲/钩子）偏"理解"（含中文），Manbo 版偏"听+说"（全英文），互为补充。
- **中文翻译复用 `ZhHint` / `/api/translate`**：不新造翻译链路，不改 Manbo 只说英语的规则。
- **缓存按词（非按用户）**：同一词的讲解/语境对所有人一致，内存缓存避免重复调 LLM；钩子内容已含 lapses，首次生成后复用（轻量取舍）。
