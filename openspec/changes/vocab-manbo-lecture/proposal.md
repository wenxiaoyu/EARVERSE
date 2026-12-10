# 单词模块重构：Manbo 讲义稿

## 为什么

现有单词卡堆叠过多区块（释义/例句/发音拆解/拆解/画面/口诀/词源/一次性 Manbo 讲解/对话），信息过载，且记忆法写死在词库字段里，不是 LLM 动态判断。

## 做什么

- 学习卡片只显示大 Manbo 头像，加载后自动用英语播报一份「讲义稿」。
- 讲义稿由 LLM 判断记忆法（拆分/谐音/词根/场景/联想任选其一），覆盖读音、音标（真实词参照，不读音标符号）、记忆法、释义、例句。
- 「中英文对照」逐行 en/zh，默认收起，点击才展开。
- 「和 Manbo 对话」按钮复用既有 WordManboChat 实时对话。
- 讲义稿首次生成后落 SQLite（word_lectures 表），后续相同单词零 LLM 调用。

## 影响范围

- 后端 `vocab/ai.py` 新增 `lecture()`，`storage.py` 增 `word_lectures` 表，`main.py` 增 `GET /api/words/{word}/lecture`。
- 前端 `Words.tsx` WordCard 学习阶段重写，`api.ts` 增 `wordsLecture`，`styles.css` 增讲义样式。
- 保留自测（先背后测 + 四档自评）与列表/词根/统计 tab 不变。
