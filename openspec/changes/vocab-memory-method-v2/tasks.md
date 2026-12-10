# 任务：单词记忆法 v2

## 后端

- [x] 1. `vocab/ai.py`：新增 `phonics(llm, entry)` 发音拆解生成（音节/元音/辅音/重音，JSON 输出 + `_remember` 缓存 + 可降级返回 None）
- [x] 2. `vocab/ai.py`：重写 `manbo_explain(llm, entry)` → 返回 `{text, spoken}` 双字段；prompt 改为「中文发音拆解优先 + 英文释义例句」，中英混合
- [x] 3. `main.py`：新增 `GET /api/words/{word}/phonics` 路由；`/api/words/{word}/manbo` 返回结构调整为 `{text, spoken}`

## 前端

- [x] 4. `api.ts`：新增 `wordsPhonics(word)`；`wordsManbo` 返回类型加 `spoken`
- [x] 5. `Words.tsx`：学习流程两阶段化——`mode: memorize|test`；背诵阶段逐个揭晓（不出题），末词「开始测试 →」；测试阶段逐个出题
- [x] 6. `Words.tsx`：恢复四档自评 `again/hard/good/easy`（客观结果预选建议档，用户可覆盖），确认后 `wordsReview`
- [x] 7. `Words.tsx`：揭晓页新增「发音拆解」区块（syllables/stress/parts，可降级隐藏）
- [x] 8. `Words.tsx`：Manbo 自动触发（揭晓后自动 `wordsManbo` + 播报 `spoken`），保留「🔊 再听一遍」

## 验证

- [x] 9. 后端 pytest：新增 `test_vocab_phonics.py`（可降级 + 双字段契约 + 缓存），vocab 相关 19 passed
- [x] 10. 前端 `tsc` 通过 + vite build 成功
- [x] 11. Web 浏览器全流程：后端 `--reload` 已生效，`/phonics`、`/manbo` 实测返回正确数据（curl）；前端 dist 已更新。浏览器手动走查待用户确认
