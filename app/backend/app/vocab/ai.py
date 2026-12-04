"""单词记忆的 AI 增强层（task：AI 记忆闭环 + Manbo 讲师）。

4 个功能，全部「可降级」：llm 为 None 或调用失败时返回 None，前端隐藏对应区块。
- context_card   ：语境卡（英文真实对话，词不离句）
- root_lecture   ：词根串讲（中文，词根故事串起家族词）
- memory_hook    ：动态记忆钩子（中文，答错时换新角度联想）
- manbo_explain  ：Manbo 英文讲解（全英文 + 简单词 + 可点看翻译）

带简单内存缓存（同一词同一功能只生成一次），避免反复调 LLM。
"""
from __future__ import annotations

import json
import random
import re
from typing import Any

from ..llm.client import LLMClient

_CACHE: dict[str, str] = {}
_CACHE_MAX = 500

# 场景标签（与生成脚本 SCENES 一致）
SCENE_LABELS = {
    "work": "职场", "meeting": "会议", "client": "客户沟通",
    "negotiate": "商务谈判", "report": "工作汇报", "phone": "电话",
    "email": "邮件", "management": "团队管理", "collab": "协作",
    "interview": "面试", "travel": "出行", "hotel": "酒店",
    "airport": "机场", "transit": "公共交通", "dining": "餐饮",
    "shopping": "购物", "medical": "医疗", "bank": "银行",
    "rent": "租房", "neighbor": "邻里", "complaint": "投诉",
    "emergency": "紧急", "networking": "社交活动", "social": "日常",
}


def _cache_key(kind: str, word: str) -> str:
    return f"{kind}:{str(word).strip().lower()}"


def _remember(kind: str, word: str, text: str | None) -> str | None:
    if text is None:
        return _CACHE.get(_cache_key(kind, word))
    key = _cache_key(kind, word)
    _CACHE[key] = text
    if len(_CACHE) > _CACHE_MAX:
        for k in list(_CACHE)[:80]:   # 简单 FIFO 淘汰最老 80 条
            _CACHE.pop(k, None)
    return text


def _clean(text: str) -> str:
    t = (text or "").strip()
    t = re.sub(r"^```(?:text|markdown|english)?\s*|\s*```$", "", t, flags=re.I).strip()
    return t


async def _gen(llm: LLMClient | None, messages: list[dict],
               max_tokens: int = 400) -> str | None:
    if llm is None:
        return None
    try:
        text = await llm.chat(messages, temperature=0.6, max_tokens=max_tokens)
        return _clean(text) or None
    except Exception:
        return None


def _entry_brief(w: dict[str, Any]) -> str:
    return (f"{w.get('word')}（{w.get('ipa', '')}，{w.get('pos', '')}，"
            f"{w.get('zh', '')}）")


async def context_card(llm: LLMClient | None, entry: dict[str, Any]) -> str | None:
    """英文真实对话语境（3-4 句，词自然嵌入，按词条 scene 标签落地场景）。"""
    word = entry.get("word", "")
    hit = _remember("ctx", word, None)
    if hit is not None:
        return hit
    scene = (entry.get("scene") or "").strip().lower()
    scene_hint = ""
    if scene and scene != "general":
        scene_hint = f"对话场景：{SCENE_LABELS.get(scene, scene)}。"
    messages = [
        {"role": "system",
         "content": "你是英语口语老师，擅长把单词放进真实自然的日常对话。"},
        {"role": "user",
         "content": f"""单词：{_entry_brief(entry)}
{scene_hint}请写一段 3-4 句的真实对话（口语化、自然），把 "{word}" 自然地用进去，体现它的典型用法。
只输出英文对话，每句一行，不要翻译、不要解释、不要引号。"""},
    ]
    return _remember("ctx", word, await _gen(llm, messages, max_tokens=300))


