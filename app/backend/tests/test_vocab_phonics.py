"""发音拆解（phonics）+ Manbo 双字段讲解：可降级 + 契约校验。"""
import asyncio
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from app.vocab import ai


def run(coro):
    return asyncio.run(coro)


class FakeLLM:
    """按 user 内容关键词返回不同响应：自然拼读→phonics JSON，Teach the word→英文讲解。"""

    def __init__(self):
        self.calls = []

    async def chat(self, messages, temperature=0.6, max_tokens=400):
        self.calls.append(messages)
        user = " ".join(str(m.get("content", "")) for m in messages if m.get("role") == "user")
        if "自然拼读" in user:
            return ('{"syllables": "un-der-stand", "stress": "重音在第三音节 stand",'
                    ' "parts": [{"part": "un", "sound": "/ʌn/", "hint": "元音 u 发 /ʌ/"},'
                    ' {"part": "der", "sound": "/dər/", "hint": "e 弱读 /ə/"},'
                    ' {"part": "stand", "sound": "/stænd/", "hint": "a 发 /æ/ 重读"}]}')
        if "Teach the word" in user:
            return ("This word means to know something. "
                    "Now listen to how it sounds in real life.")
        return "{}"


ENTRY = {"word": "understand", "ipa": "/ˌʌndəˈstænd/", "zh": "理解",
         "pos": "v.", "example": "I understand.", "example_zh": "我理解。",
         "scene": "general", "breakdown": "under- + stand"}


def test_phonics_none_without_llm():
    ai._CACHE.clear()
    assert run(ai.phonics(None, ENTRY)) is None


def test_phonics_parses_json():
    ai._CACHE.clear()
    data = run(ai.phonics(FakeLLM(), ENTRY))
    assert data is not None
    assert data["syllables"] == "un-der-stand"
    assert data["stress"]
    assert isinstance(data["parts"], list) and len(data["parts"]) >= 2
    assert all(p.get("part") and p.get("sound") for p in data["parts"])


def test_strip_ipa_removes_phonetic_symbols():
    assert ai._strip_ipa("the a says /æ/ like in cat") == "the a says like in cat"
    assert ai._strip_ipa("no symbols here") == "no symbols here"
    assert ai._strip_ipa("/ˌʌn/ and /dər/") == "and"


def test_manbo_none_without_llm():
    ai._CACHE.clear()
    assert run(ai.manbo_explain(None, ENTRY)) is None


def test_manbo_returns_dual_fields():
    ai._CACHE.clear()
    out = run(ai.manbo_explain(FakeLLM(), ENTRY))
    assert out is not None
    assert out["text"] and out["spoken"]
    # 纯英文：中文拆解由「发音拆解」区块承担，Manbo 不重复
    assert out["text"] == out["spoken"]
    assert "先按读音记" not in out["spoken"]


def test_manbo_cache_returns_same_dict():
    ai._CACHE.clear()
    llm = FakeLLM()
    first = run(ai.manbo_explain(llm, ENTRY))
    second = run(ai.manbo_explain(llm, ENTRY))
    assert first == second
    assert len(llm.calls) >= 2  # 首次至少 phonics + english 两次调用
    calls_after = len(llm.calls)
    run(ai.manbo_explain(llm, ENTRY))
    assert len(llm.calls) == calls_after  # 命中缓存不再调 LLM
