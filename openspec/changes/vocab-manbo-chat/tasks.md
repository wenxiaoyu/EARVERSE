# 任务：单词卡 Manbo 对话机器人

## 后端

- [x] 1. `vocab/tutor.py`：单词导师 system prompt + 单词上下文注入 + `start/turn/stream_turn`（复用 `llm.chat`/`llm.stream_chat` + `vocab_ai.phonics` 缓存）
- [x] 2. `main.py`：新增 `POST /api/words/{word}/chat/start`、`/chat/turn`、`/chat/turn/stream`（SSE 复用 coach 模式）

## 前端

- [x] 3. `api.ts`：新增 `wordsChatStart(word)`、`wordsChatTurn(word, text, history)`
- [x] 4. `components/WordManboChat.tsx`：新建对话组件（复用 useVadRecorder + playMira + MascotAvatar + SSE 流式；文字为主、语音可选；挂载自动开场播报）
- [x] 5. `Words.tsx`：揭晓页替换一次性 Manbo 讲解为 `<WordManboChat word={item} />`
- [x] 6. `styles.css`：对话面板样式

## 验证

- [x] 7. pytest：新增 `test_vocab_tutor.py`（可降级 + prompt 组装 + spoken 拆分），vocab 相关 12 passed
- [x] 8. `tsc` + vite build 通过
- [x] 9. Web 实测：/chat/start 开场（中英混合）、/chat/turn 追问、流式 delta/done 均正常
