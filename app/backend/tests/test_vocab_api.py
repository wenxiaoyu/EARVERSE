"""单词记忆 API 与画像域单测：words 域隔离、计划、复习回写、统计、词库完整性。"""
import sys
import pathlib

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from app import models
from app.vocab import service
from app import seeddata


# ---------------------------------------------------------------- words 域

def test_empty_profile_has_isolated_words_domain():
    p = models.empty_profile()
    assert "words" in p
    assert p["words"]["daily_new_count"] == 20
    assert p["words"]["entries"] == {}


def test_observe_word_review_updates_srs_and_keeps_vocab_isolated():
    p = models.empty_profile()
    # 现有听辨四态不受影响
    models.ensure_domain(p, "work")["vocab"]["hello"] = {"state": models.VOCAB_DEAF}

    models.observe_word_review(p, "hello", "good")
    entry = p["words"]["entries"]["hello"]
    assert entry["reps"] == 1
    assert entry["interval"] == 1
    # 听辨四态不变（隔离）
    assert models.ensure_domain(p, "work")["vocab"]["hello"]["state"] == models.VOCAB_DEAF


def test_observe_word_review_counts_today_new_once():
    p = models.empty_profile()
    models.observe_word_review(p, "apple", "good")
    models.observe_word_review(p, "apple", "easy")   # 同词第二次不算新词
    s = models.words_stats(p)
    assert s["today_new"] == 1
    assert s["today_reviewed"] == 1   # reviewed 去重后仍 1


def test_next_new_words_skips_learned():
    p = models.empty_profile()
    models.observe_word_review(p, "apple", "good")
    ordered = [{"word": "apple"}, {"word": "banana"}, {"word": "cherry"}]
    assert models.next_new_words(p, ordered, 10) == ["banana", "cherry"]


def test_words_stats():
    p = models.empty_profile()
    models.observe_word_review(p, "apple", "good")
    models.observe_word_review(p, "banana", "again")
    s = models.words_stats(p)
    assert s["learned"] == 2
    assert s["mastered"] == 0
    assert s["reviewing"] == 2


# ---------------------------------------------------------------- service 编排

def test_service_review_rejects_bad_rating():
    p = models.empty_profile()
    with pytest.raises(ValueError):
        service.review(p, "hello", "nope")


def test_service_plan_structure():
    p = models.empty_profile()
    if not seeddata.words():
        pytest.skip("词库未生成")
    plan = service.plan(p)
    assert "review" in plan and "new_words" in plan
    assert plan["daily_new_count"] == 20
    # 新词数不超过配额
    assert len(plan["new_words"]) <= 20


def test_service_stats_includes_roots_progress():
    p = models.empty_profile()
    if not seeddata.words():
        pytest.skip("词库未生成")
    s = service.stats(p)
    assert s["total"] == len(seeddata.word_index())
    assert "roots_progress" in s


# ---------------------------------------------------------------- 词库完整性

def test_words_seed_integrity():
    words = seeddata.words()
    if not words:
        pytest.skip("词库未生成（可运行 app/scripts/generate_vocab.py）")
    assert len(words) >= 50
    seen = set()
    for w in words:
        assert isinstance(w, dict)
        word = str(w.get("word") or "").strip().lower()
        assert word and word not in seen, f"重复或空词: {word!r}"
        seen.add(word)
        for f in ("word", "ipa", "zh", "example", "image", "etymology"):
            assert str(w.get(f) or "").strip(), f"{word} 缺字段 {f}"
        freq = int(w.get("freq") or 0)
        assert 1 <= freq <= 100000


def test_roots_index_matches_family():
    roots = seeddata.roots()
    idx = seeddata.word_index()
    if not roots:
        pytest.skip("词根库未生成")
    for r in roots:
        assert r.get("root")
        for w in r.get("family") or []:
            assert w in idx, f"家族词不在词库: {w}"
