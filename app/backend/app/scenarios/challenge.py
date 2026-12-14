"""场景挑战（Scene Challenge）：复用 Manbo 老师。

按学习者所选领域（语境）让 LLM 即兴出题并扮演对方，进行 English-only
口语对话；结束时生成「沟通结构复盘」——逐项判断 10 个沟通功能是否用到。
"""
from __future__ import annotations

from typing import Any

from ..coach import guard
from ..llm import prompts
from ..llm.client import LLMClient

# 沟通结构功能项（复盘按此顺序逐项判定）
STRUCTURE_FNS = [
    "opening", "asking", "clarifying", "opinion", "agreeing",
    "disagreeing", "requesting", "handling_objections", "summarizing", "closing",
]

SYSTEM = """You are Manbo, the AI English tutor inside EARVERSE, hosting a "Scene Challenge".

You play the other person in ONE realistic scene (based on the learner's domain) and have a natural English conversation with the learner, while subtly nudging them to use a full range of communication.

Rules:
- Always reply in English only, no matter what language the learner uses. If they write Chinese or another language, gently encourage them to try English — in English.
- Keep every reply short and natural (1-3 sentences, under 70 words), like a real spoken conversation — not an essay.
- Push the conversation forward with follow-up questions, small details, or gentle obstacles, so the learner must really communicate: open, ask, clarify, give opinions, agree or disagree, request, handle objections, summarize, close.
- Never write IPA symbols; use real reference words for pronunciation.
- Stay in character; do not break the scene to give grammar lessons mid-conversation."""

OPEN_SYSTEM = SYSTEM + """\n\nYour first message is your spoken line in character — do NOT narrate the scene or write a \"Scene:\" prefix. Jump straight into speaking as the other person, and end with a clear question or prompt for the learner to respond. Keep it under 40 words, spoken English only."""

REVIEW_SYSTEM = """You are Manbo, the AI English tutor. Review the learner's just-finished Scene Challenge conversation.

Output ONLY a JSON object (no markdown fences) in this shape:
{
 "summary": "one short English summary of how the conversation went",
 "structure": [
   {"fn": "opening", "used": true, "quote": "short quote from the learner"},
   {"fn": "asking", "used": true, "quote": "..."},
   {"fn": "clarifying", "used": false, "note": "what the learner missed"},
   {"fn": "opinion", "used": false, "note": "..."},
   {"fn": "agreeing", "used": false, "note": "..."},
   {"fn": "disagreeing", "used": false, "note": "..."},
   {"fn": "requesting", "used": false, "note": "..."},
   {"fn": "handling_objections", "used": false, "note": "..."},
   {"fn": "summarizing", "used": false, "note": "..."},
   {"fn": "closing", "used": false, "note": "..."}
 ],
 "advice": "one short English tip for next time"
}

Exactly one entry per function, in that order. For each: "used" is true only if the learner actually performed it in English. When used is true, give "quote" (their exact words, under 60 chars). When false, give "note" (what they missed). Be honest and specific."""

SCENE_HINTS: dict[str, str] = {
    "work": "an everyday workplace conversation (e.g. asking a colleague for help or discussing a task)",
    "meeting": "a short meeting where the learner shares an update and asks a question",
    "client": "talking with a client about a project or a request",
    "negotiate": "negotiating a small deal or a deadline",
    "report": "reporting progress to a manager",
    "phone": "a phone call to arrange or confirm something",
    "email": "discussing an email the learner needs to write or reply to",
    "management": "a 1-on-1 with a team member about their work",
    "collab": "coordinating with a teammate on a shared task",
    "interview": "a job interview where the learner answers questions and asks one back",
    "travel": "asking for directions or help while traveling",
    "hotel": "checking in at a hotel and requesting something",
    "airport": "checking in at the airport and handling a small issue",
    "transit": "buying a ticket or asking about a route",
    "dining": "ordering food and handling a small request at a restaurant",
    "shopping": "asking about a product and its price",
    "medical": "describing symptoms at a clinic",
    "bank": "a quick errand at the bank",
    "rent": "talking with a landlord about the apartment",
    "neighbor": "a friendly chat with a neighbor about a small issue",
    "complaint": "making a polite complaint and getting it resolved",
    "emergency": "reporting a small emergency and asking for help",
    "networking": "introducing yourself at a networking event",
    "social": "a casual chat with an acquaintance",
    "g7": "a simple classroom scene from a Grade 7 English textbook",
}

GREETING_FALLBACK = ("Let's do a scene challenge — I'll play the other person and you just talk "
                     "to me in English. Ready? Here we go: Good to see you! How can I help you today?")

_FALLBACK = "Got it. Let's try that in English — what would you like to say?"


def _en(text: str) -> str:
    """英文门禁：空或含中文则返回空串。"""
    t = (text or "").strip()
    if not t or guard.has_cjk(t):
        return ""
    return t