async def root_lecture(llm: LLMClient | None, root: str, meaning: str,
                       family: list[dict[str, Any]]) -> str | None:
    """中文词根串讲：词根故事串起家族词。"""
    hit = _remember("lect", root, None)
    if hit is not None:
        return hit
    fam = "、".join(f"{w.get('word')}（{w.get('zh', '')}）" for w in family[:10])
    messages = [
        {"role": "system",
         "content": "你是英语词根教学专家，擅长用故事把同根词串起来讲。"},
        {"role": "user",
         "content": f"""词根：{root}（含义：{meaning}）
家族词：{fam}
请用中文讲一个「词根故事」，把词根和家族词串起来帮助记忆：
1) 解释词根来源与含义；2) 逐个点出家族词怎么由词根推导；3) 结尾给一句记忆口诀。
150 字内，口语化、生动。只输出中文。"""},
    ]
    return _remember("lect", root, await _gen(llm, messages, max_tokens=400))


async def memory_hook(llm: LLMClient | None, entry: dict[str, Any],
                      lapses: int = 2) -> str | None:
    """动态记忆钩子：答错时换新角度联想（中文，60 字内）。"""
    word = entry.get("word", "")
    hit = _remember("hook", word, None)
    if hit is not None:
        return hit
    messages = [
        {"role": "system",
         "content": "你是记忆法专家，擅长为记不住的单词设计新颖的联想钩子。"},
        {"role": "user",
         "content": f"""单词：{_entry_brief(entry)}
词根拆解：{entry.get('breakdown') or '（无）'}
用户已连续 {lapses} 次记不住它，旧联想不管用。
请换一个**全新角度**给记忆钩子（音近/形近/场景/拆分 任选一种），一句话说清，越生动越好。
只输出中文，60 字内。"""},
    ]
    return _remember("hook", word, await _gen(llm, messages, max_tokens=200))


async def manbo_explain(llm: LLMClient | None, entry: dict[str, Any]) -> str | None:
    """Manbo 连贯英文讲解：释义 → 例句 → 自然引出语境对话（词不离境）。"""
    word = entry.get("word", "")
    hit = _remember("manbo", word, None)
    if hit is not None:
        return hit
    scene = (entry.get("scene") or "").strip()
    scene_hint = ""
    if scene and scene != "general":
        scene_hint = f"- Scene for the conversation: {SCENE_LABELS.get(scene, scene)}."
    messages = [
        {"role": "system",
         "content": ("你是 Manbo，一个只说英语的英语老师。你用最简单的英语讲解单词，"
                     "并自然地把单词放进真实对话里演示。耐心、清晰、鼓励，绝不说中文。")},
        {"role": "user",
         "content": f"""Teach the word "{word}" in simple English, then show it in a real conversation.

- Word: {word} ({entry.get('ipa', '')})
- Part of speech: {entry.get('pos', '')}
- Chinese meaning (for your reference only, do NOT say it): {entry.get('zh', '')}
- Example sentence: {entry.get('example', '')}
- Word root (mention briefly if it helps): {entry.get('breakdown') or 'none'}
{scene_hint}

Write ONE flowing, connected explanation (no numbering, no labels), like a real teacher:
1. Start with what it means in simple English (basic words only).
2. Give one short example.
3. Then naturally transition into a short 2-3 turn conversation showing the word in real use. Use a natural lead-in like "Now listen to how it sounds in real life:" followed by the conversation. Do NOT write "A:" / "B:" labels — use quotation marks around each speaker's words with a natural pause, so it reads smoothly as one flowing passage.

Rules: only English, basic words, warm encouraging tone, under 120 words total. The conversation must feel natural and connected to the explanation (not a separate block).""",
        },
    ]
    return _remember("manbo", word, await _gen(llm, messages, max_tokens=500))


# ---------------------------------------------------------------- 客观测试出题

def _extract_json(text: str) -> str:
    """从 LLM 输出中提取首个 JSON 对象。"""
    t = _clean(text)
    start, end = t.find("{"), t.rfind("}")
    if start == -1 or end <= start:
        return ""
    return t[start:end + 1]


