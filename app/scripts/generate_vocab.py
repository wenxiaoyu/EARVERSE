#!/usr/bin/env python3
"""一次性运维工具：调用 DeepSeek 生成「真实英语交流常用 3000 词」+ 词根库。

产物：
  app/seed/words.json   —— 3000 词，每词含音标/释义/词性/频率/例句/词根拆分/记忆口诀/词源故事
  app/seed/roots.json   —— 词根库（由 words.json 聚合 root -> family）

设计：
  - 按频率区间分批生成（默认每批 50 词，30 批共 3000 词可调）；
  - 幂等：已落盘的频率区间跳过，可断点续跑；
  - 增量落盘：每批成功即合并写盘，失败重试 3 次；
  - 校验：word 唯一、字段非空、freq 连续；不达标批次重生成。

用法：
  python app/scripts/generate_vocab.py --total 3000 --batch 50
  python app/scripts/generate_vocab.py --total 300 --batch 50   # 先小规模验证
"""
from __future__ import annotations

import argparse
import asyncio
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "app" / "backend"))

from app.llm.client import LLMClient  # noqa: E402
from app.config import load_config, config_path  # noqa: E402

SEED_DIR = ROOT / "app" / "seed"
WORDS_PATH = SEED_DIR / "words.json"
ROOTS_PATH = SEED_DIR / "roots.json"
SVGS_PATH = SEED_DIR / "svgs.json"

WORD_FIELDS = [
    "word", "ipa", "zh", "pos", "freq", "example", "example_zh",
    "root", "root_meaning", "prefix", "suffix", "breakdown",
    "image", "mnemonic", "etymology", "difficulty",
]

# 24 个真实交流场景（与前端 SCENES 一致），用于场景化补齐词库
SCENES = {
    "work": "职场日常", "meeting": "会议", "client": "客户沟通",
    "negotiate": "商务谈判", "report": "工作汇报", "phone": "电话沟通",
    "email": "邮件往来", "management": "团队管理", "collab": "团队协作",
    "interview": "求职面试", "travel": "出行", "hotel": "酒店住宿",
    "airport": "机场", "transit": "公共交通", "dining": "餐饮点餐",
    "shopping": "购物", "medical": "医疗就医", "bank": "银行",
    "rent": "租房", "neighbor": "邻里", "complaint": "投诉维权",
    "emergency": "紧急情况", "networking": "社交活动", "social": "日常社交",
    "general": "日常高频基础词（虚词/代词/情态动词）",
}

# 标准词根表（只允许用这些，杜绝伪词根）
ROOT_TABLE = "spect/spec=看, port=运带, dict=说, duc/duct=引导, fac/fact/fect=做, form=形状, ject=投, mit/miss=送, pos/pon=放, scrib/script=写, sta/stat=站, tract=拉, ven/vent=来, vert/vers=转, vid/vis=看, aud=听, cred=信, cur/curs=跑, fer=带, graph/gram=写画, log=说, man/manu=手, ped=脚, pel/puls=推, pend/pens=悬挂, phon=声, rupt=破, sci=知, sent/sens=感觉, ten/tain=持有, vac=空, vit/viv=活, voc/vok=喊, act/ag=做, cap/cept=拿, ced/cess=走, clud/clos=关, cord=心, fin=结束, gen=生, grad/gres=步, lect=选读, loc=地方, mov/mot=动, nat=生, nov=新, part=部分, press=压, quest=问, sect=切, sign=标记, sol=单独, spir=呼吸, struct=建造, tend=伸展, val=价值, var=变化, ver=真, via=路, chron=时间, auto=自己, bio=生命, geo=地"

PREFIX_TABLE = "un-=不, re-=再, pre-=前, in-=向内/不, ex-=向外, con-=共同, de-=向下/去除, dis-=分开/不, sub-=下面, super-=上面/超, inter-=之间, anti-=反, mis-=错, over-=过度, under-=不足, pro-=向前, ab-=离开, ad-=向, post-=后, en-=使"

SUFFIX_TABLE = "-tion=名词, -ment=名词, -er/-or=人/物, -able=可…的, -ful=充满, -less=无, -ness=名词, -ity=名词, -ous=…的, -ive=…的, -ly=副词, -en=使, -ish=有点, -al=…的, -ic=…的, -ate=使, -ize=使…化"

