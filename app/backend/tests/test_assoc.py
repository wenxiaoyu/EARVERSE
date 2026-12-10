"""联想词库：盒子 SRS + 生成归一化 + 词规范化。"""
import asyncio
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from app.assoc import ai as assoc_ai
from app.assoc import service as assoc
from app.assoc import srs


def run(coro):
    return asyncio.run(coro)


# ---------------------------------------------------------------- srs 盒子

def test_empty_state():
    st = srs.empty_state()
    assert st["box"] == 0 and st["seen"] == 0
    assert srs.is_new(st) and srs.is_due(st) and not srs.is_known(st)


def test_box_transitions():
    st = srs.empty_state()
    # 秒答 → 盒 2
    st = srs.apply_rating(st, 4)
    assert st["box"] == 2 and st["correct"] == 1 and st["seen"] == 1
    # 记得 → 盒 3
    st = srs.apply_rating(st, 3)
    assert st["box"] == 3
    # 忘了 → 回盒 1
    st = srs.apply_rating(st, 1)
    assert st["box"] == 1 and st["correct"] == 2
    # 模糊 → 保持盒 1
    st = srs.apply_rating(st, 2)
    assert st["box"] == 1


def test_box_caps_at_five():
    st = srs.empty_state()
    for _ in range(10):
        st = srs.apply_rating(st, 4)
    assert st["box"] == 5
    assert srs.is_known(st)


def test_next_due_label():
    assert srs.next_due_label(None) == "还没开始自测"
    st = srs.apply_rating(srs.empty_state(), 4)
    assert "第 2 盒" in srs.next_due_label(st)


# ---------------------------------------------------------------- ai 归一化

def test_normalize_minimal():
    raw = {
        "word": "abandon", "core": "放弃", "pos": "v.", "ipa": "/əˈbændən/",
        "hook": "a+band+on", "scene": "舞台", "tags": ["六级"],
        "same": [{"word": "give up", "zh": "放弃", "pos": "phr.",
                  "ex": "She gave up.", "ex_zh": "她放弃了。", "nuance": "口语"}],
        "near": [],
        "roots": [], "confusables": [],
    }
    out = assoc_ai.normalize(raw)
    assert out is not None
    assert out["word"] == "abandon"
    assert len(out["same"]) == 1
    assert out["same"][0]["nuance"] == "口语"


def test_normalize_rejects_incomplete():
    assert assoc_ai.normalize(None) is None
    assert assoc_ai.normalize({"word": "x"}) is None           # 缺 core
    assert assoc_ai.normalize({"word": "x", "core": "y"}) is None  # same/near 全空
    assert assoc_ai.normalize({"core": "y", "same": [{"word": "a", "zh": "b"}]}) is None  # 缺主词


def test_normalize_drops_bad_items():
    raw = {
        "word": "abandon", "core": "放弃",
        "same": [{"word": "give up", "zh": "放弃"}, {"word": "", "zh": "x"}],
        "near": [{"word": "desert", "zh": "背弃", "diff": "只用于人"}],
    }
    out = assoc_ai.normalize(raw)
    assert out is not None
    assert len(out["same"]) == 1
    assert len(out["near"]) == 1
    assert out["near"][0]["diff"] == "只用于人"


def test_assoc_entry_none_without_llm():
    assert run(assoc_ai.assoc_entry(None, "abandon")) is None


# ---------------------------------------------------------------- service 词规范

def test_valid_word():
    assert assoc.valid_word("abandon")
    assert assoc.valid_word(" give up ")
    assert assoc.normalize_word("  Abandon  ") == "abandon"
    assert not assoc.valid_word("")
    assert not assoc.valid_word("放弃")
    assert not assoc.valid_word("123")
    assert not assoc.valid_word("abandon 词")
