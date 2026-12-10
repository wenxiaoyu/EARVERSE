"""联想词库的 AI 生成层：一个英文单词 → 一整套联想记忆簇 JSON。

可降级：llm 为 None 或解析失败返回 None，调用方提示失败、不落库。
"""
from __future__ import annotations

import json
import re
from typing import Any

from ..llm.client import LLMClient

SYSTEM = """你是英语词汇教学专家，擅长为一个单词构建「联想记忆簇」：
同义词（可直接替换）、近义词（需辨异）、词根家族、易混词，外加记忆锚点与场景画面。

你只输出一个 JSON 对象，不要任何其它文字、不要 markdown 代码块。
JSON 结构必须完整，字段如下：
{
  "word": "主词（小写）",
  "core": "核心中文义（简短，分号分隔多个义项）",
  "pos": "词性，如 v. / n. / adj.",
  "ipa": "英式音标，如 /əˈbændən/",
  "hook": "记忆锚点：一句中文，用拆词/谐音/联想帮助记住拼写与意思",
  "scene": "一个带 emoji 的场景画面，中文一句话，画面感强",
  "tags": ["2-3 个标签，如 写作高频 / 六级 / 雅思"],
  "same": [ 4-5 个同义词，每个含：
    {"word": "同义词", "pos": "词性", "ipa": "音标", "zh": "中文", "ex": "英文例句", "ex_zh": "例句中文", "nuance": "何时用：一句中文说明它与主词的细微差别"}
  ],
  "near": [ 5 个近义词，每个含：
    {"word": "近义词", "pos": "词性", "ipa": "音标", "zh": "中文", "ex": "英文例句", "ex_zh": "例句中文", "diff": "区别：一句中文说明它为什么不能替换主词"}
  ],
  "roots": [ 1-3 个词根族，每个含：
    {"affix": "词根/构词（如 col- + labor）", "gloss": "词根含义与推导（中文一句）", "words": [2-4 个派生词，每个含 {"word": "...", "zh": "中文", "pos": "词性", "ipa": "音标", "note": "用法提示", "ex": "英文例句", "ex_zh": "例句中文"}]}
  ],
  "confusables": [ 3 个易混词（形近/同音），每个含 {"word": "...", "diff": "一句中文说明区别与记法"} ]
}

要求：
- same 的词必须是真实存在的同义词（能直接替换主词的常见义）；near 的词是「形近或语义相近但需辨异」的词。
- 所有例句真实、地道、简短；所有音标准确。
- 中文精炼口语化，英文例句要有对应中文。
- 只输出 JSON。"""


def _clean(text: str) -> str:
    t = (text or "").strip()
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", t, flags=re.I | re.M).strip()
    return t


def _extract_json(text: str) -> str:
    t = _clean(text)
    start, end = t.find("{"), t.rfind("}")
    if start == -1 or end <= start:
        return ""
    return t[start:end + 1]


def _norm_word(s: Any) -> str:
    return str(s or "").strip()


def _norm_item(x: Any, kind: str) -> dict[str, Any] | None:
    if not isinstance(x, dict):
        return None
    word = _norm_word(x.get("word"))
    if not word:
        return None
    zh = _norm_word(x.get("zh"))
    if not zh:
        return None
    base = {"word": word, "zh": zh,
            "pos": _norm_word(x.get("pos")),
            "ipa": _norm_word(x.get("ipa")),
            "ex": _norm_word(x.get("ex")),
            "ex_zh": _norm_word(x.get("ex_zh"))}
    if kind == "same":
        base["nuance"] = _norm_word(x.get("nuance"))
    elif kind == "near":
        base["diff"] = _norm_word(x.get("diff"))
    return base


def normalize(raw: dict[str, Any] | None) -> dict[str, Any] | None:
    """校验并归一化生成结果；结构不完整返回 None。"""
    if not isinstance(raw, dict):
        return None
    word = _norm_word(raw.get("word"))
    core = _norm_word(raw.get("core"))
    if not word or not core:
        return None

    same = [it for it in (_norm_item(x, "same") for x in (raw.get("same") or [])) if it]
    near = [it for it in (_norm_item(x, "near") for x in (raw.get("near") or [])) if it]

    roots: list[dict[str, Any]] = []
    for r in (raw.get("roots") or []):
        if not isinstance(r, dict):
            continue
        affix = _norm_word(r.get("affix"))
        gloss = _norm_word(r.get("gloss"))
        words = [it for it in (_norm_item(w, "root") for w in (r.get("words") or [])) if it]
        if affix and words:
            for w in words:
                w["note"] = _norm_word((w or {}).get("note")) if isinstance(w, dict) else ""
            roots.append({"affix": affix, "gloss": gloss, "words": words})

    conf = []
    for c in (raw.get("confusables") or []):
        if not isinstance(c, dict):
            continue
        cw = _norm_word(c.get("word"))
        cd = _norm_word(c.get("diff"))
        if cw and cd:
            conf.append({"word": cw, "diff": cd})

    # 最低门槛：至少要有同义或近义（否则没得联想），核心义非空
    if not same and not near:
        return None

    tags = [str(t).strip() for t in (raw.get("tags") or []) if str(t).strip()][:4]
    return {
        "word": word.lower(),
        "core": core,
        "pos": _norm_word(raw.get("pos")),
        "ipa": _norm_word(raw.get("ipa")),
        "hook": _norm_word(raw.get("hook")),
        "scene": _norm_word(raw.get("scene")),
        "tags": tags,
        "same": same,
        "near": near,
        "roots": roots,
        "confusables": conf,
    }


async def assoc_entry(llm: LLMClient | None, word: str) -> dict[str, Any] | None:
    """一次调用生成完整联想词条；失败/结构不完整返回 None。"""
    if llm is None:
        return None
    w = str(word or "").strip().lower()
    if not w:
        return None
    messages = [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": f"请为单词「{w}」生成完整联想记忆簇 JSON。"},
    ]
    try:
        text = await llm.chat(messages, temperature=0.6, max_tokens=2200)
    except Exception:
        return None
    if not text:
        return None
    try:
        data = json.loads(_extract_json(text))
    except Exception:
        return None
    out = normalize(data)
    if out is None:
        return None
    # 主词以用户输入为准（LLM 可能改写大小写/词形）
    out["word"] = w
    return out
