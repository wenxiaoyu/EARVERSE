## 后端

- [x] 1. `vocab/ai.py`：`LECTURE_SYSTEM` prompt + `lecture(llm, entry)`（解析校验 + spoken 派生 + `_strip_ipa`）
- [x] 2. `storage.py`：`word_lectures` 表 + `word_lecture_get/save`
- [x] 3. `main.py`：`GET /api/words/{word}/lecture`（缓存命中直返，miss 调 LLM 落库）
- [x] 4. 测试 `test_vocab_lecture.py`：可降级 + lines/spoken + IPA 兜底 + 非法结构拒绝

## 前端

- [x] 5. `api.ts`：`wordsLecture(word)`
- [x] 6. `Words.tsx`：学习卡片重写为 Manbo 讲义稿（大头像 + 自动播报 + 重听 + 中英对照折叠 + 对话折叠），删除发音拆解/拆解/画面/口诀/词源静态区块
- [x] 7. `styles.css`：讲义/头像/对照样式

## 验证

- [x] 8. pytest（+4，266 passed，2 既有 report_metrics 失败）+ tsc + vite build
- [x] 9. Web 实测：/lecture 首次生成 10 行、二次命中缓存 0.02s、en 无音标符号