SVG_PROMPT = """为以下单词各生成一个 SVG 联想图标（扁平风格，帮助记忆词义）：

{words}

要求：
1. 简洁扁平图标，扁平色块，无文字。
2. viewBox="0 0 100 100"。
3. 2-4 个颜色（十六进制）。
4. 用简单几何形状（圆/矩形/路径）表达该词的词义或词根画面。
5. 只输出 JSON 数组：[{{"word": "单词", "svg": "<svg>...</svg>"}}, ...]，svg 字段是完整 SVG 代码字符串（不含换行）。
"""

SYSTEM = (
    "你是英语词汇学专家，精通词根词缀构词法与「真实英语交流」高频词统计。"
    "你只输出严格 JSON，不输出任何解释、markdown 或多余文字。"
)

BATCH_PROMPT = """请生成 {count} 个真实英语交流中最常用的英语单词，频率排名从第 {start} 名到第 {end} 名。

硬性要求：
1. 只选真实口语/工作/生活交流中的高频词，禁止学术生僻词、专有名词、缩写。
2. word 必须是**单个英语单词**，禁止短语/词组。
3. 每个词给出完整字段，严格按下方 JSON 数组输出。

【词根规则——最重要】只允许使用以下标准词根词缀表，严禁编造表外词根：
词根：{root_table}
前缀：{prefix_table}
后缀：{suffix_table}
- 单词的 root 必须来自上表；表内没有对应词根的，root 用 null（宁可不拆，不要伪词根）。
- 功能词（冠词/介词/连词/代词）root 一律 null。

4. breakdown 是**结构化拆解**（简洁客观，不编故事）："前缀(含义) + 词根(含义) = 释义"；无词根的填词源简述。
5. image 是**记忆画面**：一个 emoji + 一句话画面描述，把词义与词根/谐音融合成生动可想象的画面。
6. mnemonic 口诀只用于**无词根词**（音形义联想）；有词根的词 mnemonic 可空。
7. etymology 词源故事一句话。
8. difficulty 1-5 整数。
9. word 全小写，彼此不重复。

【严禁重复】以下单词已存在于词库，**绝对不要再次生成**：
{avoid}

字段定义：
- word: 单词（小写）
- ipa: 英式音标（/.../ 格式）
- zh: 中文释义（最常用 1-2 个义项）
- pos: 词性（如 v./n./adj./adv./prep.）
- freq: 频率排名（本区间内唯一，连续）
- example: 真实交流场景例句（口语化）
- example_zh: 例句中文翻译
- root: 词根（必须来自词根表），无则 null
- root_meaning: 词根含义，无则 null
- prefix: 前缀（必须来自前缀表），无则 null
- suffix: 后缀（必须来自后缀表），无则 null
- breakdown: 结构化拆解
- image: 记忆画面（emoji + 一句话画面描述）
- mnemonic: 记忆口诀（仅无词根词需填，有词根词可空）
- etymology: 词源故事（一句话）
- difficulty: 1-5 整数

直接输出 JSON 数组（不要 ```json 包裹）："""

