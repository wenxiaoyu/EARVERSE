# Verify Report: vocab-memorization

## Overall Verdict: PASS（含 1 项数据资产局限，功能完整可用）

## 验证结果

| 项 | 结果 |
|----|------|
| 后端 import | ✅ `models` / `seeddata` / `vocab.srs` / `vocab.service` 无错误 |
| SRS 单测 | ✅ 22/22 通过（四档边界、掌握判定、到期队列） |
| API 单测 | ✅ 22/22 通过（words 域隔离、计划、复习回写、统计、词库完整性） |
| 全量 pytest | ✅ 239 passed；❌ 2 failed（**预先存在**：`test_report_metrics` 硬编码日期 `2026-11-20` 造数据，`compute()` 用真实当前日期，两者不在同一周导致 score=None。该测试与 reports/metrics.py 均不在本次改动范围，git status 无 M） |
| 前端构建 | ✅ `tsc -b && vite build` 通过（71 modules） |
| API 冒烟 | ✅ `/api/words/plan`、`review`（含 400 拒绝非法评分）、`roots`、`roots/{root}`、`stats`、`{word}`（含 404）全链路通过 |

## 功能清单（已实现）

1. **SRS 间隔重复**：`vocab/srs.py` SM-2 简化，四档自评（again/hard/good/easy），间隔 1→3→7→15→30→60→90 上限，ease 1.3–2.8，mastered = reps≥6 且 interval≥30。
2. **画像独立域 `words`**：`models.py` 顶层 `words` 域，与听辨 `vocab` 四态完全隔离（测试验证）。
3. **词库 + 词根库**：`seeddata.py` 加载 `words.json` / `roots.json`，内存索引 `word_index` / `roots_index` / `word_list_ordered`（词根家族顺序）。
4. **后端 API**：`/api/words/{plan,review,roots,roots/{root},stats,{word}}`。
5. **前端「单词」页**：`Words.tsx` 三 Tab（学习主动回忆卡 / 词根家族 / 进度统计），一级导航，TTS 发音。
6. **生成脚本**：`app/scripts/generate_vocab.py` 断点续跑 + 全局去重 + 轮次 avoid + 校验。

## 已知局限（数据资产，需后续优化）

**词库 1022 词（目标 3000），词根 468 个太细碎。**

根因：让 LLM **凭空枚举**「频率 1500–3000 的中低频常用词」超出了 deepseek-flash 能力边界——出现 `合格词过少 2/50`、大量跨批次重复（去重后每批仅剩 ~14 词）、以及伪词根（如把 careful/carry/cheer 归到 `car` 词根、along/belong/length 归到 `long`）。371/468 词根仅含 1 词，串记价值有限。

**改进方向（需用户决策，见下）**：词形 + 词根是客观数据，应来自权威词表 + 策划词根表，而非 LLM 枚举；LLM 只生成释义/例句/口诀/词源（其擅长的主观创作）。

## 兼容性

- 纯增量：新增 `words` 域（setdefault）、新增 API、新增页面；现有 `/api/*`、听辨 `vocab`、四步编排均不变。
- 老画像直接可用；词库缺失时单词页空态提示，不崩溃。

## 追加验证：AI 记忆增强 + Manbo 讲师（A 路径）

| 项 | 结果 |
|----|------|
| 后端 AI 服务 import | ✅ `vocab.ai` 无错误 |
| 全量 pytest | ✅ 239 passed（2 个预先存在的 test_report_metrics 失败，与本次无关） |
| 前端构建 | ✅ `tsc -b && vite build` 通过（71 modules） |
| Manbo 英文讲解 | ✅ 真实 LLM 验证：`inspect` → "Inspect means to look at something very carefully… Tip: 'in' + 'spect' = look inside."（简单英语 + 释义 + 例句 + 词根提示，全英文无中文） |
| 语境对话 | ✅ `meeting` → 3 句真实对话自然嵌入 |
| 词根串讲 | ✅ `fer` → 故事串起 suffer/prefer/offer/transfer/refer/difference + 口诀 |
| 动态记忆钩子 | ✅ `available` → 音近联想"啊，外卖！(a-vai-lable)" |

**AI 功能与降级**：4 个 AI 端点均 `llm is None` 时返回 `{"text": ""}`，前端隐藏区块，SRS 基础学习不受影响（符合可降级原则）。

**文字版与 Manbo 版并行**：语境卡/词根串讲/记忆钩子（文字，含中文理解）+ Manbo 英文讲解（语音，全英文听力），互为补充而非替代。

## 追加验证：场景化词库（日常口语够用，混排推进）

| 项 | 结果 |
|----|------|
| 词库规模 | ✅ 1691 词（general 779 + 24 场景 912），接近日常口语够用目标 |
| 场景覆盖 | ✅ 24 类场景全覆盖（work/meeting/medical/dining/travel/emergency…） |
| 混排推进 | ✅ 词根家族串记 + 场景混排同时生效：学习顺序前 8 词为 `part` 家族（partner/participate/depart/departure/apartment/parcel/party/part），场景混在 client/collab/travel/airport/rent/neighbor |
| 词根家族 | ⚠️ 687 词根，≥3 词家族 75 个（有串记价值），1 词家族 493 个（LLM 生成词根的固有局限，已按"有真实词根才填、宁可不拆"原则收敛） |
| scene 标签 | ✅ 每词带 scene，语境卡按场景生成贴切对话 |
| 数据完整性 | ✅ 22 单测通过，word 唯一、字段完整 |

## 追加验证：客观掌握测试（4 选 1，替代主观自评）

