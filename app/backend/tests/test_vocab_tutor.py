"""单词导师 Manbo：可降级 + prompt 组装 + English-only。"""
import asyncio
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from app.vocab import tutor


def run(coro):
    return asyncio.run(coro)


ENTRY = {"word": "understand", "ipa": "/ˌʌndəˈstænd/", "zh": "理解",
         "pos": "v.", "example": "I understand your concern.",
         "example_zh": "我理解你的顾虑。", "scene": "general",
         "breakdown": "under- + stand"}


def test_reply_out_english_only():
    out = tutor._reply_out("Yes! Stress the second syllable, like in ban.")
    # English-only：spoken == reply（都英文）
    assert out["reply"] == out["spoken"]
    assert out["mood"] in tutor._MOODS
    assert out["gesture"] in tutor._GESTURES


def test_reply_out_strips_stray_chinese():
    out = tutor._reply_out("I understand your concern 完全.")
    assert "understand" in out["spoken"]
    assert "完全" not in out["spoken"]


def test_system_prompt_is_english_only():
    assert "只输出英文" in tutor.SYSTEM
    assert "只用英语回答" in tutor.SYSTEM


def test_messages_include_word_context_and_opening():
    ph = {"syllables": "un-der-stand", "stress": "重音在 der",
          "parts": [{"part": "un", "sound": "/ʌn/", "hint": "u 发 /ʌ/"}]}
    msgs = tutor._messages(ENTRY, ph, None, None, opening=True)
    assert msgs[0]["role"] == "system"
    assert "单词导师" in msgs[0]["content"]
    # 单词上下文注入
    assert "understand" in msgs[1]["content"]
    assert "发音拆解" in msgs[1]["content"]
    # 开场指令（英文）
    assert "English" in msgs[2]["content"]
    assert "introduce" in msgs[2]["content"]


def test_messages_turn_appends_history_and_text():
    history = [{"role": "assistant", "text": "先说发音…"}, {"role": "user", "text": "和 believe 有什么区别？"}]
    msgs = tutor._messages(ENTRY, None, history, "再举个例句")
    assert msgs[-1] == {"role": "user", "content": "再举个例句"}
    assert msgs[-2]["role"] == "user"
    assert msgs[-3]["role"] == "assistant"


def test_start_none_without_llm():
    assert run(tutor.start(None, ENTRY)) is None


def test_turn_empty_without_llm():
    out = run(tutor.turn(None, ENTRY, [], "hello"))
    assert out["reply"] == ""
    assert out["spoken"] == ""


def test_stream_turn_done_without_llm():
    async def collect():
        evs = []
        async for ev in tutor.stream_turn(None, ENTRY, [], "hello"):
            evs.append(ev)
        return evs
    evs = run(collect())
    assert evs[-1]["type"] == "done"
    assert evs[-1]["reply"] == ""
