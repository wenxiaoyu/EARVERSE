"""种子数据加载（task 2.3 / 2.4）。

把 app/seed/*.json 读进内存（带缓存）。种子仅作冷启动与风格参照（design D7）。
"""
from __future__ import annotations

import json
from collections import defaultdict
from functools import lru_cache
from pathlib import Path
from typing import Any

SEED_DIR = Path(__file__).resolve().parents[2] / "seed"

_FILES = {
    "cards": "cards.json",
    "sentences": "sentences.json",
    "reductions": "reductions.json",
    "skills": "skills.json",
    "listening_sources": "listening-sources.json",
    "scenarios": "scenarios.json",
    "cat_names": "cat-names.json",
    "recitations": "recitations.json",
    "words": "words.json",
    "roots": "roots.json",
    "svgs": "svgs.json",
}


@lru_cache(maxsize=None)
def load(name: str) -> Any:
    if name not in _FILES:
        raise KeyError(f"未知种子: {name}")
    path = SEED_DIR / _FILES[name]
    if not path.exists():
        return [] if name != "cat_names" else {}
    return json.loads(path.read_text(encoding="utf-8"))


def cards() -> list[dict]:
    return load("cards")


def sentences() -> list[dict]:
    return load("sentences")


def reductions() -> list[dict]:
    return load("reductions")


def skills() -> list[dict]:
    return load("skills")


def scenarios() -> list[dict]:
    return load("scenarios")


def recitations() -> list[dict]:
    return load("recitations")


def words() -> list[dict]:
    return load("words")


def roots() -> list[dict]:
    return load("roots")


@lru_cache(maxsize=None)
def word_index() -> dict[str, dict]:
    """word -> 单词详情。"""
    return {str(w.get("word") or "").strip().lower(): w for w in words() if w.get("word")}


@lru_cache(maxsize=None)
def roots_index() -> dict[str, dict]:
    """root -> 词根详情。"""
    return {str(r.get("root") or "").strip().lower(): r for r in roots() if r.get("root")}


@lru_cache(maxsize=None)
def svg_index() -> dict[str, str]:
    """word -> SVG 联想图代码。"""
    data = load("svgs")
    return {str(k): str(v) for k, v in data.items()} if isinstance(data, dict) else {}


@lru_cache(maxsize=None)
def word_list_ordered() -> list[dict]:
    """按词根家族顺序排列的完整词表（新词引入顺序）。

    大家族优先、家族内高频优先、无词根词按频率排最后。
    """
    items = words()
    by_root: dict[str, list[dict]] = defaultdict(list)
    no_root: list[dict] = []
    for w in items:
        r = str(w.get("root") or "").strip().lower()
        if r:
            by_root[r].append(w)
        else:
            no_root.append(w)
    def fam_key(ws):
        return (-len(ws), min(int(x.get("freq") or 999999) for x in ws))
    fams = sorted(by_root.values(), key=fam_key)
    ordered: list[dict] = []
    for fam in fams:
        ordered.extend(sorted(fam, key=lambda x: int(x.get("freq") or 999999)))
    ordered.extend(sorted(no_root, key=lambda x: int(x.get("freq") or 999999)))
    return ordered


def scenario_by_id(scenario_id: str) -> dict | None:
    for s in scenarios():
        if s.get("id") == scenario_id:
            return s
    return None


def skill_label(skill_id: str) -> str:
    for s in skills():
        if s.get("id") == skill_id:
            return s.get("label", skill_id)
    return skill_id


def tag_to_rule() -> dict[str, str]:
    """听写句 tag -> 连读弱读规则 id 的近似映射（用于测验回填 hearing 维度）。"""
    mapping = {
        "连读": "r01", "闪音": "r02", "弱读": "r05",
        "缩略": "r04", "变形": "r08", "情态": "r11", "失去爆破": "r10",
    }
    return mapping
