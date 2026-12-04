# 任务：每日新词 40% 混入

- [x] 1. `generation/service.py`：新增 `NEW_WORD_RATIO`、`split_review_new`、`generate_novel_words`、`_filter_novel`；`generate_items` 支持 60/40 混入并接受 `vocab`/`new_ratio`。
- [x] 2. `llm/prompts.py`：新增 `novel_words_messages`；`pronunciation_items_messages`、`recitation_passage_messages` 接受 `novel_words`。
- [x] 3. `pronunciation/service.py`：`generate_items` 混入新词嵌入句。
- [x] 4. `recitation/service.py`：`generate_passage` 接受 `novel_words` 并注入 target_words/chunks。
- [x] 5. `main.py`：`/api/generate`、`/api/pronunciation/items`、`/api/recitation/*`、`/api/scenario/hint` 计算并混入新词；生成后 `record_shown_items`。
- [x] 6. 测试：新增 `test_new_word_mix.py`（配比、无 LLM 时新词为空、`_filter_novel` 去重/避旧词）；更新受影响的既有测试。
- [x] 7. 构建 + 全量 pytest + 重启常驻服务。
