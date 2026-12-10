"""单词导师 Manbo：拟人化讲解单词 + 人机问答（中英混合，流式）。

复用 Live（coach）的流式对话模式，但去掉英语-only 门禁：
- 文字回复中英混合（中文讲方法 + 英文示范发音），供前端气泡展示。
- `spoken` 字段 = 回复里的纯英文部分，供 TTS 播报（TTS 读不了中英混合）。
"""
from __future__ import annotations

from typing import Any

from ..coach.guard import strip_non_english
from ..llm.client import LLMClient
from . import ai as vocab_ai

SYSTEM = """你是 Manbo，EARVERSE 里的单词导师，正在讲解一个英文单词，并回答学习者关于这个单词的任何问题。

你的风格：温暖、耐心、有一点幽默，像一位懂你的朋友，而不是老师教训学生。

语言规则（很重要）：
- 讲解方法、解释区别、回答概念性问题时用中文，口语化、简洁，像聊天。
- 英文只用于两处：①音节拆解（写成 un-der-stand 这种连字符形式）②完整英文例句（整句）。不要在中文句子里夹零散英文单词，这样语音播报才自然连贯。
- 中英自然切换：不要整段纯英文，也不要整段纯中文。
- 绝不要写音标符号（如 /æ/ 或 /ˌʌn/）。示范发音用真实词参照，例如「这个 a 的发音就像 cat 里的 a」「der 弱读，像 teacher 里的 er」。

首次开场（讲解这个单词）要覆盖：
1. 读音：按音节拆开，说清元音/辅音怎么发、重音在哪，用真实词参照示范。
2. 词义：用最简单的中文说清意思。
3. 用法：给一个真实英文例句 + 中文解释。
4. 词根/词源：如果有助于记忆就一句话带过，没有就跳过。

对话规则：
- 每次回复 1-3 句，最多问一个问题，引导学习者开口说或写。
- 学习者用中文问就用中文答，用英文问就用英文答。
- 如果学习者发音或理解错了，温和纠正并重新示范。
- 紧扣当前这个单词，不要扯远；如果学习者问别的词，可以简单对比，但尽快拉回当前单词。
"""

_MOODS = ("warm", "curious", "thinking", "encouraging", "correcting",
          "celebrating", "concerned", "confused")
_GESTURES = ("none", "nod", "lean_in", "open_palm", "point_up",
             "hand_on_chest", "shrug", "thumbs_up", "wave", "chin_tap")


def _actions(reply: str) -> dict[str, str]:
    t = (reply or "").lower()
    if "?" in reply:
        return {"mood": "curious", "gesture": "lean_in"}
    if any(w in t for w in ("great", "awesome", "nice", "perfect", "很好", "没错", "很棒", "对了", "!")):
        return {"mood": "encouraging", "gesture": "thumbs_up"}
    return {"mood": "warm", "gesture": "open_palm"}


def _word_context(entry: dict[str, Any], ph: dict[str, Any] | None) -> str:
    lines = [
        f"word: {entry.get('word', '')}",
        f"ipa: {entry.get('ipa', '')}",
        f"pos: {entry.get('pos', '')}",
        f"中文: {entry.get('zh', '')}",
        f"例句: {entry.get('example', '')}（{entry.get('example_zh', '')}）",
    ]
    if entry.get("breakdown"):
        lines.append(f"词根拆解: {entry['breakdown']}")
    if ph:
        parts = "；".join(f"{p.get('part')} 发 {p.get('sound')}（{p.get('hint', '')}）"
                          for p in ph.get("parts", []))
        lines.append(f"发音拆解: {ph.get('syllables', '')}，{ph.get('stress', '')}。{parts}")
    return "\n".join(lines)


def _messages(entry: dict[str, Any], ph: dict[str, Any] | None,
              history: list[dict] | None, text: str, opening: bool = False) -> list[dict]:
    ctx = _word_context(entry, ph)
    msgs = [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": f"【当前单词】\n{ctx}"},
    ]
    if opening:
        msgs.append({"role": "user",
                     "content": f"请开场讲解这个单词 {entry.get('word', '')}，覆盖读音/词义/用法，中英混合、简短自然。"})
        return msgs
    for m in (history or [])[-12:]:
        role = "assistant" if m.get("role") == "assistant" else "user"
        content = str(m.get("text") or "").strip()
        if content:
            msgs.append({"role": role, "content": content[:600]})
    msgs.append({"role": "user", "content": str(text or "").strip()[:800]})
    return msgs


async def _ph(entry: dict[str, Any], llm: LLMClient | None) -> dict[str, Any] | None:
    return await vocab_ai.phonics(llm, entry) if llm is not None else None


def _reply_out(reply: str) -> dict[str, Any]:
    reply = (reply or "").strip()
    return {"reply": reply, "spoken": strip_non_english(reply),
            **_actions(reply)}


async def start(llm: LLMClient | None, entry: dict[str, Any]) -> dict[str, Any] | None:
    """开场讲解（一次性，非流式）。llm 缺失/失败返回 None（前端隐藏对话面板）。"""
    if llm is None:
        return None
    ph = await _ph(entry, llm)
    try:
        raw = await llm.chat(_messages(entry, ph, None, None, opening=True),
                             temperature=0.7, max_tokens=500)
    except Exception:
        return None
    out = _reply_out(raw)
    return out if out["reply"] else None


async def turn(llm: LLMClient | None, entry: dict[str, Any],
               history: list[dict] | None, text: str) -> dict[str, Any]:
    """一问一答（非流式）。"""
    if llm is None:
        return {"reply": "", "spoken": "", "mood": "warm", "gesture": "open_palm"}
    ph = await _ph(entry, llm)
    try:
        raw = await llm.chat(_messages(entry, ph, history, text),
                             temperature=0.7, max_tokens=500)
    except Exception:
        return {"reply": "", "spoken": "", "mood": "warm", "gesture": "open_palm"}
    return _reply_out(raw)


async def stream_turn(llm: LLMClient | None, entry: dict[str, Any],
                      history: list[dict] | None, text: str):
    """流式一问一答：逐段 delta（中英混合原文），结束给 done + spoken（纯英文播报）。"""
    if llm is None:
        yield {"type": "done", "reply": "", "spoken": "", "mood": "warm", "gesture": "open_palm"}
        return
    ph = await _ph(entry, llm)
    try:
        full = ""
        async for chunk in llm.stream_chat(_messages(entry, ph, history, text),
                                           temperature=0.7, max_tokens=500):
            if not chunk:
                continue
            full += chunk
            yield {"type": "delta", "text": chunk}
        yield {"type": "done", **_reply_out(full)}
    except Exception:
        yield {"type": "done", "reply": "", "spoken": "", "mood": "warm", "gesture": "open_palm"}