SCENE_PROMPT = """请生成 {count} 个「{scene_zh}」场景中最常用的英语口语单词。

硬性要求：
1. 只选该场景真实对话里最常用的词（动词/名词/形容词为主），禁止学术生僻词、专有名词、缩写。
2. word 必须是**单个英语单词**，禁止短语/词组。
3. 每个词给出完整字段，严格按下方 JSON 数组输出。

【词根规则——最重要】只允许使用以下标准词根词缀表，严禁编造表外词根：
词根：{root_table}
前缀：{prefix_table}
后缀：{suffix_table}
- 单词的 root 必须来自上表；表内没有对应词根的，root 用 null（宁可不拆，不要伪词根）。
- 功能词（冠词/介词/连词/代词）root 一律 null。

4. breakdown 是**结构化拆解**（简洁客观，不编故事）："前缀(含义) + 词根(含义) = 释义"；无词根的填词源简述。
5. image 是**记忆画面**：一个 emoji + 一句话画面描述，把词义与词根/谐音融合成生动可想象的画面；有词根的优先用词根构词画面。
6. mnemonic 口诀只用于**无词根词**（音形义联想）；有词根的词 mnemonic 可填极简一句话或空。
7. etymology 词源故事一句话。
8. difficulty 1-5 整数。
9. word 全小写，彼此不重复。

【严禁重复】以下单词已存在于词库，**绝对不要再次生成**：
{avoid}

字段定义：
- word: 单词（小写）
- ipa: 英式音标（/.../ 格式）
- zh: 中文释义（最常用 1-2 个义项）
- pos: 词性（如 v./n./adj./adv./prep.）
- freq: 本场景内常用度（1-{count} 整数，1=最常用）
- example: 该场景下的真实对话例句（口语化）
- example_zh: 例句中文翻译
- root: 词根（必须来自词根表），无则 null
- root_meaning: 词根含义，无则 null
- prefix: 前缀（必须来自前缀表），无则 null
- suffix: 后缀（必须来自后缀表），无则 null
- breakdown: 结构化拆解（如 "in-（向内）+ spect（看）= 向内看 → 检查"）
- image: 记忆画面（emoji + 一句话画面描述）
- mnemonic: 记忆口诀（仅无词根词需填，有词根词可空）
- etymology: 词源故事（一句话）
- difficulty: 1-5 整数

直接输出 JSON 数组（不要 ```json 包裹）："""


WORDFILL_PROMPT = """请为下面列出的每个英语单词生成完整学习字段。

单词列表（共 {count} 个，逐个输出，勿漏勿增）：
{words}

硬性要求：
1. word 必须与给定单词**完全一致**（小写）。
2. 每个词给出完整字段，严格按下方 JSON 数组输出。

【词根规则——最重要】只允许使用以下标准词根词缀表，严禁编造表外词根：
词根：{root_table}
前缀：{prefix_table}
后缀：{suffix_table}
- 单词的 root 必须来自上表；表内没有对应词根的，root 用 null（宁可不拆，不要伪词根）。
- 功能词（冠词/介词/连词/代词）root 一律 null。

4. breakdown 是**结构化拆解**（简洁客观，不编故事）："前缀(含义) + 词根(含义) = 释义"；无词根的填词源简述。
5. image 是**记忆画面**：一个 emoji + 一句话画面描述，把词义与词根/谐音融合成生动可想象的画面。
6. mnemonic 口诀只用于**无词根词**（音形义联想）；有词根词可空。
7. etymology 词源故事一句话。
8. difficulty 1-5 整数。

字段定义：
- word: 单词（小写，与给定一致）
- ipa: 英式音标（/.../ 格式）
- zh: 中文释义（最常用 1-2 个义项）
- pos: 词性（如 v./n./adj./adv./prep.）
- freq: 忽略（用 0 占位）
- example: 真实交流场景例句（口语化）
- example_zh: 例句中文翻译
- root: 词根（必须来自词根表），无则 null
- root_meaning: 词根含义，无则 null
- prefix: 前缀（必须来自前缀表），无则 null
- suffix: 后缀（必须来自后缀表），无则 null
- breakdown: 结构化拆解
- image: 记忆画面（emoji + 一句话画面描述）
- mnemonic: 记忆口诀（仅无词根词需填，有词根词可空）
- etymology: 词源故事（一句话）
- difficulty: 1-5 整数

直接输出 JSON 数组（不要 ```json 包裹）："""


def _clean_json(text: str) -> str:
    """剥掉可能的 markdown 代码围栏，截取首个 [ 到末个 ]。"""
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    start = text.find("[")
    end = text.rfind("]")
    if start == -1 or end == -1 or end <= start:
        return ""
    return text[start:end + 1]


def _norm(v, field: str):
    if v is None:
        return None
    if isinstance(v, str):
        v = v.strip()
        if field in ("root", "prefix", "suffix") and v.lower() in ("", "none", "null"):
            return None
        return v
    return v


def validate_word(w: dict) -> str | None:
    """返回错误描述；None 表示合法。"""
    if not isinstance(w, dict):
        return "非对象"
    for f in WORD_FIELDS:
        if f not in w:
            return f"缺字段 {f}"
    word = str(w.get("word") or "").strip().lower()
    if not re.fullmatch(r"[a-z][a-z'\-]*", word):
        return f"非法单词 {word!r}"
    if not str(w.get("ipa") or "").startswith("/"):
        return "音标格式错"
    if not str(w.get("zh") or "").strip():
        return "中文释义空"
    if not str(w.get("example") or "").strip():
        return "例句空"
    if not str(w.get("etymology") or "").strip():
        return "词源空"
    try:
        diff = int(w.get("difficulty"))
        if not 1 <= diff <= 5:
            return "difficulty 越界"
    except (TypeError, ValueError):
        return "difficulty 非整数"
    return None