| 项 | 结果 |
|----|------|
| AI 干扰项质量 | ✅ 实测：`available` 正确"可获得的；有空的" vs 干扰"可用的；有效的 / 可接近的；平易近人的 / 可接受的；合格的"——语义相近、有区分度 |
| 本地降级 | ✅ `_local_quiz` 同词性词库词干扰项，4 选项 + 正确项定位正确（单测覆盖） |
| 客观判分映射 | ✅ 答对+反应快(<1.2s)→easy / 答对→good / 答错→again，由系统计时，不依赖用户主观 |
| 学习/测试分离 | ✅ 新词「揭晓学习 → 当堂测」；复习「直接测试 → 揭晓答案」 |
| 测试 | ✅ 24 单测通过（新增 2 个 quiz 测试）；全量 239 passed（2 预先存在失败）；前端构建通过 |

**核心改进**：掌握判定从「揭晓后 4 档主观自评」改为「客观 4 选 1 测试 + 系统计时」，AI 拿到的每个词状态都是被测试验证过的，避免用户高估/低估导致的 SM-2 误判。

## 追加验证：干扰项平衡（避免过度近义歧义）

| 项 | 结果 |
|----|------|
| 干扰项策略 | ✅ 从"近义词"改为"同根/形近/同场景词"，明确错误但有迷惑性 |
| 实测 `adapt` | 正确"适应"，干扰"收养(adopt)/态度(attitude)/转换插头(adapter)"——形近易混、明确可分 |
| 实测 `negotiate` | 正确"谈判"，干扰"导航(navigate)/否定(negate)/忽视(neglect)"——同根不同义 |
| 实测 `available` | 正确"可获得的；有空的"，干扰"可避免的/可改变的/可评价的"——-able 形近、含义明确不同 |
| 同根词候选 | ✅ 词条带 root 时，同根家族词释义作为干扰项候选传给 AI（强化词根记忆） |
| 测试 | ✅ 24 单测通过 |

**平衡点**：干扰项不再用"检查 vs 审视"这类无法区分的近义词，改用"respect(尊重)/prospect(前景)"这类同根不同义词——有迷惑性（同根/形近）但不造成多答案歧义。

## 追加验证：Manbo 连贯讲解（语境融入）

| 项 | 结果 |
|----|------|
| 连贯性 | ✅ 一段流畅讲解：释义 → 例句 → 词根 → 自然过渡 "Now listen to how it sounds in real life:" → 对话 → 鼓励语 |
| 语境引出 | ✅ 2-3 轮 A/B 对话自然嵌入词，`appointment` 自动落在医疗预约场景（scene 驱动） |
| 对话分行 | ✅ 前端 `white-space:pre-line` 让对话每行显示 |
| 独立语境区块 | ✅ 已移除，语境由 Manbo 讲解一体呈现（不再重复两处） |
| 测试 | ✅ 24 单测通过；前端构建通过 |

## 追加验证：多题连测（至少 2 种题型）

| 项 | 结果 |
|----|------|
| 连测组合 | ✅ 复习词：第 1 题固定看英选中 + 第 2 题随机（看中选英/听音辨义/拼写填空） |
| 综合判分 | ✅ 2 题全对才 easy/good（按总反应时间），任一错 → again |
| 进度显示 | ✅ "第 1/2 题" + 题型标签 |
| 新词 | ✅ 仍 1 题（看英选中，刚学先认识） |
| 前端构建 | ✅ 通过 |

## 追加验证：语境对话自然化（去 A/B 标签）

| 项 | 结果 |
|----|------|
| 语境对话形式 | ✅ 从 "A: / B:" 标签改为自然引号对话 + 停顿 |
| TTS 朗读 | ✅ 不再读出 "A、B" 标签，朗读连贯 |
| 实测 | ✅ available：`"Hi Sam, are you available...?" "Let me check... yes, I'm free after two."` |
| 测试 | ✅ 24 单测通过 |

## 追加验证：词根颜色标注 + 词汇列表

| 项 | 结果 |
|----|------|
| 词根标注 | ✅ 前缀蓝 / 词根琥珀+下划线 / 后缀绿，`inspect` 显示 in(蓝)+spect(琥珀)+suffix |
| 词汇列表 | ✅ `GET /api/words/list?status=all/mastered/reviewing`，复习中按到期时间排序、已掌握排后 |
| 掌握判定 | ✅ SRS `reps≥6 且 interval≥30`（连续答对 6 次且间隔达 30 天） |
| 测试 | ✅ 24 单测通过；前端构建通过 |

## 追加验证：重量方案（词根表 + 记忆画面）

| 项 | 结果 |
|----|------|
| 伪词根收敛 | ✅ 687 → 79 个标准词根（review=re-再+vid/vis看，客观准确） |
| 记忆画面 | ✅ 100% 覆盖：overview→🦅老鹰高空俯瞰全局 / meeting→📅围坐桌边日历圈出三点 |
| 口诀分级 | ✅ 有词根词口诀可空，无词根词才音形义 |
| 测试答案暴露 | ✅ quiz 阶段非 en2zh 题型隐藏英文单词 |
| 词库规模 | ✅ 1025 词（942 场景 + 83 虚词），日常口语够用 |
| 测试 | ✅ 24 单测通过；前端构建通过 |

## 追加验证：SVG 联想图

| 项 | 结果 |
|----|------|
| SVG 覆盖 | ✅ 1025/1025 词全部有 SVG 联想图 |
| 质量 | ✅ review=文档+眼睛 / meeting=两人围坐 / negotiate=谈判桌，扁平风格配色合理 |
| API | ✅ plan/word_detail 返回带 svg 字段 |
| 前端 | ✅ 学习卡「画面」区块渲染 SVG + emoji 文字 |
| 测试 | ✅ 241 passed（2 预先存在失败）；前端构建通过 |
