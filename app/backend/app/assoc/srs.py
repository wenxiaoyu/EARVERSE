"""联想词库自测的间隔重复（盒子模型 1/2/4/8/16 天）。

独立于主词库 SM-2（assoc 测的是「簇内词」，体系不同）。
纯函数 + 纯 dict，便于单测。

状态：{box: 0..5, due: "YYYY-MM-DD", seen: int, correct: int}
- box=0 未开始；box≥4 视为已掌握。
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any

INTERVALS = {1: 1, 2: 2, 3: 4, 4: 8, 5: 16}
MAX_BOX = 5
KNOWN_BOX = 4


def today() -> str:
    return date.today().isoformat()


def empty_state() -> dict[str, Any]:
    return {"box": 0, "due": today(), "seen": 0, "correct": 0}


def _box_of(entry: dict[str, Any] | None) -> int:
    if not isinstance(entry, dict):
        return 0
    try:
        return max(0, min(MAX_BOX, int(entry.get("box") or 0)))
    except (TypeError, ValueError):
        return 0


def is_due(entry: dict[str, Any] | None, now: str | None = None) -> bool:
    if not isinstance(entry, dict) or _box_of(entry) == 0:
        return True
    return str(entry.get("due") or "") <= (now or today())


def is_new(entry: dict[str, Any] | None) -> bool:
    return not isinstance(entry, dict) or int(entry.get("seen") or 0) == 0


def is_known(entry: dict[str, Any] | None) -> bool:
    return _box_of(entry) >= KNOWN_BOX


def apply_rating(entry: dict[str, Any] | None, rating: int,
                 now: str | None = None) -> dict[str, Any]:
    """按四档打分更新盒子（就地返回新状态）。

    rating: 1=忘了 2=模糊 3=记得 4=秒答
    """
    ts = now or today()
    cur = dict(entry) if isinstance(entry, dict) else {}
    for k, v in empty_state().items():
        cur.setdefault(k, v)
    b = _box_of(cur)
    seen = int(cur.get("seen") or 0)
    correct = int(cur.get("correct") or 0)

    if rating == 1:
        b = 1
    elif rating == 2:
        b = max(1, b)
    elif rating == 3:
        b = min(MAX_BOX, max(1, b + 1))
    else:  # 4
        b = min(MAX_BOX, max(2, b + 2))

    cur["box"] = b
    cur["seen"] = seen + 1
    cur["correct"] = correct + (1 if rating >= 3 else 0)
    d = date.fromisoformat(ts)
    cur["due"] = (d + timedelta(days=INTERVALS.get(b, 1))).isoformat()
    return cur


def next_due_label(entry: dict[str, Any] | None) -> str:
    if not isinstance(entry, dict) or _box_of(entry) == 0:
        return "还没开始自测"
    return f"下次复习 {entry.get('due', '')}（第 {_box_of(entry)} 盒）"