def normalize_word(w: dict, freq: int) -> dict:
    out = {}
    for f in WORD_FIELDS:
        out[f] = _norm(w.get(f), f)
    out["word"] = str(out["word"] or "").strip().lower()
    out["freq"] = freq
    out["difficulty"] = int(out["difficulty"])
    return out


async def generate_batch(client: LLMClient, start: int, count: int,
                         sem: asyncio.Semaphore,
                         avoid_words: list[str] | None = None) -> list[dict]:
    avoid = ", ".join(avoid_words or []) or "（无）"
    prompt = BATCH_PROMPT.format(count=count, start=start, end=start + count - 1,
                                 avoid=avoid, root_table=ROOT_TABLE,
                                 prefix_table=PREFIX_TABLE, suffix_table=SUFFIX_TABLE)
    async with sem:
        text = await client.chat(
            [{"role": "system", "content": SYSTEM},
             {"role": "user", "content": prompt}],
            temperature=0.4, max_tokens=12000,
        )
    cleaned = _clean_json(text)
    if not cleaned:
        raise RuntimeError(f"batch[{start}] 返回无 JSON：{text[:200]!r}")
    try:
        items = json.loads(cleaned)
    except json.JSONDecodeError as e:
        raise RuntimeError(f"batch[{start}] JSON 解析失败：{e} | {cleaned[:200]!r}")
    if not isinstance(items, list) or len(items) != count:
        raise RuntimeError(f"batch[{start}] 词数 {len(items) if isinstance(items, list) else '?'} != {count}")

    out = []
    seen = set()
    for i, it in enumerate(items):
        err = validate_word(it)
        if err:
            # 内容不合格（短语/字段空等）：丢弃该词，不整体失败
            continue
        w = normalize_word(it, start + i)
        if w["word"] in seen:
            # 批次内重复：丢弃该词
            continue
        seen.add(w["word"])
        out.append(w)
    # 合格词过少才整体重试（<60%），否则接受少量丢弃
    if len(out) < count * 0.6:
        raise RuntimeError(f"batch[{start}] 合格词过少 {len(out)}/{count}")
    return out


async def generate_scene_batch(client: LLMClient, scene_key: str, scene_zh: str,
                               count: int, avoid_words: list[str],
                               sem: asyncio.Semaphore) -> list[dict]:
    """按场景生成口语词，每词带 scene 标签。"""
    avoid = ", ".join(avoid_words or []) or "（无）"
    prompt = SCENE_PROMPT.format(scene=scene_key, scene_zh=scene_zh,
                                 count=count, avoid=avoid,
                                 root_table=ROOT_TABLE,
                                 prefix_table=PREFIX_TABLE,
                                 suffix_table=SUFFIX_TABLE)
    async with sem:
        text = await client.chat(
            [{"role": "system", "content": SYSTEM},
             {"role": "user", "content": prompt}],
            temperature=0.4, max_tokens=12000,
        )
    cleaned = _clean_json(text)
    if not cleaned:
        raise RuntimeError(f"scene[{scene_key}] 返回无 JSON：{text[:200]!r}")
    try:
        items = json.loads(cleaned)
    except json.JSONDecodeError as e:
        raise RuntimeError(f"scene[{scene_key}] JSON 解析失败：{e}")
    if not isinstance(items, list):
        raise RuntimeError(f"scene[{scene_key}] 非数组")

    out = []
    seen = set()
    for i, it in enumerate(items):
        err = validate_word(it)
        if err:
            continue
        w = normalize_word(it, 1)   # freq 占位，合并后统一重新编号
        if w["word"] in seen:
            continue
        seen.add(w["word"])
        w["scene"] = scene_key
        out.append(w)
    return out


