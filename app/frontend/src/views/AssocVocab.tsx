import { FormEvent, useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { api, speak } from "../api";
import { toast } from "../toast";

type SameNear = { word: string; pos?: string; ipa?: string; zh?: string; ex?: string; ex_zh?: string; nuance?: string; diff?: string };
type RootWord = { word: string; zh?: string; pos?: string; ipa?: string; note?: string; ex?: string; ex_zh?: string };
type Root = { affix: string; gloss?: string; words: RootWord[] };
type Entry = {
  word: string; core: string; pos?: string; ipa?: string; hook?: string; scene?: string;
  tags?: string[]; same: SameNear[]; near: SameNear[]; roots: Root[];
  confusables: { word: string; diff: string }[];
  srs?: SrsView[];
};
type SrsView = { word: string; box: number; due: string; new: boolean; due_now: boolean; known: boolean; label: string };
type ListItem = { word: string; core: string; pos?: string; ipa?: string; box: number; due: string; new: boolean; due_now: boolean; known: boolean; label: string };
type CardItem = { tier: string; word: string; pos?: string; ipa?: string; zh?: string; note?: string; noteLab?: string; ex?: string; ex_zh?: string; src?: string; scene?: string };

function shortZh(s: string, max = 10): string {
  const t = String(s || "").replace(/[（(].*$/, "").replace(/[；;].*$/, "").trim();
  return t.length > max ? t.slice(0, max) + "…" : t;
}

function clusterItems(e: Entry): CardItem[] {
  const items: CardItem[] = [{ tier: "head", word: e.word, pos: e.pos, ipa: e.ipa, zh: e.core, note: e.hook || "", noteLab: "记忆锚点", scene: e.scene }];
  (e.same || []).forEach((w) => items.push({ tier: "same", word: w.word, pos: w.pos, ipa: w.ipa, zh: w.zh || "", note: w.nuance || "", noteLab: "何时用", ex: w.ex, ex_zh: w.ex_zh }));
  (e.near || []).forEach((w) => items.push({ tier: "near", word: w.word, pos: w.pos, ipa: w.ipa, zh: w.zh || "", note: w.diff || "", noteLab: "区别", ex: w.ex, ex_zh: w.ex_zh }));
  return items;
}
function rootItems(root: Root): CardItem[] {
  return (root.words || []).map((w) => ({ tier: "root", word: w.word, pos: w.pos, ipa: w.ipa, zh: w.zh || "", note: w.note || root.gloss || "", noteLab: w.note ? "用法" : "词根", ex: w.ex, ex_zh: w.ex_zh, src: root.affix }));
}
const TIER_LABEL: Record<string, string> = { same: "同义 · 可直接替换", near: "近义 · 需要辨异", root: "派生词 · 词根家族", head: "本词 · 中心义" };

function clusterNodes(e: Entry, Wc: number) {
  const Hc = 460;
  const R_IN = { rx: 115, ry: 115 };
  const R_OUT = { rx: 205, ry: 180 };
  const nodes: { word: string; zh: string; tier: string; x: number; y: number }[] = [];
  const place = (list: SameNear[], tier: string, r: { rx: number; ry: number }, start: number) => {
    const n = list.length;
    list.forEach((w, i) => {
      const ang = ((start + (360 / n) * i) * Math.PI) / 180;
      nodes.push({ word: w.word, zh: shortZh(w.zh || ""), tier, x: ((Wc / 2 + r.rx * Math.cos(ang)) / Wc) * 100, y: ((Hc / 2 + r.ry * Math.sin(ang)) / Hc) * 100 });
    });
  };
  place(e.same || [], "same", R_IN, -45);
  place(e.near || [], "near", R_OUT, -90);
  return nodes;
}

export default function AssocVocab() {
  const [entries, setEntries] = useState<ListItem[]>([]);
  const [stats, setStats] = useState<{ total: number; due: number; known: number }>({ total: 0, due: 0, known: 0 });
  const [current, setCurrent] = useState<string>("");
  const [detail, setDetail] = useState<Entry | null>(null);
  const [search, setSearch] = useState("");
  const [mode, setMode] = useState<"learn" | "test">("learn");
  const [genText, setGenText] = useState("");
  const [generating, setGenerating] = useState(false);

  // 弹卡片
  const [card, setCard] = useState<{ items: CardItem[]; idx: number; head: string; kind: string } | null>(null);

  // 自测会话
  const [queue, setQueue] = useState<{ word: string; kind: string; zh: string; ipa?: string; pos?: string; ex?: string; ex_zh?: string }[]>([]);
  const [qi, setQi] = useState(0);
  const [revealed, setRevealed] = useState(false);
  const [dir, setDir] = useState<"zh" | "en">("zh");
  const [forgot, setForgot] = useState(0);

  const mainBox = useRef<HTMLElement>(null);
  const [mapW, setMapW] = useState(700);

  const loadEntries = useCallback(async () => {
    try {
      const r = await api.assocEntries();
      setEntries(r.items || []);
      setStats({ total: r.total || 0, due: r.due || 0, known: r.known || 0 });
      return r.items || [];
    } catch { return []; }
  }, []);

  const select = useCallback(async (word: string) => {
    setCurrent(word);
    setMode("learn");
    try {
      const d = await api.assocDetail(word);
      setDetail(d);
    } catch { setDetail(null); }
  }, []);

  useEffect(() => {
    loadEntries().then((items) => {
      if (items.length) select(items[0].word);
    });
  }, [loadEntries, select]);

  useLayoutEffect(() => {
    const box = mainBox.current;
    if (!box) return;
    const measure = () => setMapW(box.clientWidth || 700);
    measure();
    const ro = new ResizeObserver(measure);
    ro.observe(box);
    return () => ro.disconnect();
  }, []);

  // 键盘：自测 + 弹卡片
  useEffect(() => {
    const onKey = (ev: KeyboardEvent) => {
      if (card) {
        if (ev.key === "Escape") setCard(null);
        else if (ev.key === "ArrowRight") setCard((c) => c && c.idx < c.items.length - 1 ? { ...c, idx: c.idx + 1 } : c);
        else if (ev.key === "ArrowLeft") setCard((c) => c && c.idx > 0 ? { ...c, idx: c.idx - 1 } : c);
        else if (ev.key === " ") { ev.preventDefault(); setCard((c) => { if (c) speak(c.items[c.idx].word, "real"); return c; }); }
        return;
      }
      if (mode !== "test") return;
      if (ev.key === " ") { ev.preventDefault(); if (!revealed) setRevealed(true); }
      else if (/^[1-4]$/.test(ev.key) && revealed) rate(Number(ev.key));
      else if (ev.key === "ArrowLeft" && qi > 0) { setQi(qi - 1); setRevealed(false); }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  const generate = async () => {
    const w = genText.trim();
    if (!w) return;
    setGenerating(true);
    try {
      const r = await api.assocGenerate(w);
      toast(r.existed ? `「${r.entry.word}」已存在，已打开` : `已生成「${r.entry.word}」联想词库`);
      setGenText("");
      await loadEntries();
      select(r.entry.word);
    } catch (e) {
      toast((e as Error).message || "生成失败，请重试");
    } finally { setGenerating(false); }
  };

  const genSubmit = (e: FormEvent) => { e.preventDefault(); generate(); };

  const removeEntry = async (word: string) => {
    if (!window.confirm(`删除词条「${word}」？`)) return;
    try {
      await api.assocDelete(word);
      toast("已删除");
      const items = await loadEntries();
      if (items.length) select(items[0].word);
      else { setCurrent(""); setDetail(null); }
    } catch { toast("删除失败"); }
  };

  const startTest = useCallback(() => {
    if (!detail) return;
    const pool: typeof queue = [{ word: detail.word, kind: "本词", zh: detail.core, ipa: detail.ipa, pos: detail.pos, ex: (detail.same[0] || {}).ex, ex_zh: (detail.same[0] || {}).ex_zh }];
    detail.same.forEach((w) => pool.push({ word: w.word, kind: "同义", zh: w.zh || "", ipa: w.ipa, pos: w.pos, ex: w.ex, ex_zh: w.ex_zh }));
    detail.near.forEach((w) => pool.push({ word: w.word, kind: "近义", zh: w.zh || "", ipa: w.ipa, pos: w.pos, ex: w.ex, ex_zh: w.ex_zh }));
    const seen = new Set<string>();
    const dedup = pool.filter((it) => { const k = it.word.toLowerCase(); if (seen.has(k)) return false; seen.add(k); return true; });
    setQueue(dedup); setQi(0); setRevealed(false); setForgot(0); setDir("zh");
    setMode("test");
  }, [detail]);

  const rate = async (r: number) => {
    const it = queue[qi];
    if (!it) return;
    if (r === 1) setForgot((f) => f + 1);
    try { await api.assocReview(it.word, r); } catch { /* 忽略 */ }
    if (qi + 1 >= queue.length) {
      // 本轮完成：刷新列表 + 详情（SRS 变了）
      setQi(qi + 1);
      await loadEntries();
      if (current) select(current);
    } else {
      setQi(qi + 1);
      setRevealed(false);
    }
  };

  const filtered = entries.filter((e) => {
    if (!search.trim()) return true;
    const q = search.trim().toLowerCase();
    return (e.word + " " + e.core).toLowerCase().includes(q);
  });

  const narrow = mapW < 560;

  const renderMap = (e: Entry) => {
    const same = e.same || [], near = e.near || [];
    if (same.length + near.length < 2) return null;
    const nodes = clusterNodes(e, mapW);
    if (narrow) {
      const row = (list: SameNear[], tier: string, tag: string) => list.length ? (
        <div className={`amap-mrow ${tier}`}>
          <span className="amap-mtag">{tag}</span>
          {list.map((w) => (
            <button key={w.word} className={`achip ${tier}`} onClick={() => openCard(clusterItems(e), e, "cluster", w.word)}>
              <b>{w.word}</b><i>{shortZh(w.zh || "")}</i>
            </button>
          ))}
        </div>
      ) : null;
      return (
        <div className="amap narrow">
          <button className="achip center" onClick={() => openCard(clusterItems(e), e, "cluster")} data-w={e.word}>
            <b>{e.word}</b><i>{shortZh(e.core)}</i>
          </button>
          {row(same, "same", "同 义 · 可直接替换")}
          {row(near, "near", "近 义 · 需要辨异")}
        </div>
      );
    }
    const rings = [
      { r: { rx: 115, ry: 115 }, color: "var(--green)", dash: "" },
      { r: { rx: 205, ry: 180 }, color: "var(--amber)", dash: "5 6" },
    ].map((k, i) => (
      <ellipse key={i} cx="50" cy="50" rx={((k.r.rx / mapW) * 100).toFixed(2)} ry={((k.r.ry / 460) * 100).toFixed(2)}
        fill="none" stroke={k.color} strokeOpacity=".15" strokeDasharray={k.dash} vectorEffect="non-scaling-stroke" />
    ));
    const lines = nodes.map((n, i) => (
      <line key={i} x1="50" y1="50" x2={n.x.toFixed(2)} y2={n.y.toFixed(2)} vectorEffect="non-scaling-stroke"
        stroke={n.tier === "same" ? "var(--green)" : "var(--amber)"} strokeOpacity=".4" strokeDasharray={n.tier === "near" ? "4 4" : ""} />
    ));
    return (
      <div className="amap">
        <svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">{rings}{lines}</svg>
        <button className="achip center" onClick={() => openCard(clusterItems(e), e, "cluster")} data-w={e.word}>
          <b>{e.word}</b><i>{shortZh(e.core)}</i>
        </button>
        {nodes.map((n, i) => (
          <button key={i} className={`achip ${n.tier}`} style={{ left: `${n.x}%`, top: `${n.y}%` }}
            onClick={() => openCard(clusterItems(e), e, "cluster", n.word)} data-w={n.word}>
            <b>{n.word}</b><i>{n.zh}</i>
          </button>
        ))}
      </div>
    );
  };

  const openCard = (items: CardItem[], e: Entry, kind: string, anchorWord?: string) => {
    let idx = 0;
    if (anchorWord) {
      const at = items.findIndex((x) => x.word.toLowerCase() === anchorWord.toLowerCase());
      if (at >= 0) idx = at;
    }
    setCard({ items, idx, head: e.word, kind });
    speak(items[idx].word, "real");
  };

  const openRootCard = (root: Root, e: Entry, anchorWord?: string) => {
    const items = rootItems(root);
    let idx = 0;
    if (anchorWord) {
      const at = items.findIndex((x) => x.word.toLowerCase() === anchorWord.toLowerCase());
      if (at >= 0) idx = at;
    }
    setCard({ items, idx, head: root.affix, kind: "root" });
    speak(items[idx].word, "real");
  };

  const renderRoots = (e: Entry) => {
    if (!(e.roots || []).length) return null;
    return (
      <section className="ablock">
        <div className="ablock-head"><h3><span className="anum">⌁</span>词根 · 一个词根带出一串</h3><small>中心是词根，旁边是派生词；点派生词听发音</small></div>
        <div className="arootmaps">
          {(e.roots || []).map((r, i) => {
            const words = r.words || [];
            const head = <div className="achip rootc"><b>{r.affix}</b>{r.gloss ? <i>{r.gloss}</i> : null}</div>;
            const leaf = (w: RootWord) => (
              <button key={w.word} className="achip leaf" onClick={() => openRootCard(r, e, w.word)}>
                <b>{w.word}</b>{w.zh ? <i>{shortZh(w.zh, 18)}</i> : null}
              </button>
            );
            if (narrow) {
              return (
                <div key={i} className="arootstar narrow">
                  {head}
                  <div className="amap-mrow"><span className="amap-mtag">构 词</span>{words.map(leaf)}</div>
                </div>
              );
            }
            const mid = Math.ceil(words.length / 2);
            return (
              <div key={i} className="arootstar">
                <div className="wing left">{words.slice(0, mid).map(leaf)}</div>
                {head}
                <div className="wing right">{words.slice(mid).map(leaf)}</div>
              </div>
            );
          })}
        </div>
      </section>
    );
  };

  const renderLearn = () => {
    if (!detail) {
      return (
        <div className="aempty">
          <h2>还没有词条</h2>
          <p>在左下角输入一个英文单词，就能生成第一个联想记忆簇。</p>
        </div>
      );
    }
    const e = detail;
    const st = (e.srs || []).find((s) => s.word === e.word);
    return (
      <div className="aentry">
        <div className="ahero">
          <div>
            <div className="aheadline">
              <h2>{e.word}</h2>
              {e.pos ? <span className="apos">{e.pos}</span> : null}
              {e.ipa ? <span className="aipa">{e.ipa}</span> : null}
              <button className="aspeak" onClick={() => speak(e.word, "real")} title="朗读">◍ 读</button>
            </div>
            <p className="acore">{e.core}</p>
            <div className="atags">{(e.tags || []).map((t) => <span key={t} className="atag">{t}</span>)}</div>
          </div>
          <div className="aanchor">
            <div className="aalab">记 忆 锚 点</div>
            <p className="ahook">{e.hook || ""}</p>
            {e.scene ? <p className="ascene">{e.scene}</p> : null}
          </div>
        </div>

        {(e.same.length + e.near.length >= 2) && (
          <section className="ablock amap-block">
            <div className="ablock-head">
              <h3><span className="anum">◎</span>词簇地图</h3>
              <small>{narrow ? "上面是同义（能直接替换），下面是近义（必须先辨异）" : "内圈＝能直接换着用，外圈＝必须先辨异"}</small>
              <span className="asp" />
            </div>
            <div>{renderMap(e)}</div>
          </section>
        )}

        {renderRoots(e)}

        {(e.confusables || []).length > 0 && (
          <section className="ablock">
            <div className="ablock-head"><h3><span className="anum">≠</span>易混 · 一个字母之差</h3><small>混淆是遗忘的入口，先把它们分开</small></div>
            <table className="aconf">
              <tbody>
                {e.confusables.map((c) => (
                  <tr key={c.word}>
                    <td><button className="aconf-word" onClick={() => speak(c.word, "real")}>{c.word}</button></td>
                    <td>{c.diff}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>
        )}

        <div className="aentry-foot">
          <span><b>复习节奏</b> 1 · 2 · 4 · 8 · 16 天</span>
          <span><b>状态</b> {st?.label || "还没开始自测"}</span>
          <span><b>簇内</b> {e.same.length + e.near.length} 个关联词</span>
          <button className="adel" onClick={() => removeEntry(e.word)}>删除词条</button>
        </div>
        <div className="aentry-nav">
          <button className="btn primary" onClick={startTest}>就这个词簇自测 →</button>
        </div>
      </div>
    );
  };

  const renderTest = () => {
    if (!detail) return <div className="aempty"><h2>先添加词条</h2></div>;
    if (queue.length === 0) {
      return (
        <div className="aempty">
          <h2>准备自测</h2>
          <p>就当前词簇（主词 + 同义 + 近义）进行闪卡自测。</p>
          <button className="btn primary" onClick={startTest}>开始自测</button>
        </div>
      );
    }
    if (qi >= queue.length) {
      return (
        <div className="adone">
          <h3>本轮完成</h3>
          <p>复习 {queue.length} 个词，标记「忘了」 {forgot} 个。忘了的词已回到第 1 盒，明天会再出现。</p>
          <button className="btn" onClick={() => { setMode("learn"); }}>返回学习</button>
          <button className="btn ghost" onClick={startTest}>再练一轮</button>
        </div>
      );
    }
    const it = queue[qi];
    const zhFirst = dir === "zh";
    const prompt = zhFirst ? it.zh : it.word;
    const extra = zhFirst ? (it.pos || "") + " · 想它的英文" : (it.ipa || "");
    const cue = zhFirst ? "" : it.word.replace(/[a-z]/gi, (c, i) => (i === 0 ? c.toUpperCase() : "·"));
    return (
      <div className="aflash-wrap">
        <div className="aqbar">
          <span>{qi + 1} / {queue.length}</span>
          <div className="abar"><i style={{ width: `${Math.round((qi / queue.length) * 100)}%` }} /></div>
          <button className="adir" onClick={() => setDir(dir === "zh" ? "en" : "zh")}>{zhFirst ? "中 → 英" : "英 → 中"} 切换</button>
        </div>
        <div className={`aflash ${revealed ? "revealed" : ""}`}>
          <div className="akind">{it.kind}</div>
          <p className="aprompt">{prompt}<small>{extra}</small></p>
          {!revealed && cue && <div className="acue">{cue}</div>}
          <div className="aanswer">
            <div className="aw">{it.word} <button className="aspeak" onClick={() => speak(it.word, "real")}>◍</button></div>
            <div className="azh">{it.zh}</div>
            {it.ex ? <div className="aex"><button className="aspeak" onClick={() => speak(it.ex!, "real")}>读</button>{it.ex}{it.ex_zh ? <span>{it.ex_zh}</span> : null}</div> : null}
          </div>
          {!revealed && <button className="areveal" onClick={() => setRevealed(true)}>想好了，看答案（空格）</button>}
        </div>
        <div className={`arates ${revealed ? "ready" : ""}`}>
          <button data-r={1} onClick={() => rate(1)}><b>忘了</b><i>1</i></button>
          <button data-r={2} onClick={() => rate(2)}><b>模糊</b><i>2</i></button>
          <button data-r={3} onClick={() => rate(3)}><b>记得</b><i>3</i></button>
          <button data-r={4} onClick={() => rate(4)}><b>秒答</b><i>4</i></button>
        </div>
        <div className="akbd"><kbd>空格</kbd> 看答案　<kbd>1</kbd>–<kbd>4</kbd> 打分　<kbd>←</kbd> 上一个</div>
      </div>
    );
  };

  const ci = card ? card.items[card.idx] : null;

  return (
    <div className="assoc">
      <main className="assoc-main" ref={mainBox}>
        <div className="assoc-topbar">
          <button className={`amode ${mode === "learn" ? "on" : ""}`} onClick={() => setMode("learn")}>学习</button>
          <button className={`amode ${mode === "test" ? "on" : ""}`} onClick={() => { if (detail) startTest(); }}>自测</button>
          <div className="asp" />
          <span className="ahint">{mode === "test" ? "先回忆，再翻面；按记忆难度打分" : "◎ 词簇地图 · ⌁ 词根 · ≠ 易混"}</span>
        </div>
        {mode === "learn" ? renderLearn() : renderTest()}
      </main>

      <aside className="assoc-rail">
        <div className="assoc-brand">联想词库<span>ASSOCIATIVE VOCAB</span></div>
        <div className="assoc-stats">
          <div><b>{stats.total}</b> 词条</div>
          <div><b>{stats.due}</b> 待复习</div>
          <div><b>{stats.known}</b> 已掌握</div>
        </div>
        <input className="assoc-search" type="search" placeholder="搜英文 / 中文含义" value={search} onChange={(e) => setSearch(e.target.value)} />
        <ul className="assoc-list">
          {filtered.length === 0 && <li className="assoc-empty">没有匹配的词条。</li>}
          {filtered.map((e) => (
            <li key={e.word} className={e.word === current ? "on" : ""} onClick={() => select(e.word)}>
              <span className={`adot ${e.known ? "ok" : e.box >= 1 ? "b1" : ""}`} />
              <span className="aw">{e.word}</span>
              <span className="ac">{shortZh(e.core, 12)}</span>
            </li>
          ))}
        </ul>
        <form className="assoc-gen" onSubmit={genSubmit}>
          <input placeholder="输入英文单词生成" value={genText} onChange={(e) => setGenText(e.target.value)} disabled={generating} />
          <button className="btn primary sm" type="submit" disabled={generating || !genText.trim()}>{generating ? "生成中…" : "生成"}</button>
        </form>
      </aside>

      {card && ci && (
        <div className="amodal" onClick={(e) => { if (e.target === e.currentTarget) setCard(null); }}>
          <div className="amodal-panel" role="dialog" aria-modal="true">
            <div className="am-top">
              <span className={`am-tier ${ci.tier}`}>{TIER_LABEL[ci.tier]}</span>
              <span className="am-count">{card.idx + 1} / {card.items.length}</span>
              <button className="am-replay" onClick={() => speak(ci.word, "real")} title="重听">重听</button>
              <button className="am-x" onClick={() => setCard(null)}>✕</button>
            </div>
            <h3 className="am-word" onClick={() => speak(ci.word, "real")} title="点单词重听">
              {ci.word}
              {ci.pos ? <span className="apos">{ci.pos}</span> : null}
              {ci.ipa ? <span className="aipa">{ci.ipa}</span> : null}
            </h3>
            <p className="am-zh">{ci.zh || ""}</p>
            {ci.note ? <div className="am-nuance"><em className="am-lab">{ci.noteLab || "区别"}</em><span>{ci.note}</span></div> : null}
            {ci.src ? <p className="am-src">来自词根 <b>{ci.src}</b></p> : null}
            {ci.scene ? <p className="am-ex">{ci.scene}</p> : null}
            {ci.ex ? <p className="am-ex"><button className="aspeak" onClick={() => speak(ci.ex!, "real")}>读</button>{ci.ex}{ci.ex_zh ? <span>{ci.ex_zh}</span> : null}</p> : null}
            <div className="am-nav">
              <button onClick={() => setCard((c) => c && c.idx > 0 ? { ...c, idx: c.idx - 1 } : c)} disabled={card.idx === 0}>← 上一个</button>
              <span className="asp" /><span>{card.kind === "root" ? "词根 " : "主词 "}{card.head}</span><span className="asp" />
              <button onClick={() => setCard((c) => c && c.idx < c.items.length - 1 ? { ...c, idx: c.idx + 1 } : c)} disabled={card.idx === card.items.length - 1}>下一个 →</button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
