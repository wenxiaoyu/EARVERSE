"""单词记忆业务编排（task 3.1）。

把 SRS 算法、画像 words 域、词库索引组装成 API 层可直接调用的函数。
"""
from __future__ import annotations

from typing import Any

from .. import models, seeddata
from . import srs


def _detail(word: str) -> dict[str, Any] | None:
    return seeddata.word_index().get(str(word).strip().lower())


def plan(profile: dict[str, Any]) -> dict[str, Any]:
    """当日计划：到期复习优先，再补足每日新词配额。"""
    due = models.words_due(profile)
    w = models.ensure_words(profile)
    daily_new = int(w.get("daily_new_count") or 20)
    today = w.get("today") or {}
    new_quota = max(0, daily_new - len(today.get("new_learned") or []))
    new_words = models.next_new_words(profile, seeddata.word_list_ordered(), new_quota)

    review_items = [d for d in (word_detail(x) for x in due) if d]
    new_items = [d for d in (word_detail(x) for x in new_words) if d]
    return {"review": review_items, "new_words": new_items,
            "daily_new_count": daily_new}


def review(profile: dict[str, Any], word: str, rating: str) -> dict[str, Any]:
    """提交一次自评，更新 SRS。"""
    if rating not in srs.RATINGS:
        raise ValueError(f"非法评分: {rating!r}")
    w = str(word or "").strip().lower()
    if not w or w not in seeddata.word_index():
        raise ValueError(f"词库中不存在该词: {word!r}")
    entry = models.observe_word_review(profile, w, rating)
    return {"word": w, "entry": entry,
            "next_due_in_days": srs.next_due_in_days(entry)}


def roots_list() -> list[dict[str, Any]]:
    """词根库列表（含家族词数与学习进度占位）。"""
    out = []
    for r in seeddata.roots():
        out.append({
            "root": r.get("root"),
            "meaning": r.get("meaning", ""),
            "examples": r.get("examples", ""),
            "family": r.get("family") or [],
            "count": len(r.get("family") or []),
        })
    out.sort(key=lambda x: -x["count"])
    return out


def root_detail(root: str) -> dict[str, Any] | None:
    """单个词根家族详情（含家族词完整详情）。"""
    r = seeddata.roots_index().get(str(root).strip().lower())
    if not r:
        return None
    fam = [d for d in (_detail(x) for x in (r.get("family") or [])) if d]
    fam.sort(key=lambda x: int(x.get("freq") or 999999))
    return {"root": r.get("root"), "meaning": r.get("meaning", ""),
            "examples": r.get("examples", ""), "family": fam, "count": len(fam)}


def stats(profile: dict[str, Any]) -> dict[str, Any]:
    """学习进度统计（含词根家族进度）。"""
    base = models.words_stats(profile)
    entries = models.ensure_words(profile)["entries"]
    roots_progress = []
    for r in seeddata.roots():
        fam = r.get("family") or []
        learned = sum(1 for w in fam if w in entries)
        roots_progress.append({
            "root": r.get("root"), "meaning": r.get("meaning", ""),
            "learned": learned, "total": len(fam),
        })
    roots_progress.sort(key=lambda x: -x["total"])
    base["total"] = len(seeddata.word_index())
    base["roots_progress"] = roots_progress
    return base


def word_detail(word: str) -> dict[str, Any] | None:
    d = _detail(word)
    if d:
        svg = seeddata.svg_index().get(str(word).strip().lower())
        if svg:
            d = {**d, "svg": svg}
    return d


def words_list(profile: dict[str, Any], status: str = "all") -> list[dict[str, Any]]:
    """词汇列表：遍历整个词库，每词带状态（unlearned / reviewing / mastered）。

    status 筛选：all / unlearned / reviewing / mastered。
    掌握判定 = SRS reps≥6 且 interval≥30（srs.is_mastered）。
    """
    w = models.ensure_words(profile)
    entries = w["entries"]
    idx = seeddata.word_index()
    out: list[dict[str, Any]] = []
    for word, detail in idx.items():
        entry = entries.get(word)
        if isinstance(entry, dict):
            mastered = srs.is_mastered(entry)
            st = "mastered" if mastered else "reviewing"
            reps = int(entry.get("reps") or 0)
            interval = int(entry.get("interval") or 0)
            due_at = str(entry.get("due_at") or "")
        else:
            mastered = False
            st = "unlearned"
            reps = 0
            interval = 0
            due_at = ""
        if status == "mastered" and st != "mastered":
            continue
        if status == "reviewing" and st != "reviewing":
            continue
        if status == "unlearned" and st != "unlearned":
            continue
        out.append({
            "word": word,
            "ipa": detail.get("ipa", ""),
            "zh": detail.get("zh", ""),
            "pos": detail.get("pos", ""),
            "scene": detail.get("scene", "general"),
            "root": detail.get("root"),
            "state": st,
            "reps": reps,
            "interval": interval,
            "mastered": mastered,
            "due_at": due_at,
        })
    out.sort(key=lambda x: x["word"].lower())
    return out
