# Explore Notes: vocab-memorization

<!-- Fast Path: 主会话已完成代码探索 + 方案确认，此文件为探索结论固化 -->

## 需求

开发「单词记忆」功能，帮助用户快速掌握常用 3000 词汇量：
1. 按**词根**组织（词根/词缀拆分，一次记一串）
2. 采用**科学记忆法**（艾宾浩斯遗忘曲线 / 间隔重复 SM-2）
3. 3000 词**必须由 AI 根据真实英语交流常用词汇生成**
4. 每个词带 **AI 生成的记忆口诀 + 词源故事**（增强记忆趣味）

## 现状（代码扫描结论）

| 维度 | 现状 |
|------|------|
| 现有词汇掌握度 | `app/backend/app/models.py` 四态 `unknown/deaf/recognized/automatic`，追踪**短语块**的「听到懂/反应快」，非背单词 |
| 种子词库 | `app/seed/cards.json` 仅 117 张卡（core 60 / phrasal 27 / chunk 20 / connect 10），字段 `w/zh/ex/difficulty/cat` |
| 词根数据 | **不存在**（无词根/词缀/词源） |
| 间隔重复 | **不存在**（无 SM-2 / 到期队列 / 遗忘曲线） |
| 3000 词表 | **不存在** |
| 背诵入口 | `app/frontend/src/views/Recitation.tsx` 背**成篇文章**，非单词 |
| 前端导航 | `App.tsx` 一级导航：今日/测评/背诵/场景/教练/复盘/设置/关于 |
| 后端框架 | Python FastAPI + SQLite 画像（`app/backend/app/storage.py`、`models.py`） |
| LLM | DeepSeek（`app/backend/app/llm/client.py`），已有 `generation/service.py`、`llm/prompts.py` |
| 可降级原则 | 未配模型也能跑：种子题 + 本地规则 + 离线剧本 |

## 关键结论

1. **全新模块**：与现有听辨四态、成篇背诵均不同维度，需独立数据域 `words`，不污染现有 `vocab`。
2. **AI 生成后落盘**：3000 词 + 词根 + 口诀/故事由 LLM **一次性分批生成后缓存为 seed JSON**（30 批 × 100 词，幂等重试），运行时静态读取 → 离线可用 + 成本可控。
3. **词根归簇**：建 `roots.json` 词根库（约 200 词根），3000 词按词根归簇，学习顺序按词根家族。
4. **SRS 算法**：SM-2 简化（interval/ease/reps/lapses + 到期队列），间隔梯度 1→3→7→15→30→60→90 天，答错重置。
5. **每日新词**：默认 20 词/天（可配），到期复习优先，3000 词 ≈ 5 个月。
6. **前端**：新一级导航「单词」，独立于「今日 1 小时」，与「背诵」平级。

## Schema 推荐

- schema: **spec-driven**（项目唯一 schema，config.yaml 固定）
- 理由：独立能力新增，proposal → specs → design → tasks 足够，无需 bugfix/quick 特化。
