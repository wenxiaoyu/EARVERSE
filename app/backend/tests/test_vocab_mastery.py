"""词汇掌握度闭环：词块归一化、状态机、毕业、出题去重、难度平滑。

回归背景（用真实画像复现）：`on track` 被首次测评判为 deaf，
之后 4 天里用户答对 27/31 次，系统从未回写掌握度，于是天天推同一个词。
"""
import sys
import pathlib

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from app import models
from app.generation import service as gen


# ---------------------------------------------------------------- 词块归一化

def test_match_vocab_key_maps_sentence_to_phrase():
    vocab = {"on track": {"state": "deaf"}, "sort of": {}, "as soon as possible": {}}
    # 11-19 / 11-20 真实出现过的卡片文本
    assert models.match_vocab_key(vocab, "on track") == "on track"
    assert models.match_vocab_key(vocab, "keep it on track") == "on track"
    assert models.match_vocab_key(vocab, "Are we on track?") == "on track"
    assert models.match_vocab_key(vocab, "We're not on track to hit the deadline.") == "on track"
    assert models.match_vocab_key(vocab, "sort of") == "sort of"
    # 不相关的整句不该乱认
    assert models.match_vocab_key(vocab, "I'm afraid we've hit a snag.") is None


def test_normalize_vocab_key():
    assert models.normalize_vocab_key("  On   Track. ") == "on track"
    assert models.normalize_vocab_key("It's") == "it's"


# ---------------------------------------------------------------- 练习状态机

def test_two_correct_promotes_to_automatic():
    profile = models.empty_profile()
    models.ensure_domain(profile, "work")["vocab"]["on track"] = {
        "state": models.VOCAB_DEAF, "seen_known": True, "heard": False}
    models.observe_vocab_practice(profile, "work", "on track", True, reaction_ms=800)
    entry = models.ensure_domain(profile, "work")["vocab"]["on track"]
    assert entry["state"] == models.VOCAB_RECOGNIZED  # 有证据了，不再是哑巴词
    models.observe_vocab_practice(profile, "work", "keep it on track", True, reaction_ms=900)
    assert entry["state"] == models.VOCAB_AUTOMATIC
    assert entry["hits"] == 2 and entry["streak"] == 2


def test_slow_answer_does_not_promote_to_automatic():
    profile = models.empty_profile()
    models.ensure_domain(profile, "work")["vocab"]["budget"] = {"state": models.VOCAB_RECOGNIZED}
    for _ in range(3):
        models.observe_vocab_practice(profile, "work", "budget", True, reaction_ms=5000)
    entry = models.ensure_domain(profile, "work")["vocab"]["budget"]
    assert entry["state"] == models.VOCAB_RECOGNIZED


def test_wrong_answer_demotes_only_one_level():
    profile = models.empty_profile()
    entry = models.ensure_domain(profile, "work")["vocab"]["agenda"] = {
        "state": models.VOCAB_AUTOMATIC, "hits": 5}
    models.observe_vocab_practice(profile, "work", "agenda", False)
    assert entry["state"] == models.VOCAB_RECOGNIZED  # 不许一巴掌打回 deaf
    assert entry["misses"] == 1 and entry["streak"] == 0


def test_long_sentence_without_match_is_not_recorded():
    profile = models.empty_profile()
    vocab = models.ensure_domain(profile, "work")["vocab"]
    assert models.observe_vocab_practice(
        profile, "work", "I'm afraid we've hit a snag.", True) is None
    assert vocab == {}


def test_new_short_phrase_creates_entry():
    profile = models.empty_profile()
    models.observe_vocab_practice(profile, "work", "hit a snag", True)
    assert "hit a snag" in models.ensure_domain(profile, "work")["vocab"]


# ---------------------------------------------------------------- 掌握毕业

def test_mastered_by_ratio():
    assert models.is_vocab_mastered({"state": models.VOCAB_RECOGNIZED, "hits": 27, "misses": 1})
    assert not models.is_vocab_mastered({"state": models.VOCAB_RECOGNIZED, "hits": 1, "misses": 0})
    assert not models.is_vocab_mastered({"state": models.VOCAB_DEAF, "hits": 1, "misses": 2})
    assert models.is_vocab_mastered({"state": models.VOCAB_AUTOMATIC})


def test_mastered_words_leaves_due_pool():
    d = {"vocab": {
        "on track": {"state": "recognized", "hits": 27, "misses": 1},
        "budget": {"state": "deaf"},
    }}
    assert models.mastered_words(d) == ["on track"]
    assert models.due_words(d) == ["budget"]


# ---------------------------------------------------------------- 到期词

