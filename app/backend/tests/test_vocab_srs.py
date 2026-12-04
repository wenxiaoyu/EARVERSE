"""SM-2 简化间隔重复算法单测：四档自评边界、掌握判定、到期队列。"""
import sys
import pathlib

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from app.vocab import srs


def test_empty_entry_defaults():
    e = srs.empty_entry("2026-11-30T00:00:00Z")
    assert e["interval"] == 0
    assert e["ease"] == 2.5
    assert e["reps"] == 0
    assert e["lapses"] == 0
    assert e["state"] == srs.WORD_STATE_NEW


def test_good_first_review_sets_interval_1():
    e = srs.empty_entry()
    srs.apply_rating(e, "good", "2026-11-30T00:00:00Z")
    assert e["interval"] == 1
    assert e["reps"] == 1


def test_easy_first_review_sets_interval_3():
    e = srs.empty_entry()
    srs.apply_rating(e, "easy", "2026-11-30T00:00:00Z")
    assert e["interval"] == 3
    assert e["reps"] == 1


def test_again_resets_interval_and_reps():
    e = srs.empty_entry()
    e.update({"interval": 10, "reps": 5, "ease": 2.5, "lapses": 0})
    srs.apply_rating(e, "again")
    assert e["interval"] == 1
    assert e["reps"] == 0
    assert e["lapses"] == 1


def test_ease_floor_clamped_at_1_3():
    e = srs.empty_entry()
    e["ease"] = 1.35
    srs.apply_rating(e, "again")
    assert e["ease"] == 1.3


def test_ease_ceiling_clamped_at_2_8():
    e = srs.empty_entry()
    e["ease"] = 2.75
    srs.apply_rating(e, "easy")
    assert e["ease"] == 2.8


def test_interval_capped_at_90():
    e = srs.empty_entry()
    e.update({"interval": 88, "ease": 2.8, "reps": 10})
    srs.apply_rating(e, "easy")
    assert e["interval"] == 90


def test_hard_increases_interval_slowly():
    e = srs.empty_entry()
    srs.apply_rating(e, "good")   # interval=1
    srs.apply_rating(e, "hard")   # interval = round(1*1.2)=1
    assert e["interval"] == 1
    assert e["reps"] == 2


def test_is_mastered_threshold():
    e = srs.empty_entry()
    e["reps"] = 6
    e["interval"] = 30
    assert srs.is_mastered(e)
    e["reps"] = 5
    assert not srs.is_mastered(e)
    e["reps"] = 6
    e["interval"] = 29
    assert not srs.is_mastered(e)


def test_mastered_state_after_enough_reps():
    e = srs.empty_entry()
    e["interval"] = 30
    e["reps"] = 5
    srs.apply_rating(e, "good")
    assert e["state"] == srs.WORD_STATE_MASTERED


def test_due_words_filters_and_sorts():
    now = "2026-11-30T00:00:00Z"
    entries = {
        "a": {"state": "learning", "due_at": "2026-11-29T00:00:00Z", "lapses": 0},
        "b": {"state": "reviewing", "due_at": "2026-11-28T00:00:00Z", "lapses": 1},
        "c": {"state": "reviewing", "due_at": "2026-12-01T00:00:00Z", "lapses": 0},   # 未到期
        "d": {"state": "mastered", "due_at": "2026-11-20T00:00:00Z", "lapses": 0},     # 已掌握
    }
    due = srs.due_words(entries, now)
    assert due == ["b", "a"]   # b 更早到期排前；c 未到期、d 已掌握均被排除


def test_next_due_in_days():
    e = {"due_at": "2026-11-30T00:00:00Z"}
    assert srs.next_due_in_days(e, "2026-11-29T00:00:00Z") == 1
    assert srs.next_due_in_days(e, "2026-11-30T12:00:00Z") == 0
