# 设计：Manbo 单词讲义稿

## 数据模型

```json
{
  "lines": [{"en": "英文一句", "zh": "中文对照一句"}],
  "spoken": "全部 en 连接成的纯英文讲义（Manbo 播报）"
}
```

- `en`：Manbo 朗读的英文（读音/音标描述/记忆法/释义/例句，8～14 行）。
- `zh`：逐句中文对照，仅进入文字稿。
- 禁音标符号：`en` 用真实词参照（"the a sounds like the a in cat"），后端 `_strip_ipa()` 兜底。

## 生成 prompt（已与用户逐字确认）

- System：Manbo 人设 + 四段式覆盖顺序（读音音标 → 记忆法任选其一 → 释义 → 例句）+ 只输出 JSON `{"lines":[...]}` + 8～14 行规则。
- User：注入 word/ipa/pos/中文/例句/例句中文/词根拆解/场景（image）。
- `temperature=0.7`、`max_tokens=900`。

## 持久化

SQLite 表 `word_lectures(word PK, data, updated_at)`，随 `EARVERSE_DATA_DIR`。
`GET /api/words/{word}/lecture`：命中返回缓存；miss 才调 LLM 并落库。

## 前端（WordCard 学习阶段）

- 大 Manbo 头像（`MascotAvatar`，speaking 动画 + amplitude）。
- 自动 `playMira(spoken)`；「重听」按钮；「中英文对照 ▾」默认收起；「和 Manbo 对话」展开 `WordManboChat`。
- 切词卸载时 `stopMira()` + `aliveRef` 防竞态。

## 降级

- LLM 未配置 / 生成失败 → 返回 `{lines:[], spoken:""}`，前端显示「讲义生成失败，重试」，不影响对话与自测。