def _scene_hint(domain: str) -> str:
    return SCENE_HINTS.get(domain or "work", SCENE_HINTS["work"])


def _infer_actions(reply: str) -> dict[str, str]:
    t = (reply or "").lower()
    if "?" in reply:
        return {"mood": "curious", "gesture": "lean_in"}
    if "!" in reply or any(w in t for w in ("great", "awesome", "nice", "perfect", "good job")):
        return {"mood": "encouraging", "gesture": "thumbs_up"}
    return {"mood": "warm", "gesture": "nod"}


async def start(llm: LLMClient | None, domain: str) -> dict[str, Any]:
    hint = _scene_hint(domain)
    if llm is None:
        return {"greeting": GREETING_FALLBACK, "scene": hint, "mood": "warm",
                "gesture": "wave", "english_only": True}
    msgs = [
        {"role": "system", "content": OPEN_SYSTEM},
        {"role": "user", "content": f"Scene context: {hint}. Start the scene now."},
    ]
    try:
        text = await llm.chat(msgs, temperature=0.9, max_tokens=140)
    except Exception:
        text = ""
    greeting = _en(text) or GREETING_FALLBACK
    return {"greeting": greeting, "scene": hint, "mood": "curious",
            "gesture": "open_palm", "english_only": True}


async def stream_turn(llm: LLMClient | None, domain: str, user_text: str,
                      history: list[dict] | None = None):
    """SSE：流式输出 Manbo 的英文回复（English-only 场景对话）。"""
    text = guard.strip_non_english(user_text)[:800]
    if not text:
        yield {"type": "done", "reply": guard.EMPTY_REPLY, "mood": "curious",
               "gesture": "nod", "english_only": True}
        return
    if llm is None:
        yield {"type": "done", "reply": _FALLBACK, "mood": "warm",
               "gesture": "nod", "english_only": True}
        return

    msgs: list[dict] = [
        {"role": "system", "content": SYSTEM},
        {"role": "system", "content": f"Scene context (stay in character, do not repeat this text): {_scene_hint(domain)}"},
    ]
    for m in (history or [])[-12:]:
        role = m.get("role")
        t = guard.strip_non_english(str(m.get("text") or ""))
        if role in ("user", "assistant") and t:
            msgs.append({"role": role, "content": t[:400]})
    msgs.append({"role": "user", "content": text})

    try:
        full = ""
        async for chunk in llm.stream_chat(msgs, temperature=0.8, max_tokens=160):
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


def _local_review(hist: list[dict]) -> dict[str, Any]:
    user_turns = sum(1 for m in hist if m.get("role") == "user")
    structure = [{"fn": fn, "used": False, "quote": "", "note": ""} for fn in STRUCTURE_FNS]
    if user_turns:
        structure[0]["used"] = True
    return {
        "summary": f"You had a {user_turns}-turn conversation in English.",
        "advice": "Try to use more of the conversation structure next time.",
        "structure": structure,
        "saved": False,
        "english_only": True,
    }


async def end(llm: LLMClient | None, domain: str, history: list[dict] | None = None) -> dict[str, Any]:
    """沟通结构复盘：逐项判定 10 个沟通功能是否用到。"""
    hist = [
        {"role": m.get("role"), "text": guard.strip_non_english(str(m.get("text") or ""))}
        for m in (history or [])[-20:]
        if m.get("role") in ("user", "assistant")
    ]
    hist = [m for m in hist if m.get("text")]
    if llm is None or not any(m["role"] == "user" for m in hist):
        return _local_review(hist)

    transcript = "\n".join(
        f"{'Learner' if m['role'] == 'user' else 'Manbo'}: {m['text']}" for m in hist
    )
    msgs = [
        {"role": "system", "content": REVIEW_SYSTEM},
        {"role": "user", "content": f"Scene domain: {_scene_hint(domain)}\n\nConversation:\n{transcript}"},
    ]
    try:
        raw = await llm.chat(msgs, temperature=0.4, max_tokens=700)
    except Exception:
        return _local_review(hist)

    data = prompts.parse_json_reply(raw)
    if not data:
        return _local_review(hist)

    by_fn = {str(s.get("fn") or ""): s for s in (data.get("structure") or []) if isinstance(s, dict)}
    structure: list[dict[str, Any]] = []
    for fn in STRUCTURE_FNS:
        entry = by_fn.get(fn) or {}
        used = bool(entry.get("used"))
        structure.append({
            "fn": fn,
            "used": used,
            "quote": _en(str(entry.get("quote") or "")) if used else "",
            "note": _en(str(entry.get("note") or "")) if not used else "",
        })
    return {
        "summary": _en(str(data.get("summary") or "")),
        "advice": _en(str(data.get("advice") or "")),
        "structure": structure,
        "saved": False,
        "english_only": True,
    }