def test_due_words_priority_and_exclude():
    d = {"vocab": {
        "a-recognized": {"state": "recognized", "last_at": "2026-11-01T00:00:00Z"},
        "b-deaf": {"state": "deaf", "last_at": "2026-11-20T00:00:00Z"},
        "c-unknown": {"state": "unknown", "last_at": "2026-11-10T00:00:00Z"},
        "d-recent": {"state": "deaf", "last_at": "2026-11-21T00:00:00Z"},
    }}
    assert models.due_words(d, exclude={"d-recent"}) == ["b-deaf", "c-unknown", "a-recognized"]
    assert models.due_words(d, limit=1) == ["b-deaf"]


# ---------------------------------------------------------------- 历史回灌

def _real_like_profile() -> dict:
    """复刻真实画像的关键形状：on track 被判 deaf + 4 天练习记录。"""
    profile = models.empty_profile()
    d = models.ensure_domain(profile, "work")
    d["vocab"]["on track"] = {"state": "deaf", "seen_known": True, "heard": False,
                              "last_at": "2026-11-19T03:15:29Z", "source": "ai"}
    d["daily"] = {
        "2026-11-19": {"listening": {
            "1-c1": {"key": "1-c1", "correct": True, "text": "on track",
                     "difficulty": 2, "at": "2026-11-19T04:00:00Z"},
            "1-c2": {"key": "1-c2", "correct": True, "text": "keep it on track",
                     "difficulty": 2, "at": "2026-11-19T04:05:00Z"},
            "1-c3": {"key": "1-c3", "correct": True, "text": "Are we on track?",
                     "difficulty": 2, "at": "2026-11-19T04:10:00Z"},
        }},
        "2026-11-21": {"listening": {
            "2-c1": {"key": "2-c1", "correct": True, "text": "on track",
                     "difficulty": 2, "at": "2026-11-21T04:00:00Z"},
        }},
        "2026-11-22": {"listening": {
            "3-c1": {"key": "3-c1", "correct": False,
                     "text": "We're not on track to hit the deadline.",
                     "difficulty": 3, "at": "2026-11-22T04:00:00Z"},
        }},
    }
    return profile


def test_migration_credits_history_and_graduates_on_track():
    profile = _real_like_profile()
    assert models.migrate_vocab_evidence(profile) is True
    entry = models.ensure_domain(profile, "work")["vocab"]["on track"]
    assert entry["hits"] == 4 and entry["misses"] == 1
    assert models.is_vocab_mastered(entry)
    d = models.ensure_domain(profile, "work")
    assert "on track" not in models.deaf_words(d)
    assert "on track" not in models.due_words(d)


def test_migration_is_idempotent():
    profile = _real_like_profile()
    models.migrate_vocab_evidence(profile)
    hits = models.ensure_domain(profile, "work")["vocab"]["on track"]["hits"]
    assert models.migrate_vocab_evidence(profile) is False
    assert models.ensure_domain(profile, "work")["vocab"]["on track"]["hits"] == hits


# ---------------------------------------------------------------- 出题去重

def test_recent_items_window():
    profile = models.empty_profile()
    models.record_shown_items(profile, "work", [{"w": "On Track"}, {"w": "budget"}])
    keys = models.recent_item_keys(profile, "work")
    assert keys == {"on track", "budget"}
    # 窗口外的不算
    d = models.ensure_domain(profile, "work")
    d["recent_items"] = [{"key": "agenda", "at": "2020-01-01T00:00:00Z"}]
    assert models.recent_item_keys(profile, "work") == set()


def test_filter_items_drops_mastered_and_recent_then_tops_up():
    items = [{"w": "on track"}, {"w": "stay on track"}, {"w": "budget"}, {"w": "agenda"}]
    fallback = [{"w": "deadline"}, {"w": "feedback"}, {"w": "on track"}]
    kept = gen.filter_items(items, avoid={"agenda"}, mastered={"on track"},
                            fallback=fallback, count=3)
    words = [i["w"] for i in kept]
    assert words == ["budget", "deadline", "feedback"]


def test_seed_items_changes_with_day_and_pushes_avoid_last():
    a = [x["w"] for x in gen.seed_items("cards", 6, difficulty=1, domain="work", day="2026-11-22")]
    b = [x["w"] for x in gen.seed_items("cards", 6, difficulty=1, domain="work", day="2026-11-23")]
    assert a != b
    avoid = {models.normalize_vocab_key(a[0])}
    c = [x["w"] for x in gen.seed_items("cards", 6, difficulty=1, domain="work", day="2026-11-22",
                                        avoid=avoid)]
    assert models.normalize_vocab_key(a[0]) not in {models.normalize_vocab_key(x) for x in c[:5]}


# ---------------------------------------------------------------- 难度平滑

