"""联想词库业务编排：列表/详情/生成/删除/自测打分。"""
from __future__ import annotations

import re
from typing import Any

from ..llm.client import LLMClient
from ..storage import ProfileStorage
from . import ai as assoc_ai
from . import srs

_WORD_RE = re.compile(r"^[a-zA-Z][a-zA-Z' -]{0,63}$")


def normalize_word(word: str) -> str:
    return str(word or "").strip().lower()


def valid_word(word: str) -> bool:
    w = normalize_word(word)
    return bool(w) and bool(_WORD_RE.match(w))


def _srs_view(states: dict[str, dict], word: str) -> dict[str, Any]:
    st = states.get(word) or srs.empty_state()
    return {
        "word": word,
        "box": st.get("box", 0),
        "due": st.get("due", ""),
        "seen": st.get("seen", 0),
        "new": srs.is_new(st),
        "due_now": srs.is_due(st),
        "known": srs.is_known(st),
        "label": srs.next_due_label(st),
    }


def list_entries(storage: ProfileStorage) -> dict[str, Any]:
    entries = storage.assoc_list()
    states = storage.assoc_srs_all()
    items = []
    for e in entries:
        word = e.get("word", "")
        sv = _srs_view(states, word)
        items.append({
            "word": word,
            "core": e.get("core", ""),
            "pos": e.get("pos", ""),
            "ipa": e.get("ipa", ""),
            **{k: sv[k] for k in ("box", "due", "new", "due_now", "known", "label")},
        })
    total = len(items)
    due = sum(1 for i in items if i["due_now"])
    known = sum(1 for i in items if i["known"])
    return {"items": items, "total": total, "due": due, "known": known}


def detail(storage: ProfileStorage, word: str) -> dict[str, Any] | None:
    e = storage.assoc_get(normalize_word(word))
    if not e:
        return None
    states = storage.assoc_srs_all()
    cluster = [e.get("word", "")]
    cluster += [w.get("word", "") for w in (e.get("same") or []) if w.get("word")]
    cluster += [w.get("word", "") for w in (e.get("near") or []) if w.get("word")]
    seen: set[str] = set()
    srs_list = []
    for w in cluster:
        wl = w.lower()
        if not wl or wl in seen:
            continue
        seen.add(wl)
        srs_list.append(_srs_view(states, wl))
    e["srs"] = srs_list
    return e


def delete(storage: ProfileStorage, word: str) -> bool:
    return storage.assoc_delete(normalize_word(word))


async def generate(storage: ProfileStorage, llm: LLMClient | None,
                   word: str) -> tuple[dict[str, Any], bool]:
    """生成（或复用已存在）词条。返回 (entry, existed)。"""
    w = normalize_word(word)
    existing = storage.assoc_get(w)
    if existing:
        return existing, True
    if llm is None:
        raise RuntimeError("未配置 AI，无法生成")
    data = await assoc_ai.assoc_entry(llm, w)
    if data is None:
        raise RuntimeError("生成失败：模型返回结构不完整")
    storage.assoc_save(data)
    return data, False


def review(storage: ProfileStorage, word: str, rating: int) -> dict[str, Any]:
    w = normalize_word(word)
    if not w:
        raise ValueError("单词为空")
    if rating not in (1, 2, 3, 4):
        raise ValueError(f"非法评分: {rating!r}")
    states = storage.assoc_srs_all()
    st = states.get(w) or srs.empty_state()
    st = srs.apply_rating(st, rating)
    storage.assoc_srs_save(w, st)
    return _srs_view({w: st}, w)
