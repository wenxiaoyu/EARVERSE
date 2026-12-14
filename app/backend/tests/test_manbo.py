"""全局问 Manbo：English-only 门禁 + 可降级。"""
import asyncio
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from app.manbo import service as manbo


def run(coro):
    return asyncio.run(coro)


async def _collect(llm, text):
    evs = []
    async for ev in manbo.stream_turn(llm, text, []):
        evs.append(ev)
    return evs


def test_start_greeting():
    r = run(manbo.start())
    assert r["greeting"]
    assert r["english_only"] is True


def test_chinese_input_blocked():
    evs = run(_collect(None, "怎么学英语"))
    assert evs[-1]["type"] == "done"
    assert evs[-1]["english_only"] is True
    # 中文被剔除后无内容，回退空回复引导英语
    assert "English" in evs[-1]["reply"]


def test_english_fallback_without_llm():
    evs = run(_collect(None, "How do I improve my listening?"))
    assert evs[-1]["type"] == "done"
    assert evs[-1]["reply"]
    assert evs[-1]["english_only"] is True
