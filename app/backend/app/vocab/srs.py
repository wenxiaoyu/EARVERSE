"""SM-2 简化间隔重复算法（task 2.1）。

按艾宾浩斯遗忘曲线思想：答对延长复习间隔、答错重置。
四档自评 → 更新 interval / ease / reps / lapses，判定掌握（mastered）。

纯函数 + 纯 dict，便于单测；不依赖 pydantic / DB。
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

# 状态
WORD_STATE_NEW = "new"              # 未学
WORD_STATE_LEARNING = "learning"    # 学习中（reps 少）
WORD_STATE_REVIEWING = "reviewing"  # 复习中
WORD_STATE_MASTERED = "mastered"    # 已掌握

# 常量
MAX_INTERVAL = 90          # 最长复习间隔（天）
MIN_EASE = 1.3             # ease 下限
MAX_EASE = 2.8             # ease 上限
MASTERY_MIN_REPS = 6       # 掌握所需连续成功次数
MASTERY_MIN_INTERVAL = 30  # 掌握所需最小间隔（天）

# 四档自评
RATING_AGAIN = "again"
RATING_HARD = "hard"
RATING_GOOD = "good"
RATING_EASY = "easy"
RATINGS = (RATING_AGAIN, RATING_HARD, RATING_GOOD, RATING_EASY)


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse(iso: str) -> datetime:
    raw = str(iso or "")
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return datetime.now(timezone.utc)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def due_at_after(iso: str, days: int) -> str:
    """从现在(或 iso)起 days 天后的到期时间（days==0 视为次日）。"""
    base = _parse(iso)
    d = days if days > 0 else 1
    return (base + timedelta(days=d)).strftime("%Y-%m-%dT%H:%M:%SZ")


def empty_entry(now: str | None = None) -> dict[str, Any]:
    """新词条初始状态。"""
    ts = now or now_iso()
    return {
        "interval": 0,       # 天
        "ease": 2.5,         # SM-2 难度系数
        "reps": 0,           # 连续成功次数
        "lapses": 0,         # 累计遗忘次数
        "due_at": ts,        # 首次即为到期（立即可学）
        "state": WORD_STATE_NEW,
        "introduced_at": ts,
        "last_review_at": None,
    }


def is_mastered(entry: dict[str, Any]) -> bool:
    return (int(entry.get("reps") or 0) >= MASTERY_MIN_REPS
            and int(entry.get("interval") or 0) >= MASTERY_MIN_INTERVAL)


def apply_rating(entry: dict[str, Any], rating: str,
                 now: str | None = None) -> dict[str, Any]:
    """按四档自评更新 SRS 状态（就地修改并返回）。"""
    ts = now or now_iso()
    e = entry if isinstance(entry, dict) else {}
    for k, v in empty_entry(ts).items():
        e.setdefault(k, v)

    interval = int(e.get("interval") or 0)
    ease = float(e.get("ease") or 2.5)
    reps = int(e.get("reps") or 0)
    lapses = int(e.get("lapses") or 0)

    if rating == RATING_AGAIN:
        lapses += 1
        interval = 1
        ease = max(MIN_EASE, ease - 0.2)
        reps = 0
    elif rating == RATING_HARD:
        interval = max(1, round(interval * 1.2)) if interval else 1
        ease = max(MIN_EASE, ease - 0.15)
        reps += 1
    elif rating == RATING_EASY:
        interval = 3 if interval == 0 else round(interval * ease * 1.3)
        ease = min(MAX_EASE, ease + 0.15)
        reps += 1
    else:  # good（默认）
        interval = 1 if interval == 0 else round(interval * ease)
        reps += 1

    interval = max(1, min(MAX_INTERVAL, interval))
    e["interval"] = interval
    e["ease"] = round(ease, 2)
    e["reps"] = reps
    e["lapses"] = lapses
    e["last_review_at"] = ts
    e["due_at"] = due_at_after(ts, interval)

    if is_mastered(e):
        e["state"] = WORD_STATE_MASTERED
    elif reps >= 2:
        e["state"] = WORD_STATE_REVIEWING
    else:
        e["state"] = WORD_STATE_LEARNING
    return e


def due_words(entries: dict[str, dict[str, Any]], now: str | None = None,
              limit: int = 20) -> list[str]:
    """到期复习队列：state 非 mastered 且 due_at <= now，按最久未复习优先、易忘词优先。"""
    ts = now or now_iso()
    cands: list[tuple[str, dict[str, Any]]] = []
    for word, e in entries.items():
        if not isinstance(e, dict):
            continue
        if e.get("state") == WORD_STATE_MASTERED:
            continue
        if str(e.get("due_at") or "") <= ts:
            cands.append((word, e))
    cands.sort(key=lambda kv: (str(kv[1].get("due_at") or ""),
                               -int(kv[1].get("lapses") or 0)))
    return [w for w, _ in cands[:limit]]


def next_due_in_days(entry: dict[str, Any], now: str | None = None) -> int:
    """距下次复习还剩多少天（已到期返回 0）。"""
    ts = _parse(now or now_iso())
    due = _parse(str(entry.get("due_at") or ""))
    delta = (due - ts).total_seconds() / 86400
    return max(0, int(delta))
