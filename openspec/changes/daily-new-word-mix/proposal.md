# 每日新词 40% 混入 + 全产品新内容流

## Why

用户用了一周后反馈：每天「倒来倒去练习那几句重复的词句，没有任何长进」。

上一轮 `vocab-mastery-loop` 已解决「掌握度回写 / 到期词去重 / 难度平滑」，但**内容仍是从用户已有 vocab 里取**——复习集只会越练越少、越练越同质，没有任何「新词引入」机制。于是：

- `due_words` 只从 `profile.domains[].vocab` 挑未掌握词；
- `generator_messages` 强制「优先围绕 today_goal 出题」，LLM 每天给同一批旧词写新句子（on track / stay on track 变体）；
- 词表从首次测验后基本冻结，无代码往里加新词。

结论：**「新内容」的单位应该是「新词」，而不是「旧词的新句子」。**

## What Changes

1. **新词流（LLM 生成，无种子兜底）**：新增 `generation.generate_novel_words`，调用 LLM 生成「用户词表外、最近没练过」的新词块（1–3 词，按目标难度）。
2. **每日配比 60/40**：`split_review_new(count, 0.4)` 把每次出题拆成「复习 60% + 新词 40%」。
3. **全产品混入**：
   - `/api/generate`（Today 卡片/句子）：复习卡 + 新词卡。
   - `/api/pronunciation/items`（跟读句）：把新词嵌进朗读句。
   - `/api/recitation/*`（背诵）：passage 的 target_words/chunks 混入新词。
   - `/api/scenario/hint`（场景提词）：把新词作为今日重点之一。
4. 新词展示后写入 `recent_items`（复用现有去重），避免次日又被当「新词」重复推。

## Non-goals

- 最小对立对（minimal pairs）不做新词混入：它是音素对比训练，不是词汇训练。
- 不做前端 UI 大改；新词卡带 `tag: "新词"`，前端可后续加角标。
- 不做新词的持久化词表（不落 profile）；新词在用户练习后通过现有 `observe_vocab_practice` 自然进入 vocab。

## Impact

- 后端：`app/generation/service.py`、`app/llm/prompts.py`、`app/pronunciation/service.py`、`app/recitation/service.py`、`app/main.py`
- 无新画像字段、无 DB 迁移（新词是生成期临时数据 + 复用 `recent_items`）
- 用户可见：每天新内容训练里约 40% 是新词块；背诵/跟读/提词也能见到新表达
- 兼容：`/api/generate`、`/api/plan`、`/api/recitation/*` 响应结构不变（新增 `tag`/`is_new` 字段，旧字段保留）
