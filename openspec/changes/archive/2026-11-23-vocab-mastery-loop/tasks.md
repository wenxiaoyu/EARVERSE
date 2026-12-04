# Tasks — vocab-mastery-loop

## 1. 模型层：掌握度闭环 [mode: tdd]

- [x] 1.1 `models.py` 新增掌握度常量与判定：`VOCAB_MASTERED_MIN_SAMPLES=3`、`VOCAB_MASTERED_ACCURACY=0.8`、`is_vocab_mastered(entry)`、`mastered_words(domain_profile)` <!-- files: app/backend/app/models.py -->
- [x] 1.2 `models.py` 词块归一化 `match_vocab_key(vocab, text)` + `normalize_vocab_key(text)`（小写/压缩空白/去首尾标点） <!-- files: app/backend/app/models.py, deps: group-1 -->
- [x] 1.3 `models.py` 练习状态机 `_apply_practice(bucket, text, correct, reaction_ms, at)` + 对外 `observe_vocab_practice(profile, domain, text, correct, reaction_ms, source)` <!-- files: app/backend/app/models.py, deps: group-1 -->
- [x] 1.4 `models.py` 历史回灌 `migrate_vocab_evidence(profile)`（幂等，`vocab_backfill_at` 打标，按时间顺序回放 daily.listening） <!-- files: app/backend/app/models.py, deps: group-1 -->
- [x] 1.5 `models.py` 出题调度 `due_words(domain_profile, exclude, limit)`、`record_shown_items`、`recent_item_keys`；`_empty_domain` 增加 `recent_items`/`accuracy_history` <!-- files: app/backend/app/models.py, deps: group-1 -->

## 2. 模型层：难度平滑 [mode: tdd]

- [x] 2.1 `models.py` `record_accuracy(profile, domain, accuracy, total)` + `_accuracy_band`/`_smoothed_difficulty`（最近 3 天均值 + 连续 2 天滞后），写 `calibration.difficulty` 与 `accuracy_history` <!-- files: app/backend/app/models.py, deps: group-1 -->

## 3. 生成侧 [mode: standard]

- [x] 3.1 `generation/service.py` `target_difficulty` 优先读 `calibration.difficulty`，否则回退 vocab 启发式 <!-- files: app/backend/app/generation/service.py -->
- [x] 3.2 `generation/service.py` `seed_items` 洗牌种子含日期 + avoid，avoid 命中排末尾；新增 `filter_items`（已掌握/最近出过 → 丢弃或降权，不足时用种子池补齐） <!-- files: app/backend/app/generation/service.py, deps: group-3 -->
- [x] 3.3 `llm/prompts.py` `generator_messages` 增加 avoid_words 指令："不要重复已掌握/最近练过的词，不要用同一词的变体凑数" <!-- files: app/backend/app/llm/prompts.py, deps: group-3 -->

## 4. 接口接线 [mode: standard]

- [x] 4.1 `main.py` `_profile()` 调用 `migrate_vocab_evidence`，迁移后落盘（幂等） <!-- files: app/backend/app/main.py -->
- [x] 4.2 `main.py` `/api/training/record`：作答回写 `observe_vocab_practice`（用 `text` 做词块归一化，支持可选 `reaction_ms`） <!-- files: app/backend/app/main.py, deps: group-4 -->
- [x] 4.3 `main.py` `/api/daily/recap` + `/api/training/result`：改用 `record_accuracy`；`next_goal.words` 改用 `due_words`（排除最近出过） <!-- files: app/backend/app/main.py, deps: group-4 -->
- [x] 4.4 `main.py` `/api/generate`：excerpt 带 `avoid_words`/`due_words`，出题后 `record_shown_items` + `filter_items`；`_goal_for_today` 规则兜底改用 `due_words`；`training.plan_focus` 输出补 `due_words` <!-- files: app/backend/app/main.py, app/backend/app/training/loop.py, deps: group-4 -->

## 5. 测试与验证 [mode: tdd]

- [x] 5.1 新增 `app/backend/tests/test_vocab_mastery.py`：归一化映射、状态机（连对 2 次→automatic、错一级降级）、毕业判定、due_words 排序与排除、回灌幂等、难度滞后（真实历史 → 保持 2 档） <!-- files: app/backend/tests/test_vocab_mastery.py, deps: group-5 -->
- [x] 5.2 `python -m pytest app/backend/tests -q` 全绿（既有 2 条 report_metrics 基线失败除外）
- [x] 5.3 真实画像回放：`on track` 回灌后应 `is_vocab_mastered=True`、从 `deaf_words`/`due_words` 出队、`/api/generate` 结果不再含 on track 变体；写 `verify-report.md`
- [x] 5.4 `cd app/frontend && npm run build` 通过（本轮不动前端，确认未破坏）
