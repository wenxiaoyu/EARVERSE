"""每日新词 40% 混入：配比、无 LLM 降级、新词过滤、generate_items 混入。"""
import sys
import pathlib
import asyncio
import json

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from app.generation import service as gen


def run(coro):
    return asyncio.run(coro)


class FakeLLM:
    """按 prompt 角色区分：新词库扩展官 → novel；否则 → review。"""
    def __init__(self, review, novel):
        self.review = review
        self.novel = novel

    async def chat(self, messages, **kwargs):
        sys_text = str(messages[0].get("content", ""))
        if "新词库扩展官" in sys_text:
            return json.dumps({"items": self.novel})
        return json.dumps({"items": self.review})


# ---------------------------------------------------------------- 配比

def test_split_review_new_ratio():
    assert gen.split_review_new(10) == (6, 4)
    assert gen.split_review_new(5) == (3, 2)
    assert gen.split_review_new(1) == (0, 1)
    assert gen.split_review_new(0) == (0, 0)


# ---------------------------------------------------------------- 无 LLM 降级

def test_generate_novel_words_without_llm_is_empty():
    words = run(gen.generate_novel_words(None, "work", 2, 3, {}, set(), set()))
    assert words == []


# ---------------------------------------------------------------- 新词过滤

def test_filter_novel_drops_variants_avoid_mastered_dupes():
    vocab = {"on track": {"state": "deaf"}, "hand": {"state": "recognized"}}
    avoid = {"deadline"}
    mastered = {"agenda"}
    items = [
        {"w": "stay on track"},   # 撞 vocab 变体 on track → drop
        {"w": "handoff"},         # 不撞 hand（词边界）→ keep
        {"w": "deadline"},        # 撞 avoid → drop
        {"w": "agenda"},          # 撞 mastered → drop
        {"w": "handoff"},         # 重复 → drop
        {"w": "follow-up"},       # keep
    ]
    out = gen._filter_novel(items, vocab, avoid, mastered, 10)
    words = [it["w"] for it in out]
    assert words == ["handoff", "follow-up"]


# ---------------------------------------------------------------- 混入

def test_generate_items_mixes_new_words():
    llm = FakeLLM(
        review=[{"w": "on track", "zh": "走上正轨", "difficulty": 2}],
        novel=[{"w": "circle back", "zh": "回头再议", "difficulty": 2}],
    )
    excerpt = {
        "target_difficulty": 2,
        "today_goal": {"words": ["on track"]},
        "avoid_words": [],
        "mastered_words": [],
        "vocab": {"on track": {"state": "deaf"}},
    }
    items = run(gen.generate_items(llm, "work", excerpt, "cards", 2))
    assert len(items) == 2
    new = [it for it in items if it.get("is_new")]
    assert len(new) == 1
    assert new[0]["w"] == "circle back"
    assert new[0]["tag"] == "新词"
