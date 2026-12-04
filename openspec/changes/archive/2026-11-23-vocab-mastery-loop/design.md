# Design — 词汇掌握度闭环

## 1. 词块归一化（关键，决定成败）

vocab 的 key 是**短语**（`on track`），而 LLM 出的卡 `w` 是**整句**（`We're not on track to hit the deadline.`）。直接按 `w` 记账会造出几十个句子级 key，掌握度永远算不准。

```
match_vocab_key(vocab, text) -> str | None
  1) 归一化：小写、压缩空白、去掉首尾标点
  2) 完全相等 → 命中
  3) 否则按词边界正则 `(?<![a-z'])key(?![a-z'])` 做"包含"匹配，取最长命中 key
  4) 都没命中时判断能否当新词条：无句末标点 [.!?;] 且词数 <= 5 且长度 <= 30
     → 新建词条（新词）；否则（整句台词）返回 None，不污染 vocab
```

实测映射：`keep it on track` / `on track to` / `Are we on track?` → `on track`；`We're not on track to hit the deadline.` → `on track`；`I'm afraid we've hit a snag.` → 无匹配且超长 → 跳过。

## 2. 掌握度状态机

词条新增字段：`hits`（总答对）、`misses`（总答错）、`streak`（连续答对）、`last_result`、`last_correct_at`、`last_at`。

答对：
- `hits+1`、`streak+1`、`last_correct_at=now`
- `streak >= 2` 且（无反应时数据 或 `reaction_ms <= REACTION_THRESHOLD_MS`）→ `automatic`
- 否则 `state in (unknown, deaf)` → `recognized`；已是 `recognized/automatic` 保持不变

答错：
- `misses+1`、`streak=0`
- 只降一级：`automatic → recognized`；`recognized → deaf` 仅在 `misses >= 2 且 misses >= hits` 时
- `unknown/deaf` 不变

**为什么限制降级**：一次答错可能是走神/噪声。既不允许把"已自动化"的词一巴掌打回哑巴词，
也不允许一个只见了一面的新词因为一次失误就被贴上"哑巴词"标签（那是噪声，不是诊断）。

### 掌握判定（毕业）

```
MASTERY_MIN_SAMPLES = 3
MASTERY_ACCURACY = 0.8

is_vocab_mastered(entry) := state == automatic
                           OR (hits + misses >= 3 AND hits / (hits+misses) >= 0.8)
```

用比率而非只看状态，是因为本次迁移要**承认历史证据**：用户 `on track` 已有 27 对 1 错（96%），即便最后一条是错的（`deaf → recognized`），`hits/misses` 依然证明已掌握。

## 3. 历史回灌（migrate_vocab_evidence）

- 触发点：`_profile()`（每次读画像时），幂等，靠 `profile["vocab_backfill_at"]` 打标
- 数据源：`domains[*].daily[*].listening[*]`，按 `at` 升序喂给同一套 `_apply_practice`
- 不在 vocab 里的词（如整句卡）自然跳过
- 只在有历史记录时写盘，避免无谓 save

## 4. 出题调度

### due_words（今日目标来源）

```
due_words(domain_profile, exclude=set(), limit=5):
  候选 = 未掌握词条（state != automatic 且非 mastered）
  排序 = 状态优先级(deaf > unknown > recognized) → last_at 升序（最久没练优先）
  过滤 = 排除 exclude（最近 7 天出过的展示 key）
```

`daily/recap` 的 `next_goal.words`、`_goal_for_today` 的规则兜底都改用它。`deaf_words` 语义保持不变（报告页"哑巴词汇"仍只统计 `state == deaf`）。

### recent_items 展示窗口

- `record_shown_items(profile, domain, items)`：`/api/generate` 出题后写入 `[{key, at}]`，保留 30 天 / 最多 200 条
- `recent_item_keys(profile, domain, days=7)` → set
- 过滤时机：生成后**做软过滤** —— 已掌握词块命中的条目直接丢；最近出过的排到末尾。若过滤后不足 4 条，用种子池补齐（同样避开 avoid/已掌握）

### 种子题库

`seed_items` 的洗牌种子原来是 `seed:{domain}:{kind}:{difficulty}`（无日期 → 同难度每天同一批、同一顺序）。改为含日期 + avoid 规模，并把 avoid 命中的条目排到末尾。

## 5. 难度平滑与滞后

按日记录准确率：`domains[*].accuracy_history = [{date, accuracy, total}]`（最多 7 条，同日覆盖）。

```
_smoothed_difficulty(hist, current):
  mean = 最近 3 天准确率均值
  desired = 3 if mean >= 0.80 else (1 if mean < 0.55 else 2)
  current 为空（首次建立）：最近两天同档才直接采用 desired，否则从 2 起
  current 已存在：desired == current → 保持
                 连续两天各自所属档位都等于 desired → 换档
                 否则保持（滞后）
```

用用户真实历史验证：11-20 0.688 / 11-21 0.812 / 11-22 0.125 → mean 0.542；最近两天档位 3 与 1 不一致 → **保持 2 档**，不再砸到 1 档。

`generation.target_difficulty` 改为：先读 `calibration.difficulty`（平滑后），没有再回退到原有的 vocab 画像启发式。

## 6. 接口兼容

- `/api/training/record`：请求体不变（`text`/`correct`/`difficulty`），新增可选 `reaction_ms`
- `/api/plan`：`focus` 新增 `due_words`，`deaf_words` 保留
- `/api/generate`：响应结构不变
- profile schema：新增字段全部 `setdefault`，老画像直接可用；`SCHEMA_VERSION` 保持 1（纯增量字段，无破坏性变更）
