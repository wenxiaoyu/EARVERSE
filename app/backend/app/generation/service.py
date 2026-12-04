"""内容生成服务（task 8.1–8.3）。

优先用 LLM 按画像生成；LLM 不可用时回退到种子语料（冷启动/降级），
保证「AI 生成」与「种子底座」两条路径都可用（design D7）。
"""
from __future__ import annotations

import random
from typing import Any

from .. import seeddata
from ..llm import prompts

# 每日新内容中「新词」占比（其余为复习旧弱点词）
NEW_WORD_RATIO = 0.4


def target_difficulty(profile: dict, domain: str) -> int:
    """根据画像当前水平给出目标难度（8.2 动态校准）。"""
    from .. import models

    d = profile.get("domains", {}).get(domain, {})
    cal = d.get("calibration") or {}
    # 优先用平滑后的校准档（最近 3 天均值 + 连续 2 天滞后），避免单次崩盘断崖掉档
    calibrated = cal.get("difficulty")
    if calibrated:
        return max(1, min(3, int(calibrated)))
    # 兼容旧画像：有按日历史就现场平滑一次（不落盘，只用于本次出题）
    hist = [h for h in (d.get("accuracy_history") or []) if isinstance(h, dict)]
    if hist:
        return max(1, min(3, models._smoothed_difficulty(hist, None)))
    counts = models.vocab_state_counts(d) if d else {}
    total = sum(counts.values()) or 0
    if total == 0:
        return 2
    deaf = counts.get(models.VOCAB_DEAF, 0)
    automatic = counts.get(models.VOCAB_AUTOMATIC, 0)
    if deaf / total > 0.4:
        return 1
    if automatic / total > 0.6:
        return 3
    return 2


def seed_items(kind: str = "cards", count: int = 10,
               difficulty: int | None = None,
               domain: str = "",
               goal: dict | None = None,
               avoid: set[str] | None = None,
               day: str | None = None) -> list[dict[str, Any]]:
    """从种子语料取题（冷启动/降级）；按 domain 打散，切换场景内容不同。"""
    from .. import models as _models

    avoid = avoid or set()
    pool = seeddata.cards() if kind == "cards" else seeddata.sentences()
    if difficulty is not None:
        filtered = [it for it in pool if it.get("difficulty") == difficulty]
        if filtered:
            pool = filtered
    pool = list(pool)
    # 洗牌种子必须含日期：原来只含 domain/kind/difficulty，导致同一难度每天同一批、同一顺序
    day = day or _models.local_date(0)
    random.Random(f"seed:{domain}:{kind}:{difficulty}:{day}:{len(avoid)}").shuffle(pool)
    if goal:
        words = [str(w).lower() for w in (goal.get("words") or []) if str(w).strip()]
        if words:
            hits = [it for it in pool if any(w in str(it.get("w", "")).lower() for w in words)]
            rest = [it for it in pool if it not in hits]
            pool = hits + rest
    # 最近出过/已掌握的词排到末尾（软过滤，避免题库太小时无题可出）
    if avoid:
        head = [it for it in pool
                if _models.normalize_vocab_key(str(it.get("w", ""))) not in avoid]
        tail = [it for it in pool if it not in head]
        pool = head + tail
    return pool[:count]

def normalize_items(raw: list[dict], kind: str = "cards") -> list[dict[str, Any]]:
    """把 LLM 返回的条目规整成统一结构，并夹紧难度到 1-3。"""
    out: list[dict[str, Any]] = []
    for i, it in enumerate(raw or []):
        w = (it.get("w") or it.get("text") or "").strip()
        if not w:
            continue
        try:
            difficulty = int(it.get("difficulty", 2))
        except (TypeError, ValueError):
            difficulty = 2
        difficulty = max(1, min(3, difficulty))
        out.append({
            "id": it.get("id") or f"gen-{kind}-{i}",
            "w": w,
            "zh": (it.get("zh") or "").strip(),
            "ex": (it.get("ex") or "").strip(),
            "difficulty": difficulty,
            "tag": (it.get("tag") or "").strip(),
            "source": "generated",
        })
    return out


def _word_blocked(word: str, avoid: set[str], mastered: set[str]) -> bool:
    """该词是否该被过滤：最近出过，或命中已掌握词块。"""
    from .. import models as _models

    key = _models.normalize_vocab_key(word)
    if not key:
        return True
    if key in avoid:
        return True
    if mastered:
        mastered_map = {m: {} for m in mastered if m}
        if _models.match_vocab_key(mastered_map, word):
            return True
    return False