def _local_quiz(entry: dict[str, Any], all_words: list[dict]) -> dict[str, Any]:
    """本地降级：同词性词的释义作干扰项（词库内取）。"""
    word = str(entry.get("word") or "")
    correct = str(entry.get("zh") or "")
    pos = entry.get("pos", "")
    others = [w for w in (all_words or []) if w.get("word") != word]
    same_pos = [str(w.get("zh") or "").strip() for w in others
                if w.get("pos") == pos and str(w.get("zh") or "").strip()]
    all_zh = [str(w.get("zh") or "").strip() for w in others
              if str(w.get("zh") or "").strip()]
    pool = same_pos if len(same_pos) >= 3 else all_zh
    dist = random.sample(pool, min(3, len(pool))) if len(pool) >= 3 else pool[:3]
    options = [correct] + dist
    random.shuffle(options)
    return {"word": word, "options": options, "answer": options.index(correct),
            "source": "local"}


async def _gen_quiz_ai(llm: LLMClient, entry: dict[str, Any],
                      all_words: list[dict]) -> dict[str, Any] | None:
    word = str(entry.get("word") or "")
    root = str(entry.get("root") or "").strip().lower()
    scene = str(entry.get("scene") or "").strip()

    # 同根词候选（迷惑性来源，且强化词根记忆）
    siblings = [str(w.get("zh") or "").strip() for w in (all_words or [])
                if root and w.get("root") == root and w.get("word") != word
                and str(w.get("zh") or "").strip()][:5]
    sibling_hint = (""
        if not siblings else
        f"可用同根词释义作干扰项（同根不同义）：{'、'.join(siblings)}")

    messages = [
        {"role": "system",
         "content": "你是英语词汇测试出题专家，擅长设计「有迷惑性但明确错误」的选择题干扰项。"},
        {"role": "user",
         "content": f"""给单词 "{word}"（{entry.get('pos', '')}，中文：{entry.get('zh', '')}）设计 4 选 1 选择题。
正确选项：{entry.get('zh', '')}
{sibling_hint}

干扰项要求（平衡点，很重要）：
1. 干扰项必须是**明确错误**的含义——绝对不能是该词的另一个正确义项（否则多个答案都对，用户无法判断）。
2. 迷惑性来自「形近词 / 同词根词 / 同主题场景词」，而不是纯近义词：
   - 好例子：inspect（检查）的干扰项用 respect（尊重）、prospect（前景）——同根不同义，能区分
   - 坏例子：inspect 的干扰项用「审视、查验」——和「检查」几乎同义，无法区分
3. 每个干扰项与该词词义**清晰可分**，认真看能选出正确答案。
4. 格式简短中文释义。

输出 JSON：{{"correct": "正确释义", "distractors": ["干扰1", "干扰2", "干扰3"]}}"""},
    ]
    text = await _gen(llm, messages, max_tokens=300)
    if not text:
        return None
    try:
        data = json.loads(_extract_json(text))
    except Exception:
        return None
    correct = str(data.get("correct") or entry.get("zh") or "").strip()
    dist = [str(x).strip() for x in (data.get("distractors") or [])
            if str(x).strip()][:3]
    if not correct or len(dist) < 2:
        return None
    options = [correct] + dist
    random.shuffle(options)
    return {"word": word, "options": options, "answer": options.index(correct),
            "source": "ai"}


def _local_quiz_zh2en(entry: dict[str, Any], all_words: list[dict]) -> dict[str, Any]:
    """看中选英本地降级：同词性英文词作干扰项。"""
    word = str(entry.get("word") or "")
    others = [w for w in (all_words or []) if w.get("word") != word]
    same_pos = [str(w.get("word") or "").strip() for w in others
                if w.get("pos") == entry.get("pos") and str(w.get("word") or "").strip()]
    all_w = [str(w.get("word") or "").strip() for w in others
             if str(w.get("word") or "").strip()]
    pool = same_pos if len(same_pos) >= 3 else all_w
    dist = random.sample(pool, min(3, len(pool))) if len(pool) >= 3 else pool[:3]
    options = [word] + dist
    random.shuffle(options)
    return {"options": options, "answer": options.index(word), "source": "local"}


