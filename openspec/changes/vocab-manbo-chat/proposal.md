# 单词卡 Manbo 对话机器人：拟人化讲解 + 人机问答

## Why

当前单词卡的 Manbo 是「一次性讲解」：自动播报一段预生成讲解后即结束，用户无法追问（如「这个词和 X 有什么区别？」「能再举个例句吗？」）。

用户要求把 Manbo 升级为**可对话的单词导师**：拟人化讲解单词、实时 LLM 生成、支持人机对话（人提问、Manbo 解答），并复用 Manbo Live（Mira 陪练）的语音对话能力。

## What Changes

1. **后端单词导师**：新增 `app/backend/app/vocab/tutor.py`——单词导师 system prompt（中英混合）+ 单词上下文注入（word/ipa/zh/例句/词根/发音拆解）+ `start`（开场讲解）/ `turn`（一问一答）/ `stream_turn`（流式 SSE）。
2. **后端路由**：新增 `POST /api/words/{word}/chat/start`、`/chat/turn`、`/chat/turn/stream`（复用 coach 的流式 SSE 模式）。
3. **前端对话组件**：新增 `WordManboChat` 组件，复用 `useVadRecorder`（语音输入）+ `playMira`（语音播报）+ `MascotAvatar`（拟人形象）+ 流式 fetch。文字输入为主，语音输入可选。
4. **Words.tsx 集成**：揭晓页把「一次性 Manbo 讲解」替换为「Manbo 对话面板」，Manbo 自动开场，用户可追问。

## Non-goals

- 不改 Live（Coach）本身的英语-only 门禁（单词导师走中英混合，独立 prompt）。
- 不落库持久化对话（每词独立临时会话，切词即清空）。
- 不做多轮跨词记忆（Manbo 只围绕当前单词）。

## Impact

- 新增文件：`app/backend/app/vocab/tutor.py`、`app/frontend/src/components/WordManboChat.tsx`。
- 修改文件：`app/backend/app/main.py`（3 路由）、`app/frontend/src/api.ts`（3 调用）、`app/frontend/src/views/Words.tsx`（集成对话面板）、`app/frontend/src/styles.css`（对话面板样式）。
- 用户可见：单词卡揭晓后，Manbo 拟人化开场讲解，可文字/语音提问，实时流式解答。
- 可降级：未配 LLM 时对话面板隐藏（保留静态词根拆解 + 发音拆解）。