async def generate_wordfill_batch(client: LLMClient, words: list[str],
                                  sem: asyncio.Semaphore) -> list[dict]:
    """为给定词表批量填充学习字段（词形来自权威词表，LLM 只填主观字段）。"""
    word_list = ", ".join(words)
    prompt = WORDFILL_PROMPT.format(count=len(words), words=word_list,
                                    root_table=ROOT_TABLE,
                                    prefix_table=PREFIX_TABLE,
                                    suffix_table=SUFFIX_TABLE)
    async with sem:
        text = await client.chat(
            [{"role": "system", "content": SYSTEM},
             {"role": "user", "content": prompt}],
            temperature=0.4, max_tokens=12000,
        )
    cleaned = _clean_json(text)
    if not cleaned:
        raise RuntimeError(f"wordfill 返回无 JSON：{text[:200]!r}")
    try:
        items = json.loads(cleaned)
    except json.JSONDecodeError as e:
        raise RuntimeError(f"wordfill JSON 解析失败：{e}")
    if not isinstance(items, list):
        raise RuntimeError("wordfill 非数组")

    want = set(words)
    out = []
    seen = set()
    for it in items:
        if not isinstance(it, dict):
            continue
        w = str(it.get("word") or "").strip().lower()
        if w not in want or w in seen:
            continue
        err = validate_word(it)
        if err:
            continue
        nw = normalize_word(it, 0)   # freq 占位，合并后统一编号
        nw["word"] = w
        seen.add(w)
        out.append(nw)
    if len(out) < len(words) * 0.6:
        raise RuntimeError(f"wordfill 合格过少 {len(out)}/{len(words)}")
    return out


def _entry_desc(w: dict) -> str:
    parts = [str(w.get("word") or "")]
    if w.get("zh"):
        parts.append(f"（{w['zh']}）")
    if w.get("breakdown"):
        parts.append(f"拆解: {w['breakdown']}")
    elif w.get("image"):
        parts.append(f"画面: {w['image']}")
    return " ".join(parts)


async def generate_svg_batch(client: LLMClient, entries: list[dict],
                             sem: asyncio.Semaphore) -> dict[str, str]:
    """为一批词生成 SVG 联想图标（word -> svg 代码）。"""
    words = "\n".join(_entry_desc(w) for w in entries)
    prompt = SVG_PROMPT.format(words=words)
    async with sem:
        text = await client.chat(
            [{"role": "system", "content": "你是图标设计师，擅长生成简洁的扁平 SVG 联想图标。"},
             {"role": "user", "content": prompt}],
            temperature=0.5, max_tokens=15000,
        )
    cleaned = _clean_json(text)
    if not cleaned:
        raise RuntimeError(f"SVG 返回无 JSON：{text[:150]!r}")
    try:
        items = json.loads(cleaned)
    except json.JSONDecodeError as e:
        raise RuntimeError(f"SVG JSON 解析失败：{e}")
    if not isinstance(items, list):
        raise RuntimeError("SVG 非数组")
    out: dict[str, str] = {}
    for it in items:
        if not isinstance(it, dict):
            continue
        w = str(it.get("word") or "").strip().lower()
        svg = str(it.get("svg") or "").strip()
        if w and svg.startswith("<svg"):
            out[w] = svg
    return out


def renumber_freq(items: list[dict]) -> list[dict]:
    """按词根家族顺序重新编号 freq（= 学习推进顺序：大家族优先、家族内高频优先）。"""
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
    for i, w in enumerate(ordered, 1):
        w["freq"] = i
    return ordered


def load_existing() -> list[dict]:
    if WORDS_PATH.exists():
        try:
            data = json.loads(WORDS_PATH.read_text(encoding="utf-8"))
            if isinstance(data, list):
                return data
        except (json.JSONDecodeError, OSError):
            pass
    return []


def save_words(items: list[dict]) -> None:
    items.sort(key=lambda x: int(x.get("freq") or 0))
    WORDS_PATH.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")


def build_roots(items: list[dict]) -> list[dict]:
    by_root: dict[str, list[dict]] = defaultdict(list)
    for w in items:
        r = (w.get("root") or "").strip().lower()
        if r:
            by_root[r].append(w)
    roots = []
    for root, ws in sorted(by_root.items()):
        roots.append({
            "root": root,
            "meaning": ws[0].get("root_meaning") or "",
            "family": sorted(w["word"] for w in ws),
            "examples": " / ".join(f"{w['word']}({w['zh']})" for w in ws[:6]),
        })
    roots.sort(key=lambda r: -len(r["family"]))
    return roots


