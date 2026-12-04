# 词汇掌握度闭环 + 出题去重 + 难度平滑

## Why

用户反馈：`on track` 明明已经掌握，AI 每天还在推，等级也停在原地。

用本机真实画像（`app/backend/data/profiles.db`）复核，证据链完整：

| 现象 | 数据证据 | 代码原因 |
|---|---|---|
| 练了 27 次还对，仍判"没掌握" | 11-19 到 11-22 共 31 张含 `on track` 的卡，答对 27 张（87%）；`vocab['on track']` 仍为 `deaf` | Today 作答走 `/api/training/record` → `models.record_daily_listening` 只写 `daily[date].listening`，**从不回写 vocab**；vocab 四态只有测评路径会写 |
| 每天推送同一个词 | `deaf_words = ['on track']`（唯一一条）；`today_goal.words = ['on track']` | `daily/recap` 明日目标 = `deaf_words[:5]`；`generator_messages` 强制"优先围绕 today_goal 出题" → LLM 每天生成它的变体（stay/back/keep it/Are we on track?） |
| 报告页永远不变 | `vocab_state_counts = {unknown:2, deaf:1, recognized:15, automatic:0}` | `automatic` 永远为 0，因为只有测评写过一次（11-19） |
| 难度断崖 | 11-21 准确率 0.812 → 3 档 → 11-22 8 题对 1 → 0.125 → 立刻掉到 1 档 | `generation.target_difficulty` 只看 `calibration.last_accuracy` **单次值**，无平滑、无滞后 |

## What Changes

1. **练习回写掌握度**：新增 `models.observe_vocab_practice`，Today 每张卡作答即回写 vocab（对→`hits`/`streak`，错→`misses`，`streak>=2` → `automatic`），并做**词块归一化**把整句卡（`We're not on track to hit the deadline.`）映射回短语词条（`on track`）。
2. **历史证据回灌**：`migrate_vocab_evidence` 一次性（幂等、带 flag）把已有 `daily.listening` 记录按时间顺序回灌 vocab —— 用户现有 4 天练习立刻被承认。
3. **掌握毕业**：`is_vocab_mastered`（`automatic`，或样本≥3 且正确率≥80%）→ 从"待练"名单出队，不再进今日目标、不再出现在报告"哑巴词汇"里。
4. **今日目标改"到期词"**：`models.due_words` = 未掌握 + 最久没练 + 排除最近 7 天出过的，取代固定 `deaf_words[:5]`。
5. **出题去重**：新增 `recent_items` 展示窗口（7 天）+ 已掌握词块过滤 + prompt 明令"不要同一词的变体凑数"；种子题库加日期种子（原来固定种子导致同难度每天同一批词）。
6. **难度平滑**：`record_accuracy` 记录按日准确率历史，`_smoothed_difficulty` 用最近 3 天均值 + **连续性滞后**（连续 2 天同档才换），`target_difficulty` 优先读校准值。

## Non-goals

- 不做 UI 改动（本轮纯后端；"我会了/太难了"按钮与"为什么推它"属于 P2）。
- 不做背诵（recitation）的等级带与弱语块毕业 —— 用户 `recitation.attempts = 0`，尚未使用。
- 不做听力盲区（hearing）的衰减。
- 不改 TTS / 语音链路。

## Impact

- 后端：`app/models.py`（主体）、`app/generation/service.py`、`app/llm/prompts.py`、`app/main.py`
- 数据：画像新增域字段 `recent_items`、`accuracy_history`，profile 顶层 `vocab_backfill_at`；`setdefault` 兼容老数据，无 DB 迁移
- 用户可见：报告页"哑巴词汇"数量下降、已掌握词不再天天出现、难度不再单日断崖
- 兼容：`/api/generate`、`/api/plan` 响应结构不变（`plan_focus` 新增 `due_words` 字段，旧字段保留）