def test_difficulty_does_not_crash_on_single_bad_day():
    """真实历史：0.688 / 0.812 / 0.125 —— 不该因为最后一天崩就砸到 1 档。"""
    hist = [{"date": "2026-11-20", "accuracy": 0.688, "total": 32},
            {"date": "2026-11-21", "accuracy": 0.812, "total": 16},
            {"date": "2026-11-22", "accuracy": 0.125, "total": 8}]
    assert models._smoothed_difficulty(hist, current=2) == 2
    # 首次建立校准（无 current）时也不会被单日带偏
    assert models._smoothed_difficulty(hist, current=None) == 2


def test_difficulty_switches_after_two_consistent_days():
    hist = [{"date": "2026-11-21", "accuracy": 0.9, "total": 10},
            {"date": "2026-11-22", "accuracy": 0.91, "total": 10}]
    assert models._smoothed_difficulty(hist, current=2) == 3
    low = [{"date": "2026-11-21", "accuracy": 0.3, "total": 10},
           {"date": "2026-11-22", "accuracy": 0.32, "total": 10}]
    assert models._smoothed_difficulty(low, current=2) == 1
    # 只是一天好一天差：保持
    mixed = [{"date": "2026-11-21", "accuracy": 0.9, "total": 10},
             {"date": "2026-11-22", "accuracy": 0.2, "total": 10}]
    assert models._smoothed_difficulty(mixed, current=2) == 2


def test_record_accuracy_writes_calibration_and_history():
    profile = models.empty_profile()
    models.record_accuracy(profile, "work", 0.9, total=8)
    models.record_accuracy(profile, "work", 0.9, total=8)   # 同日覆盖
    d = models.ensure_domain(profile, "work")
    assert len(d["accuracy_history"]) == 1
    assert d["calibration"]["last_accuracy"] == 0.9
    assert d["calibration"]["difficulty"] in (1, 2, 3)


def test_target_difficulty_prefers_calibration():
    profile = models.empty_profile()
    d = models.ensure_domain(profile, "work")
    d["calibration"] = {"difficulty": 3, "last_accuracy": 0.1}
    assert gen.target_difficulty(profile, "work") == 3
    d["calibration"] = {}
    d["vocab"] = {"x": {"state": "deaf"}}
    assert gen.target_difficulty(profile, "work") == 1


# ---------------------------------------------------------------- 端到端：LLM 死磕同一个词

class _StubLLM:
    """模拟真实故障：LLM 围绕 on track 出了 6 个变体。"""

    def __init__(self, words):
        import json
        self._reply = json.dumps({"items": [{"w": w, "zh": "x", "difficulty": 2} for w in words]},
                                 ensure_ascii=False)

    async def chat(self, messages, **kwargs):
        return self._reply


@pytest.mark.anyio
async def test_generate_items_drops_on_track_variants_when_mastered():
    profile = _real_like_profile()
    models.migrate_vocab_evidence(profile)
    d = models.ensure_domain(profile, "work")
    excerpt = {
        "target_difficulty": 2,
        "today_goal": {"words": ["on track"]},
        "avoid_words": sorted(models.recent_item_keys(profile, "work")),
        "mastered_words": models.mastered_words(d),
    }
    llm = _StubLLM(["on track", "stay on track", "back on track",
                    "keep it on track", "Are we on track?", "we're still on track"])
    items = await gen.generate_items(llm, "work", excerpt, "cards", 4)
    assert items, "不能因为过滤把题目清空"
    assert not [i for i in items if "on track" in i["w"].lower()]


def test_single_miss_does_not_label_new_word_as_deaf():
    profile = models.empty_profile()
    models.observe_vocab_practice(profile, "work", "a lot of", True)
    models.observe_vocab_practice(profile, "work", "a lot of", False)
    entry = models.ensure_domain(profile, "work")["vocab"]["a lot of"]
    assert entry["state"] == models.VOCAB_RECOGNIZED   # 1 对 1 错：不贴哑巴词标签
    models.observe_vocab_practice(profile, "work", "a lot of", False)
    assert entry["state"] == models.VOCAB_DEAF          # 1 对 2 错：确实是哑巴词


# ---------------------------------------------------------------- 过期目标自愈

def test_stale_goal_is_recomputed_when_its_words_are_mastered():
    from app.main import _goal_for_today

    profile = _real_like_profile()
    d = models.ensure_domain(profile, "work")
    profile["assessments"] = {"work": {"confirmed": True}}
    d["goal"] = {"text": "先精听 on track 十遍", "words": ["on track"], "kind": "recap",
                 "for_date": models.local_date(0)}
    # 掌握前：目标保持不变
    assert _goal_for_today(profile, "work")["words"] == ["on track"]

    models.migrate_vocab_evidence(profile)          # on track 变为已掌握
    goal = _goal_for_today(profile, "work")
    assert "on track" not in (goal.get("words") or [])
    assert goal.get("source") == "rules"             # 过期目标被重算，不再是 recap 文案