def finalize(items: list[dict]) -> None:
    """按 freq 排序落盘 + 重建词根库 + 打印统计。"""
    items.sort(key=lambda x: int(x.get("freq") or 0))
    save_words(items)
    roots = build_roots(items)
    ROOTS_PATH.write_text(json.dumps(roots, ensure_ascii=False, indent=2), encoding="utf-8")
    rooted = sum(1 for w in items if w.get("root"))
    print(f"[generate_vocab] 词库 {len(items)} 词 | 词根 {len(roots)} 个 | "
          f"有词根归属 {rooted} 词（{rooted * 100 // max(1, len(items))}%）")
    print(f"[generate_vocab] 产出：{WORDS_PATH} / {ROOTS_PATH}")


async def _run_scene(client: LLMClient, args, sem: asyncio.Semaphore) -> int:
    """场景模式：按 24 场景生成口语词（日常够用），带 scene 标签，混排推进。"""
    existing = load_existing()
    for w in existing:
        w.setdefault("scene", "general")

    word_map = {w["word"]: w for w in existing}
    print(f"[generate_vocab] scene 模式：{len(SCENES)} 场景 × 每场景 {args.scene_count} 词，现有 {len(existing)} 词")

    scene_items = list(SCENES.items())
    if getattr(args, "only", ""):
        scene_items = [(k, v) for k, v in scene_items if k == args.only]
    remaining = scene_items[:]
    round_no = 0
    while remaining:
        round_no += 1
        batch_round = remaining[:args.concurrency]
        remaining = remaining[args.concurrency:]

        async def gen_one(sk: str, szh: str):
            for attempt in range(1, args.retries + 1):
                try:
                    batch = await generate_scene_batch(
                        client, sk, szh, args.scene_count, list(word_map.keys()), sem)
                    return sk, batch, None
                except Exception as e:  # noqa: BLE001
                    print(f"[generate_vocab] scene[{sk}] 第 {attempt} 次失败：{e}", file=sys.stderr)
                    await asyncio.sleep(2 * attempt)
            return sk, [], "重试耗尽"

        results = await asyncio.gather(*[gen_one(sk, szh) for sk, szh in batch_round])
        for sk, batch, err in results:
            if err:
                print(f"[generate_vocab] scene[{sk}] 跳过：{err}", file=sys.stderr)
                continue
            added = 0
            for w in batch:
                if w["word"] in word_map:
                    ew = word_map[w["word"]]
                    if ew.get("scene") in (None, "general"):
                        ew["scene"] = sk
                else:
                    word_map[w["word"]] = w
                    existing.append(w)
                    added += 1
            print(f"[generate_vocab] scene[{sk}] 完成：新增 {added}，累计 {len(existing)} 词")
        save_words(existing)
        print(f"[generate_vocab] 第 {round_no} 轮完成")

    # 重新编号 freq（词根家族学习顺序 = 混排推进），重建词根库
    items = renumber_freq(existing)
    finalize(items)

    from collections import Counter
    dist = Counter(w.get("scene") or "general" for w in items)
    specific = sum(v for k, v in dist.items() if k != "general")
    print(f"[generate_vocab] 场景覆盖：general {dist.get('general', 0)} + 具体场景 {specific}（{len(dist)} 类）")
    return 0


