# 单词记忆功能：词根 + 间隔重复，快速掌握 3000 常用词

## Why

用户目标是「快速掌握常用 3000 词汇量」，要求**按词根组织**、**用科学的记忆法**。

现状缺口（代码扫描已确认）：
- 现有 `vocab` 四态（unknown/deaf/recognized/automatic）追踪的是**短语块的听力反应**（如 `on track`），不是单词量；
- `daily-new-word-mix` 引入的「新词流」生成的是 1–3 词的**短语块**，且不落库、不按词根、无间隔重复；
- 全项目**无词根数据、无遗忘曲线/间隔重复算法、无 3000 词表**；
- 现有「背诵」页背的是成篇文章，不是单词。

结论：这是一个全新的「单词记忆」能力，需要独立的数据资产（3000 词 + 词根库）、SRS 算法、后端 API、前端页面。

## What Changes

1. **3000 词 AI 生成并落盘**：新增生成脚本 `app/scripts/generate_vocab.py`，调用 DeepSeek 按「真实英语交流常用词汇」分批生成 3000 词（30 批 × 100），每词含 `word/ipa/zh/pos/freq/example/example_zh/root/root_meaning/prefix/suffix/breakdown/mnemonic/etymology/difficulty`，幂等重试 + 增量落盘为 `app/seed/words.json`。
2. **词根库**：`app/seed/roots.json`（约 200 词根：root/meaning/family/examples），3000 词按词根归簇，支持按词根家族学习。
3. **科学间隔重复（SRS）**：新增 `app/backend/app/vocab/srs.py`，实现 SM-2 简化算法（interval/ease/reps/lapses + 到期队列），间隔梯度 1→3→7→15→30→60→90 天，答错重置；判定 mastered。
4. **画像独立数据域 `words`**：profile 新增 `words.entries`（每词 SRS 状态）、`words.daily_new_count`（默认 20）、`words.settings`，与现有 `vocab` 听辨四态**完全隔离**。
5. **后端 API**：`GET /api/words/plan`（今日到期复习 + 新词）、`POST /api/words/review`（提交自评更新 SRS）、`GET /api/words/roots`（词根库）、`GET /api/words/roots/:root`（词根家族）、`GET /api/words/stats`（进度统计）、`GET /api/words/:word`（单词详情含口诀/词源）。
6. **前端「单词」页**：新增 `app/frontend/src/views/Words.tsx`，一级导航「单词」，主动回忆学习（看词想义 → 揭晓 → 4 档自评）、词根家族浏览、进度统计。
7. **测试**：SRS 算法单测、到期队列单测、API 测试、词库数据完整性校验（3000 词字段 + 词根覆盖）。

## Non-goals

- 不改造现有听辨四态 `vocab`（那是听力维度，本功能是「看到认识/记忆词义」维度，两者独立并存）。
- 不把单词混入「今日 1 小时」四步编排（单词页独立，类似背诵）。
- 不做拼写听写训练（拼写可后置为 P2）。
- 不引入 Anki 完整协议（只做 SM-2 简化版，够用即可）。
- 不做多语言（仅英→中）。

## Impact

- 新增文件：`app/backend/app/vocab/{srs.py,service.py}`、`app/scripts/generate_vocab.py`、`app/seed/{words.json,roots.json}`、`app/frontend/src/views/Words.tsx`、测试 `test_vocab_srs.py` / `test_vocab_api.py`。
- 修改文件：`app/backend/app/models.py`（新增 `words` 数据域 + SRS 读写函数）、`app/backend/app/main.py`（挂载 `/api/words/*`）、`app/frontend/src/App.tsx`（新增「单词」导航）、`app/backend/app/seeddata.py`（加载 words/roots）。
- 画像 schema：新增顶层 `words` 域，`setdefault` 兼容老数据，无破坏性迁移（SCHEMA_VERSION 不变）。
- 用户可见：左侧新增「单词」入口；3000 词按词根分家族、带记忆口诀/词源故事；每日到期复习 + 20 新词；进度统计。
- 离线可降级：words.json / roots.json 静态内置，未配 LLM 时学习/复习照常（LLM 仅用于首次生成词库）。
