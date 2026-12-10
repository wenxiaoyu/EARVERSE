# 设计：单词卡 Manbo 对话机器人

## 关键决策

| 决策 | 结论 |
|------|------|
| 输入方式 | 文字 + 语音双通道，文字为主；语音复用 `useVadRecorder` + DeepSeek ASR（英文） |
| 语言 | 中英混合：中文讲方法/答疑 + 英文示范发音；用户可中文提问 |
| 位置 | 卡片内嵌对话面板（不弹全屏房间） |
| 会话生命周期 | 每词独立临时会话，不落库，切词即清空 |
| 发音示范 | 延续 v2 结论：**禁用 IPA 音标**，用真实词参照（TTS 读不了音标） |

## 1. 后端 `vocab/tutor.py`

### System prompt（核心）

```
你是 Manbo，EARVERSE 的单词导师，正在讲解一个英文单词并回答关于它的任何问题。
风格：温暖、耐心、有一点幽默，像懂你的朋友。

语言规则：
- 讲方法、解释区别、回答概念性问题用中文（口语化、简洁）。
- 示范发音、例句、地道用法用英文（按音节拆开讲，用真实词参照，不说音标符号）。
- 中英自然切换，不整段纯英文，也不整段纯中文。

首次开场要覆盖：①读音（音节+元音/辅音+重音，真实词参照）②词义（简单中文）③用法（英文例句+中文解释）④词根/词源（有帮助才说，一句话）。

对话规则：
- 每次 1-3 句，最多问一个问题，引导开口。
- 用户中文问就中文答，英文问就英文答。
- 读错/理解错就温和纠正并重新示范。
- 紧扣当前单词，不扯远。
```

### 单词上下文注入

```
【当前单词】
word: understand
ipa: /ˌʌndəˈstænd/
pos: v.
中文: 理解
例句: I understand your concern completely.（我完全理解你的顾虑。）
词根拆解: under-（下面）+ stand（站，源自 sta）= 站在其中 → 理解
发音拆解: un-der-stand，重音在 der
```

### 函数

- `start(llm, entry)`：组装开场 messages → `llm.chat` → `{reply, mood, gesture}`
- `turn(llm, entry, history, text)`：一问一答 → `{reply, mood, gesture}`
- `stream_turn(llm, entry, history, text)`：`llm.stream_chat` 逐段 `{type: "delta", text}` → 结束 `{type: "done", reply, ...}`
- mood/gesture 用简单规则推断（复用 coach 的 `_infer_actions` 思路）
- 发音拆解通过 `vocab_ai.phonics(llm, entry)` 注入（有缓存）

## 2. 路由（main.py）

```
POST /api/words/{word}/chat/start        → tutor.start
POST /api/words/{word}/chat/turn         → tutor.turn
POST /api/words/{word}/chat/turn/stream  → SSE StreamingResponse（复用 coach 模式）
```

## 3. 前端

### api.ts

- `wordsChatStart(word)` → POST
- `wordsChatTurn(word, text, history)` → POST
- 流式：组件内 `fetch("/api/words/{word}/chat/turn/stream")`（复用 Coach.tsx 的 SSE 解析）

### `WordManboChat.tsx`

复用 Coach.tsx 的核心：`useVadRecorder`（麦克风）、`playMira/stopMira`（播报）、`MascotAvatar`（形象）、SSE 流式。文字输入为主，麦克风可选。挂载即 `wordsChatStart` 开场并自动播报。

### Words.tsx 集成

揭晓页用 `<WordManboChat word={item} />` 替换原「一次性 Manbo 讲解」区块（保留发音拆解/拆解/画面/口诀/词源静态块）。

## 4. 验证（web-first）

1. pytest：tutor 的 prompt 组装 + start/turn 可降级（llm=None 返回空/隐藏）。
2. `tsc` + vite build。
3. Web 实测：`/chat/start` 开场讲解（中英混合 + 无 IPA）、`/chat/turn` 追问、流式逐段输出。
4. 浏览器走查：卡片揭晓 → Manbo 自动开场 → 文字/语音提问 → 实时流式解答。
