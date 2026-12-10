# 设计：联想词库

## 数据模型（对齐 HTML 原型）

每个词条（entry）一个 JSON：

```json
{
  "word": "abandon", "core": "放弃；抛弃（人/计划/希望）", "pos": "v.", "ipa": "/əˈbændən/",
  "hook": "a + band + on：乐队还在台上，人已经走了 → 抛下不管",
  "scene": "🪂 雨夜的空舞台，乐器散落一地",
  "tags": ["写作高频", "六级", "雅思"],
  "same": [{"word","pos","ipa","zh","ex","ex_zh","nuance"}],
  "near": [{"word","pos","ipa","zh","ex","ex_zh","diff"}],
  "roots": [{"affix","gloss","words":[{"word","zh","pos","ipa","note","ex","ex_zh"}]}],
  "confusables": [{"word","diff"}]
}
```

- `same`＝同义（可直接替换），`near`＝近义（需辨异），各含 nuance/diff 说明。
- `roots`＝词根族（1~3 组，每组若干派生词）。

## 持久化（SQLite，随 EARVERSE_DATA_DIR）

在 `profiles.db` 新增两张表（复用 `ProfileStorage` 的锁与连接）：

- `assoc_entries(word TEXT PK, data TEXT, created_at TEXT, updated_at TEXT)`
- `assoc_srs(word TEXT PK, data TEXT, updated_at TEXT)`

SRS 状态按**词**（主词 + 同义 + 近义共用一套 key），与 HTML 的 localStorage 语义一致。

## SRS：盒子模型（1/2/4/8/16 天）

纯函数 `assoc/srs.py`，独立于主词库 SM-2：
- 四档打分：忘了→盒1，模糊→保持，记得→盒+1，秒答→盒+2（上限盒5）。
- 到期日 = 今天 + 盒对应天数；盒≥4 视为「已掌握」。

## 生成（一次 LLM 调用，全量）

`assoc/ai.py::assoc_entry(llm, word)`：
- system 要求输出**完整 JSON**（core/pos/ipa/hook/scene/tags/same/near/roots/confusables）。
- 约束：同义 4~5 个、近义 5 个、词根 1~3 组、易混 3 个；例句真实、音标准确。
- 解析：复用 `vocab/ai._extract_json`；解析失败/结构不完整返回 None（前端提示失败，不落库）。
- `max_tokens=2200`，temperature=0.6。

## 路由

- `GET /api/assoc/entries` → 列表（word/core/pos/ipa + 每个主词的 SRS 态）+ 统计（总数/待复习/已掌握）。
- `GET /api/assoc/entries/{word}` → 完整词条 + 簇内所有词的 SRS 态。
- `POST /api/assoc/entries/{word}/generate` → 已存在返回 `{existed:true, entry}`（不重生成）；否则 LLM 生成、落库、返回 `{existed:false, entry}`。
- `DELETE /api/assoc/entries/{word}` → 删除。
- `POST /api/assoc/review` → `{word, rating(1-4)}` 更新盒子 SRS。

## 前端（`views/AssocVocab.tsx`）

- 布局：左栏（统计 + 搜索 + 列表 + 底部「生成」输入框），主区（学习/自测 toggle）。
- 学习视图：hero + 记忆锚点 + 词簇地图（SVG 椭圆环 + 词牌，同义内圈/近义外圈）+ 词根星图 + 易混表。
- 点词牌/派生词 → 弹卡片（词性/音标/释义/nuance/diff/例句 + 上一/下一个 + 自动朗读）。
- 自测视图：闪卡（中→英 / 英→中），空格翻面，1-4 打分，← 回退。
- 「生成」：输入词 → 调 generate → `existed` 时 toast「已存在，已打开」；否则生成后选中。
- TTS：复用 `api.speak(text, "real")`（Edge TTS）。
- 窄屏：地图竖排降级（同 HTML 的 narrow 分支）。

## 降级与边界

- LLM 未配置 → generate 返回 400「未配置 AI」，前端 toast。
- 生成失败/解析失败 → 返回 500/422，前端 toast「生成失败，请重试」。
- 词规范化为小写去空白；非法词（含中文/空）400。