async def _gen_zh2en_ai(llm: LLMClient, entry: dict[str, Any],
                        all_words: list[dict]) -> dict[str, Any] | None:
    """看中选英：AI 生成英文干扰项（形近/同根词）。"""
    word = str(entry.get("word") or "")
    root = str(entry.get("root") or "").strip().lower()
    siblings = [str(w.get("word") or "").strip() for w in (all_words or [])
                if root and w.get("root") == root and w.get("word") != word
                and str(w.get("word") or "").strip()][:5]
    sibling_hint = ("" if not siblings else
                    f"可用同根词作干扰项：{', '.join(siblings)}")
    messages = [
        {"role": "system",
         "content": "你是英语词汇测试出题专家，擅长设计「有迷惑性但明确错误」的英文干扰项。"},
        {"role": "user",
         "content": f"""给中文释义 "{entry.get('zh', '')}" 设计 4 选 1 选择题，正确英文是 "{word}"。
{sibling_hint}

干扰项要求（平衡点）：
1. 干扰项必须是**明确错误**的英文单词（不是正确词的同义词）。
2. 迷惑性来自「形近词 / 同根词」（拼写相似），如 adapt 的干扰 adopt/adept/adapter。
3. 不用近义词（避免"多个都对"的歧义）。
4. 干扰项是真实存在的英文单词。

输出 JSON：{{"correct": "{word}", "distractors": ["干扰1", "干扰2", "干扰3"]}}"""},
    ]
    text = await _gen(llm, messages, max_tokens=300)
    if not text:
        return None
    try:
        data = json.loads(_extract_json(text))
    except Exception:
        return None
    correct = str(data.get("correct") or "").strip().lower()
    dist = [str(x).strip().lower() for x in (data.get("distractors") or [])
            if str(x).strip()][:3]
    if correct != word.lower() or len(dist) < 2:
        return None
    options = [word] + dist
    random.shuffle(options)
    return {"options": options, "answer": options.index(word), "source": "ai"}


async def generate_quiz(llm: LLMClient | None, entry: dict[str, Any],
                        all_words: list[dict],
                        quiz_type: str = "en2zh") -> dict[str, Any] | None:
    """生成测试题：en2zh/zh2en/listen 为 4 选 1，spell 为拼写填空；带缓存。"""
    word = str(entry.get("word") or "")

    # 拼写填空：无需 AI，直接返回
    if quiz_type == "spell":
        return {"type": "spell", "prompt": str(entry.get("zh") or ""),
                "answer": word, "options": None, "source": "none"}

    # 听音辨义：复用看英选中的题（前端只播发音不显示英文）
    if quiz_type == "listen":
        q = await generate_quiz(llm, entry, all_words, "en2zh")
        return {**q, "type": "listen"}

    cache_kind = f"quiz:{quiz_type}"
    hit = _remember(cache_kind, word, None)
    if hit:
        try:
            return json.loads(hit)
        except Exception:
            pass

    if quiz_type == "zh2en":
        quiz = await _gen_zh2en_ai(llm, entry, all_words) if llm is not None else None
        if quiz is None:
            quiz = _local_quiz_zh2en(entry, all_words)
        quiz = {"type": "zh2en", "prompt": str(entry.get("zh") or ""), **quiz}
    else:  # en2zh
        quiz = await _gen_quiz_ai(llm, entry, all_words) if llm is not None else None
        if quiz is None:
            quiz = _local_quiz(entry, all_words)
        quiz.pop("word", None)
        quiz = {"type": "en2zh", "prompt": word, **quiz}

    _remember(cache_kind, word, json.dumps(quiz, ensure_ascii=False))
    return quiz
