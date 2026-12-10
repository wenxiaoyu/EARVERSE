# 联想词库（Associative Vocab Library）

## 为什么

用户输入一个英文单词，生成一套「联想记忆簇」数据（核心义 / 记忆锚点 / 场景 / 同义词 / 近义词 / 词根族 / 易混词），页面按选中的词动态切换展示，并支持簇内自测。参照既有 HTML 原型「词汇量暴增词库」的功能，但数据由 LLM 按需生成而非硬编码。

## 做什么

- 新增「词库」tab（独立于现有「单词」记忆 tab）。
- 输入英文单词 → 后端 LLM 一次性生成完整词条 JSON → 持久化 → 页面选中并展示。
- 已存在的词：不重复生成，直接提示并跳转到该词页面。
- 学习视图：词头 hero + 记忆锚点 + 词簇地图（同义内圈/近义外圈）+ 词根星图 + 易混表 + 词条弹卡片。
- 自测视图：闪卡 + 四档打分（忘了/模糊/记得/秒答），中↔英切换，键盘快捷键。
- TTS 复用耳界现有 Edge TTS（`speak`/`playMira`），不用浏览器 speechSynthesis。

## 影响范围

- 后端新增 `app/backend/app/assoc/`（srs / ai / service），`storage.py` 增表，`main.py` 增路由。
- 前端新增 `views/AssocVocab.tsx`，`App.tsx` 增 tab，`NavIcon.tsx` 增图标，`api.ts` 增接口，`styles.css` 增样式。
- 不触碰现有「单词」记忆功能与 3488 词库。