async def _run_wordlist(client: LLMClient, args, sem: asyncio.Semaphore) -> int:
    """权威词表模式：读词表 → 去重（保留顺序）→ 批量填字段。"""
    list_path = Path(args.list)
    if not list_path.exists():
        print(f"[wordlist] 词表不存在：{list_path}", file=sys.stderr)
        return 2
    ordered: list[str] = []
    seen: set[str] = set()
    for line in list_path.read_text(encoding="utf-8").splitlines():
        w = line.strip().lower()
        if w and w not in seen:
            seen.add(w)
            ordered.append(w)
    if getattr(args, "limit", 0):
        ordered = ordered[: args.limit]

    existing = load_existing()
    have = {w["word"] for w in existing}
    todo = [w for w in ordered if w not in have]
    print(f"[wordlist] 词表 {len(ordered)} 词，现有 {len(existing)}，待填 {len(todo)}")
    if not todo:
        print("[wordlist] 无待填词，跳过")
        return 0

    fill_batch = 20
    batches = [todo[i:i + fill_batch] for i in range(0, len(todo), fill_batch)]
    remaining = batches[:]
    round_no = 0
    while remaining:
        round_no += 1
        batch_round = remaining[: args.concurrency]
        remaining = remaining[args.concurrency:]

        async def gen_one(ws):
            for attempt in range(1, args.retries + 1):
                try:
                    return await generate_wordfill_batch(client, ws, sem), None
                except Exception as e:  # noqa: BLE001
                    print(f"[wordlist] 批次失败：{e}", file=sys.stderr)
                    await asyncio.sleep(2 * attempt)
            return [], "重试耗尽"

        results = await asyncio.gather(*[gen_one(b) for b in batch_round])
        for batch, err in results:
            if err:
                print(f"[wordlist] 跳过一批：{err}", file=sys.stderr)
                continue
            for w in batch:
                if w["word"] in have:
                    continue
                have.add(w["word"])
                existing.append(w)
        save_words(existing)
        print(f"[wordlist] 第 {round_no} 轮完成，累计 {len(existing)} 词")

    items = renumber_freq(existing)
    finalize(items)
    return 0


