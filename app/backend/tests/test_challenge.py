"""场景挑战（Scene Challenge）：English-only 门禁 + 沟通结构复盘可降级。"""
import asyncio
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from app.scenarios import challenge


def run(coro):
    return asyncio.run(coro)


async def _collect(llm, text, history=None):
    evs = []
    async for ev in challenge.stream_turn(llm, "work", text, history or []):
        evs.append(ev)
    return evs


def test_start_greeting():
    r = run(challenge.start(None, "hotel"))
    assert r["greeting"]
    assert r["english_only"] is True
    assert r["scene"]


def test_chinese_input_blocked():
    evs = run(_collect(None, "怎么预订酒店"))
    assert evs[-1]["type"] == "done"
    assert evs[-1]["english_only"] is True
    assert "English" in evs[-1]["reply"]


def test_english_fallback_without_llm():
    evs = run(_collect(None, "Good evening, I have a reservation."))
    assert evs[-1]["type"] == "done"
    assert evs[-1]["reply"]
    assert evs[-1]["english_only"] is True


def test_local_review_structure():
    r = run(challenge.end(None, "hotel", [
        {"role": "assistant", "text": "Welcome! Do you have a reservation?"},
        {"role": "user", "text": "Yes, under the name Lee."},
    ]))
    assert r["english_only"] is True
    assert r["summary"]
    assert r["advice"]
    # 沟通结构复盘必须逐项覆盖 10 个功能；有用户话轮时默认判「开场」已用
    fns = [s["fn"] for s in r["structure"]]
    assert fns == challenge.STRUCTURE_FNS
    assert r["structure"][0]["used"] is True
    assert all(s["used"] is False for s in r["structure"][1:])
