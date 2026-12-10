"""单词讲义稿：可降级 + spoken 派生 + IPA 兜底。"""
import asyncio
import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from app.vocab import ai as vocab_ai


@pytest.fixture(autouse=True)
def _clear_cache():
    vocab_ai._CACHE.clear()
    yield
    vocab_ai._CACHE.clear()


def run(coro):
    return asyncio.run(coro)


ENTRY = {"word": "abandon", "ipa": "/əˈbændən/", "pos": "v.", "zh": "放弃",
         "example": "They abandoned the ship.", "example_zh": "他们弃船。",
         "breakdown": "a- + bandon", "image": "雨夜空舞台"}


class FakeLLM:
    def __init__(self, text):
        self.text = text
        self.calls = 0

    async def chat(self, messages, temperature=None, max_tokens=None):
        self.calls += 1
        return self.text


def test_lecture_none_without_llm():
    assert run(vocab_ai.lecture(None, ENTRY)) is None


def test_lecture_generates_lines_and_spoken():
    fake = FakeLLM('{"lines": ['
                   '{"en": "Let\'s sound it out: a-ban-don.", "zh": "先读音：a-ban-don。"},'
                   '{"en": "The a in ban sounds like the a in cat.", "zh": "ban 里的 a 像 cat 里的 a。"}]}')
    out = run(vocab_ai.lecture(fake, ENTRY))
    assert out is not None
    assert len(out["lines"]) == 2
    assert out["lines"][0]["zh"] == "先读音：a-ban-don。"
    assert out["spoken"] == ("Let's sound it out: a-ban-don. "
                             "The a in ban sounds like the a in cat.")


def test_lecture_strips_ipa_from_en():
    fake = FakeLLM('{"lines": [{"en": "Say /əˈbændən/ clearly.", "zh": "读清楚。"}]}')
    out = run(vocab_ai.lecture(fake, ENTRY))
    assert out is not None
    assert "/ə" not in out["lines"][0]["en"]
    assert "/ə" not in out["spoken"]


def test_lecture_rejects_invalid():
    assert run(vocab_ai.lecture(FakeLLM("not json"), ENTRY)) is None
    assert run(vocab_ai.lecture(FakeLLM('{"lines": []}'), ENTRY)) is None
    assert run(vocab_ai.lecture(FakeLLM('{"lines": [{"en": "hi"}]}'), ENTRY)) is None  # 缺 zh