def filter_items(items: list[dict[str, Any]], avoid: set[str], mastered: set[str],
                 fallback: list[dict[str, Any]] | None = None,
                 count: int = 10) -> list[dict[str, Any]]:
    """去重/去已掌握：先丢命中项，不足时用种子池补齐。

    剩下的不够时用 fallback 补，而不是把重复项塞回去，否则又会
    "每天推同一个词"。真的补不满时才退回原列表（宁可重复不能空）。
    """
    from .. import models as _models

    kept: list[dict[str, Any]] = []
    seen: set[str] = set()
    for it in (items or []):
        word = str((it or {}).get("w") or "")
        key = _models.normalize_vocab_key(word)
        if not key or key in seen:
            continue
        if _word_blocked(word, avoid, mastered):
            continue
        kept.append(it)
        seen.add(key)
    if len(kept) < count and fallback:
        for it in fallback:
            if len(kept) >= count:
                break
            word = str((it or {}).get("w") or "")
            key = _models.normalize_vocab_key(word)
            if not key or key in seen or _word_blocked(word, avoid, mastered):
                continue
            kept.append(it)
            seen.add(key)
    return kept[:count] if kept else (items or [])[:count]


def split_review_new(count: int, new_ratio: float = NEW_WORD_RATIO) -> tuple[int, int]:
    """把一次出题拆成 (复习数, 新词数)。新词至少 1 个（count>=1 时），避免小数量取整为 0。"""
    count = max(0, int(count or 0))
    if count <= 0:
        return 0, 0
    new_count = min(count, max(1, round(count * new_ratio)))
    return count - new_count, new_count


def _filter_novel(items: list[dict[str, Any]], vocab: dict[str, Any],
                  avoid: set[str], mastered: set[str],
                  count: int) -> list[dict[str, Any]]:
    """新词二次过滤：去重 + 不撞最近练过 + 不撞已学词块（含同词变体）+ 不撞已掌握。"""
    from .. import models as _models

    kept: list[dict[str, Any]] = []
    seen: set[str] = set()
    mastered_map = {m: {} for m in (mastered or set()) if m}
    for it in (items or []):
        word = str((it or {}).get("w") or "")
        key = _models.normalize_vocab_key(word)
        if not key or key in seen:
            continue
        if key in (avoid or set()):
            continue
        if mastered_map and _models.match_vocab_key(mastered_map, word):
            continue
        if vocab and _models.match_vocab_key(vocab, word):
            continue  # 撞到已学词块（含变体）→ 不算新词
        kept.append(it)
        seen.add(key)
        if len(kept) >= count:
            break
    return kept


async def generate_novel_words(llm, domain: str, difficulty: int | None,
                               count: int, vocab: dict[str, Any],
                               avoid: set[str] | None = None,
                               mastered: set[str] | None = None) -> list[dict[str, Any]]:
    """LLM 生成用户词表外的新词块；无 LLM 时返回空（产品要求：不兜底种子）。"""
    if llm is None or count <= 0:
        return []
    vocab_keys = [str(k) for k in (vocab or {}).keys()]
    try:
        text = await llm.chat(
            prompts.novel_words_messages(domain, difficulty, count, vocab_keys, sorted(avoid or set())),
            temperature=0.85, max_tokens=700,
        )
    except Exception:
        return []
    data = prompts.parse_json_reply(text) or {}
    items = normalize_items(data.get("items") or [], kind="novel")
    return _filter_novel(items, vocab or {}, avoid or set(), mastered or set(), count)


async def generate_items(llm, domain: str, profile_excerpt: dict,
                         kind: str = "cards", count: int = 10,
                         new_ratio: float = NEW_WORD_RATIO) -> list[dict[str, Any]]:
    """按画像生成素材；按 60/40 混入复习与新词；复习失败回退种子。"""
    from .. import models as _models

    diff = profile_excerpt.get("target_difficulty")
    goal = profile_excerpt.get("today_goal")
    avoid = {_models.normalize_vocab_key(w)
             for w in (profile_excerpt.get("avoid_words") or []) if str(w).strip()}
    mastered = {_models.normalize_vocab_key(w)
                for w in (profile_excerpt.get("mastered_words") or []) if str(w).strip()}
    avoid.discard("")
    mastered.discard("")
    vocab = profile_excerpt.get("vocab") or {}

    review_count, new_count = split_review_new(count, new_ratio)

    def _fallback(n: int) -> list[dict[str, Any]]:
        return seed_items(kind, n, difficulty=diff, domain=domain, goal=goal, avoid=avoid)

    if llm is None:
        return _fallback(count)

    # 复习部分：围绕今日目标（旧弱点词）
    review_items: list[dict[str, Any]] = []
    if review_count > 0:
        try:
            text = await llm.chat(
                prompts.generator_messages(domain, profile_excerpt, kind=kind, count=review_count),
                temperature=0.7, max_tokens=900,
            )
            data = prompts.parse_json_reply(text) or {}
            review_items = normalize_items(data.get("items") or [], kind=kind)
        except Exception:
            review_items = []
    if not review_items:
        review_items = _fallback(review_count)

    # 新词部分：LLM 生成（不兜底种子）
    novel_items = await generate_novel_words(llm, domain, diff, new_count, vocab, avoid, mastered)
    for it in novel_items:
        it["is_new"] = True
        if not it.get("tag"):
            it["tag"] = "新词"

    # 已掌握/最近出过的词块丢掉，避免同一词变体刷屏
    return filter_items(review_items + novel_items, avoid, mastered, _fallback(count * 2), count)
