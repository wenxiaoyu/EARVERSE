"""全局「问 Manbo」：通用英语老师（English-only，任意英语问题）。"""
from __future__ import annotations

from typing import Any

from ..coach import guard
from ..llm.client import LLMClient

SYSTEM = """You are Manbo, the AI English tutor inside EARVERSE. You are warm, patient, and a little playful — like a friendly teacher, not a textbook.

Rules:
- Always reply in English, no matter what language the learner uses. If they write Chinese or another language, gently encourage them to try English — in English.
- You can help with anything English: words, grammar, pronunciation, writing, translation, study tips, exam prep.
- Keep replies short and natural: 1-3 sentences, conversational, under 60 words.
- When explaining a word's pronunciation, never write IPA symbols; use real reference words (e.g. "the a sounds like the a in cat").
- Ask a small follow-up question when it helps keep the conversation going."""

GREETING = ("Hey, I'm Manbo! Ask me anything about English — a word, a sentence, "
            "grammar, pronunciation, or how to say something. What's on your mind?")

_FALLBACK = "That's a good one. Let's try it in English — what would you like to ask?"


def _infer_actions(reply: str) -> dict[str, str]:
    t = (reply or "").lower()
    if "?" in reply:
        return {"mood": "curious", "gesture": "lean_in"}
    if "!" in reply or any(w in t for w in ("great", "awesome", "nice", "perfect", "good job")):
        return {"mood": "encouraging", "gesture": "thumbs_up"}
    return {"mood": "warm", "gesture": "nod"}


async def start() -> dict[str, Any]:
    return {"greeting": GREETING, "mood": "warm", "gesture": "wave",
            "english_only": True}


async def stream_turn(llm: LLMClient | None, user_text: str,
                      history: list[dict] | None = None):
    """SSE：流式输出 Manbo 的英文回复（English-only）。"""
    text = guard.strip_non_english(user_text)[:800]
    if not text:
        yield {"type": "done", "reply": guard.EMPTY_REPLY, "mood": "curious",
               "gesture": "nod", "english_only": True}
        return
    if llm is None:
        yield {"type": "done", "reply": _FALLBACK, "mood": "warm",
               "gesture": "nod", "english_only": True}
        return

    msgs: list[dict] = [{"role": "system", "content": SYSTEM}]
    for m in (history or [])[-12:]:
        role = m.get("role")
        t = guard.strip_non_english(str(m.get("text") or ""))
        if role in ("user", "assistant") and t:
            msgs.append({"role": role, "content": t[:400]})
    msgs.append({"role": "user", "content": text})

    try:
        full = ""
        async for chunk in llm.stream_chat(msgs, temperature=0.7, max_tokens=160):
            if not chunk:
                continue
            full += chunk
            if not guard.has_cjk(chunk):
                yield {"type": "delta", "text": chunk}
        reply = guard.english_or(full.strip(), _FALLBACK)
        actions = _infer_actions(reply)
        yield {"type": "done", "reply": reply, "mood": actions["mood"],
               "gesture": actions["gesture"], "english_only": True}
    except Exception:
        yield {"type": "done", "reply": _FALLBACK, "mood": "warm",
               "gesture": "nod", "english_only": True}