async def _run_svg(client: LLMClient, args, sem: asyncio.Semaphore) -> int:
    """为词库每个词生成 SVG 联想图标，存 svgs.json。"""
    entries = load_existing()
    existing_svgs: dict[str, str] = {}
    if SVGS_PATH.exists():
        try:
            data = json.loads(SVGS_PATH.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                existing_svgs = data
        except Exception:
            pass
    todo = [w for w in entries if w.get("word") not in existing_svgs]
    print(f"[svg] 模式：{len(entries)} 词，已有 {len(existing_svgs)} SVG，待生成 {len(todo)}")
    if not todo:
        print("[svg] 全部完成，跳过")
        return 0

    svg_batch = 15
    batches = [todo[i:i + svg_batch] for i in range(0, len(todo), svg_batch)]
    remaining = batches[:]
    round_no = 0
    while remaining:
        round_no += 1
        batch_round = remaining[:args.concurrency]
        remaining = remaining[args.concurrency:]

        async def gen_one(batch_entries):
            for attempt in range(1, args.retries + 1):
                try:
                    return await generate_svg_batch(client, batch_entries, sem), None
                except Exception as e:  # noqa: BLE001
                    print(f"[svg] 批次失败：{e}", file=sys.stderr)
                    await asyncio.sleep(2 * attempt)
            return {}, "重试耗尽"

        results = await asyncio.gather(*[gen_one(b) for b in batch_round])
        for svgs, err in results:
            if err:
                print(f"[svg] 跳过一批：{err}", file=sys.stderr)
                continue
            existing_svgs.update(svgs)
        SVGS_PATH.write_text(json.dumps(existing_svgs, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"[svg] 第 {round_no} 轮完成，已有 {len(existing_svgs)} SVG")

    print(f"[svg] 完成：{len(existing_svgs)}/{len(entries)} 词有 SVG，产出 {SVGS_PATH}")
    return 0


async def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["freq", "scene", "svg", "wordlist"], default="freq",
                    help="freq=按频率生成；scene=按 24 场景生成；svg=为词库生成 SVG 联想图；wordlist=按权威词表填字段")
    ap.add_argument("--total", type=int, default=3000)
    ap.add_argument("--batch", type=int, default=50)
    ap.add_argument("--list", default="",
                    help="wordlist 模式：权威词表文件路径（每行一个单词）")
    ap.add_argument("--limit", type=int, default=0,
                    help="wordlist 模式：最多处理前 N 个待填词（0=全部）")
    ap.add_argument("--scene-count", type=int, default=60,
                    help="scene 模式下每场景生成词数")
    ap.add_argument("--only", default="",
                    help="scene 模式下只生成指定场景（key，如 general）")
    ap.add_argument("--concurrency", type=int, default=3)
    ap.add_argument("--retries", type=int, default=3)
    args = ap.parse_args()

    # 配置文件与画像同目录：app/backend/data/env.config.json
    data_dir = ROOT / "app" / "backend" / "data"
    cfg_path = config_path(data_dir)
    cfg = load_config(data_dir)
    if not (cfg.llm.base_url and cfg.llm.model and cfg.llm.api_key):
        print(f"[generate_vocab] 未配置 LLM（检查 {cfg_path} 或 OPENAI_* 环境变量），退出", file=sys.stderr)
        return 2
    client = LLMClient(cfg.llm)
    sem = asyncio.Semaphore(args.concurrency)

    if args.mode == "scene":
        return await _run_scene(client, args, sem)

    if args.mode == "svg":
        return await _run_svg(client, args, sem)

    if args.mode == "wordlist":
        return await _run_wordlist(client, args, sem)

    existing = load_existing()
    have_freqs = {int(w.get("freq") or 0) for w in existing}
    print(f"[generate_vocab] 已存在 {len(existing)} 词，目标 {args.total} 词，批量 {args.batch}")
    todo = []
    for start in range(1, args.total + 1, args.batch):
        count = min(args.batch, args.total - start + 1)
        freqs = set(range(start, start + count))
        if freqs <= have_freqs:
            continue
        todo.append((start, count))

    if not todo:
        print("[generate_vocab] 词库已完整，跳过生成")
    else:
        print(f"[generate_vocab] 待生成 {len(todo)} 批，并发 {args.concurrency}")
        todo_freqs: set[int] = set()
        for start, count in todo:
            todo_freqs.update(range(start, start + count))

        # 已存在词形禁用列表：避免跨批次重复（尤其高频词）
        avoid_set: set[str] = {str(w.get("word") or "").strip().lower() for w in existing}

        async def process_batch(start: int, count: int, avoid: list[str]) -> dict:
            for attempt in range(1, args.retries + 1):
                try:
                    batch = await generate_batch(client, start, count, sem, avoid)
                    return {"start": start, "batch": batch, "ok": True}
                except Exception as e:  # noqa: BLE001
                    print(f"[generate_vocab] batch[{start}] 第 {attempt} 次失败：{e}", file=sys.stderr)
                    await asyncio.sleep(2 * attempt)
            return {"start": start, "batch": [], "ok": False}

        # 轮次并发：每轮完成一批后，把新词形加入 avoid，下一轮避开 → 消除并发批次间的重复
        results: list[dict] = []
        remaining = todo[:]
        round_no = 0
        while remaining:
            round_no += 1
            batch_round = remaining[:args.concurrency]
            remaining = remaining[args.concurrency:]
            round_results = await asyncio.gather(*[
                process_batch(s, c, list(avoid_set)) for s, c in batch_round
            ])
            for r in round_results:
                if r["ok"]:
                    for w in r["batch"]:
                        avoid_set.add(w["word"])
            results.extend(round_results)
            print(f"[generate_vocab] 第 {round_no} 轮完成，已避免 {len(avoid_set)} 词形")

        failed = [r["start"] for r in results if not r["ok"]]
        # 合并：先移除本次要重生成的 freq 区间，再全局去重并入
        existing = [w for w in existing if int(w.get("freq") or 0) not in todo_freqs]
        have = {w["word"] for w in existing}
        merged = 0
        for r in results:
            if not r["ok"]:
                continue
            for w in r["batch"]:
                if w["word"] in have:
                    continue
                have.add(w["word"])
                existing.append(w)
                merged += 1
        save_words(existing)
        print(f"[generate_vocab] 完成 {len(todo) - len(failed)}/{len(todo)} 批，合并 {merged} 词")
        if failed:
            print(f"[generate_vocab] 失败批次（起始 freq）：{failed}，重跑本命令即可补齐", file=sys.stderr)

    items = load_existing()
    items.sort(key=lambda x: int(x.get("freq") or 0))
    save_words(items)

    roots = build_roots(items)
    ROOTS_PATH.write_text(json.dumps(roots, ensure_ascii=False, indent=2), encoding="utf-8")

    rooted = sum(1 for w in items if w.get("root"))
    print(f"[generate_vocab] 词库 {len(items)} 词 | 词根 {len(roots)} 个 | 有词根归属 {rooted} 词（{rooted * 100 // max(1, len(items))}%）")
    print(f"[generate_vocab] 产出：{WORDS_PATH} / {ROOTS_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
