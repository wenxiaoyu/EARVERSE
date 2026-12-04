# 设计：每日新词 40% 混入

## 核心抽象

### 1. 新词流 provider（`generation/service.py`）

```python
NEW_WORD_RATIO = 0.4

def split_review_new(count: int, new_ratio: float = NEW_WORD_RATIO) -> tuple[int, int]:
    """返回 (review_count, new_count)。new 至少 1（count>=1 时），不超过 count。"""

async def generate_novel_words(llm, domain, difficulty, count, vocab, avoid, mastered) -> list[dict]:
    """LLM 生成词表外新词块。llm 为 None 时返回 []（产品要求：不兜底种子）。"""
```

- `vocab`：当前场景完整 vocab dict（`{key: {state,...}}`）。
- 生成后用 `_filter_novel` 二次过滤：`normalize_vocab_key` 去重、不在 `avoid`、`match_vocab_key(vocab, word) is None`（不撞已有词块）、不撞 `mastered`。
- 失败/为空直接返回 `[]`，不降级种子——宁可今天新词少，不用旧词冒充新词。

### 2. prompt（`llm/prompts.py`）

新增 `novel_words_messages(domain, difficulty, count, vocab_keys, avoid)`：
- 角色「新词库扩展官」；
- 硬约束：避开 `vocab_keys` 与 `avoid` 的**所有变体**；难度必须为 `difficulty`；1–3 词独立词块，禁止整句/同根词凑数。

修改 `pronunciation_items_messages`、`recitation_passage_messages`：接受 `novel_words: list[str]`，要求把新词自然嵌入（占目标约 40%）。

### 3. 混入点

| 端点 | 复习部分 | 新词部分 |
|---|---|---|
| `/api/generate` | `generate_items` 按 goal 出 `review_count` 卡 | `generate_novel_words` 出 `new_count` 卡，合并去重 |
| `/api/pronunciation/items` | `generate_items` 围绕错音/goal 出 `review_count` 句 | 新词嵌入其余句子 |
| `/api/recitation/today|generate` | weak_chunks/focus_words（复习） | `novel_words` 进 target_words/chunks |
| `/api/scenario/hint` | `plan_focus`（复习重点） | `novel_words` 并入 `focus` |

### 4. 去重闭环

- 调用方计算 `avoid = models.recent_item_keys(profile, domain)` 传入 provider。
- 生成后 `models.record_shown_items(profile, domain, novel_items)`，把新词记入 7 天展示窗口。

## 数据模型

- 无新字段。新词是生成期临时数据；用户练到后经 `observe_vocab_practice` 自然进入 `vocab`。
- 复用 `recent_items`（7 天）避免新词次日重推。

## 关键决策

- **新词无种子兜底**：`generate_novel_words` 在 `llm is None` 时返回 `[]`。复习部分仍保留种子兜底（保证离线可演示）。
- **比例取整**：`new_count = max(1, round(count * 0.4))`，避免小数量时 40% 取整为 0 导致「今天没新词」。
- **最小对立对豁免**：纯音素训练，不做词汇混入。
