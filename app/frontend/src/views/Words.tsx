import { useCallback, useEffect, useState } from "react";
import { api, speak } from "../api";
import { playMira } from "../voice";
import { toast } from "../toast";
import ZhHint from "../components/ZhHint";
import MascotAvatar from "../components/MascotAvatar";
import { MiraFace } from "../components/TeacherAvatar";

type WordItem = {
  word: string;
  ipa: string;
  zh: string;
  pos: string;
  freq: number;
  example: string;
  example_zh: string;
  root: string | null;
  root_meaning: string | null;
  prefix: string | null;
  suffix: string | null;
  breakdown: string;
  image: string | null;
  svg: string | null;
  mnemonic: string;
  etymology: string;
  difficulty: number;
};

type RootItem = {
  root: string;
  meaning: string;
  examples: string;
  family: string[];
  count: number;
};

type RootDetail = {
  root: string;
  meaning: string;
  examples: string;
  family: WordItem[];
  count: number;
};

type Stats = {
  learned: number;
  mastered: number;
  reviewing: number;
  total: number;
  today_new: number;
  today_reviewed: number;
  daily_new_count: number;
  roots_progress: { root: string; meaning: string; learned: number; total: number }[];
};

type QuizType = "en2zh" | "zh2en" | "listen" | "spell";

type Quiz = {
  type: QuizType;
  prompt: string;
  options: string[] | null;
  answer: number | string;
  source: "ai" | "local" | "none";
};

const REACTION_FAST_MS = 1200;   // 反应快阈值：答对且低于此耗时 → easy
const TYPE_LABEL: Record<QuizType, string> = {
  en2zh: "看英选中", zh2en: "看中选英", listen: "听音辨义", spell: "拼写填空",
};

function pickQuizTypes(): QuizType[] {
  // 每个词都连测 2 题：第 1 题看英选中（认识基础），第 2 题随机（产出/听力/拼写）
  const others: QuizType[] = ["zh2en", "listen", "spell"];
  return ["en2zh", others[Math.floor(Math.random() * others.length)]];
}

// 词根拆解上色：prefix/root/suffix 三段区分
function splitWord(word: string, prefix: string | null, root: string | null,
                  suffix: string | null): { text: string; kind: "prefix" | "root" | "suffix" | "plain" }[] {
  const w = word.toLowerCase();
  const r = (root || "").replace(/-/g, "").toLowerCase();
  if (!r || !w.includes(r)) return [{ text: word, kind: "plain" }];
  const idx = w.indexOf(r);
  const parts: { text: string; kind: "prefix" | "root" | "suffix" | "plain" }[] = [];
  if (idx > 0) {
    const pre = w.slice(0, idx);
    const p = (prefix || "").replace(/-/g, "").toLowerCase();
    parts.push({ text: word.slice(0, idx), kind: p && pre === p ? "prefix" : "plain" });
  }
  parts.push({ text: word.slice(idx, idx + r.length), kind: "root" });
  if (idx + r.length < w.length) {
    const suf = w.slice(idx + r.length);
    const s = (suffix || "").replace(/-/g, "").toLowerCase();
    parts.push({ text: word.slice(idx + r.length), kind: s && suf === s ? "suffix" : "plain" });
  }
  return parts;
}

function WordParts({ item }: { item: WordItem }) {
  return (
    <>
      {splitWord(item.word, item.prefix, item.root, item.suffix).map((p, i) => (
        <span key={i} className={p.kind === "plain" ? undefined : `wd-${p.kind}`}>{p.text}</span>
      ))}
    </>
  );
}

type Phase = "learning" | "revealed" | "quiz" | "answered";

function WordCard({ item, tag, onRated }: {
  item: WordItem; tag: string; onRated: () => void;
}) {
  const isNew = tag === "新词";
  const [phase, setPhase] = useState<Phase>(isNew ? "learning" : "quiz");
  const [quizTypes] = useState<QuizType[]>(() => pickQuizTypes());
  const [quizzes, setQuizzes] = useState<Quiz[]>([]);
  const [quizIndex, setQuizIndex] = useState(0);
  const [quizResults, setQuizResults] = useState<boolean[]>([]);
  const [selected, setSelected] = useState<number | null>(null);
  const [result, setResult] = useState<"correct" | "wrong" | null>(null);
  const [quizStart, setQuizStart] = useState(0);
  const [spellInput, setSpellInput] = useState("");

  const [manbo, setManbo] = useState("");
  const [manboLoading, setManboLoading] = useState(false);
  const [manboSpeaking, setManboSpeaking] = useState(false);
  const [manboAmp, setManboAmp] = useState(0);
  const [hook, setHook] = useState("");

  // 复习词：直接进入测试；新词：揭晓后加载语境
  useEffect(() => {
    if (phase !== "quiz") return;
    const t = quizTypes[quizIndex];
    if (!t || quizzes[quizIndex]) return;
    api.wordsQuiz(item.word, t).then((q) => {
      setQuizzes((prev) => {
        const next = [...prev];
        next[quizIndex] = q;
        return next;
      });
      setQuizStart(performance.now());
    }).catch(() => toast("出题失败"));
  }, [phase, quizIndex, quizTypes, quizzes, item.word]);

  const playManbo = useCallback((text: string) => {
    setManboSpeaking(true);
    playMira(text, {
      style: "real",
      onAmplitude: setManboAmp,
      onend: () => { setManboSpeaking(false); setManboAmp(0); },
    });
  }, []);

  const askManbo = useCallback(async () => {
    if (manboLoading) return;
    if (manbo) { playManbo(manbo); return; }
    setManboLoading(true);
    try {
      const r = await api.wordsManbo(item.word);
      if (r?.text) { setManbo(r.text); playManbo(r.text); }
    } catch {
      toast("Manbo 讲解失败（未配置 AI？）");
    } finally {
      setManboLoading(false);
    }
  }, [item.word, manbo, manboLoading, playManbo]);

  // 客观判分：逐题记录，全部答完后综合 → rating 映射更新 SRS
  const submitQuiz = useCallback((ok: boolean) => {
    const results = [...quizResults, ok];
    setQuizResults(results);
    if (quizIndex + 1 < quizTypes.length) {
      // 还有下一题
      setQuizIndex(quizIndex + 1);
      setSelected(null);
      setSpellInput("");
    } else {
      // 全部答完：综合判分
      const allCorrect = results.every(Boolean);
      setResult(allCorrect ? "correct" : "wrong");
      setPhase("answered");
      const elapsed = performance.now() - quizStart;
      const rating = allCorrect
        ? (elapsed < REACTION_FAST_MS * quizTypes.length ? "easy" : "good")
        : "again";
      if (!allCorrect && !hook) {
        api.wordsHook(item.word, 2).then((r) => { if (r?.text) setHook(r.text); }).catch(() => {});
      }
      api.wordsReview(item.word, rating).catch(() => {});
    }
  }, [quizIndex, quizTypes.length, quizResults, quizStart, item.word, hook]);

  const answer = useCallback((idx: number) => {
    const q = quizzes[quizIndex];
    if (selected !== null || !q) return;
    setSelected(idx);
    submitQuiz(idx === q.answer);
  }, [selected, quizzes, quizIndex, submitQuiz]);

  const submitSpell = useCallback(() => {
    const q = quizzes[quizIndex];
    if (!q) return;
    const input = spellInput.trim().toLowerCase();
    submitQuiz(input === String(q.answer).toLowerCase());
  }, [quizzes, quizIndex, spellInput, submitQuiz]);

  return (
    <div className="wd-card">
      <div className="wd-card-top">
        <span className={`wd-tag ${tag === "复习" ? "rev" : "new"}`}>{tag}</span>
        <span className="wd-freq">#{item.freq}</span>
      </div>

      {/* 防答案暴露：测试阶段只有看英选中显示英文单词，其他题型隐藏 */}
      {(phase !== "quiz" || quizzes[quizIndex]?.type === "en2zh") && (
        <div className="wd-word-row">
          <div>
            <div className="wd-word"><WordParts item={item} /></div>
            <div className="wd-ipa">{item.ipa} <span className="wd-pos">{item.pos}</span></div>
          </div>
          <button className="btn ghost sm" onClick={() => speak(item.word, "real")}
                  title="播放发音">🔊 发音</button>
        </div>
      )}

      {/* 新词：学习（认识） */}
      {phase === "learning" && (
        <div className="wd-reveal">
          <p className="wd-hint">先回想这个词的意思，再揭晓答案</p>
          <button className="btn primary" onClick={() => setPhase("revealed")}>显示释义</button>
        </div>
      )}

      {/* 新词：揭晓学习信息 */}
      {phase === "revealed" && (
        <div className="wd-answer">
          <div className="wd-zh">{item.zh}</div>
          <div className="wd-ex">
            <span className="wd-ex-en">{item.example}</span>
            <span className="wd-ex-zh">{item.example_zh}</span>
          </div>
          {item.breakdown && <div className="wd-line"><b>拆解</b> {item.breakdown}</div>}
          {(item.svg || item.image) && (
            <div className="wd-line wd-image">
              <b>画面</b>
              {item.svg && (
                <span className="wd-svg" dangerouslySetInnerHTML={{ __html: item.svg }} />
              )}
              {item.image && <span>{item.image}</span>}
            </div>
          )}
          {item.mnemonic && <div className="wd-line"><b>口诀</b> {item.mnemonic}</div>}
          {item.etymology && <div className="wd-line"><b>词源</b> {item.etymology}</div>}
          {!manbo && !manboLoading && (
            <button className="wd-manbo-entry" onClick={askManbo}>
              <MiraFace />
              <span className="wd-manbo-entry-text">让 Manbo 讲这个单词</span>
            </button>
          )}
          {manboLoading && <div className="wd-dim">Manbo 思考中…</div>}
          {manbo && (
            <div className="wd-manbo-stage">
              <div className="wd-manbo-avatar">
                <MascotAvatar mood="warm" gesture="open_palm"
                              speaking={manboSpeaking} amplitude={manboAmp} />
              </div>
              <div className="wd-manbo-body">
                <div className="wd-line wd-manbo-text">
                  <b>Manbo</b>
                  <span>{manbo}</span>
                  <ZhHint text={manbo} />
                </div>
                <button className="btn sm wd-manbo-replay" onClick={askManbo}>
                  {manboSpeaking ? "讲解中…" : "🔊 再听一遍"}
                </button>
              </div>
            </div>
          )}
          <div className="wd-quiz-start">
            <button className="btn primary" onClick={() => setPhase("quiz")}>开始测试 →</button>
          </div>
        </div>
      )}

      {/* 客观测试：多题连测 */}
      {phase === "quiz" && (
        <div className="wd-quiz">
          {(() => {
            const q = quizzes[quizIndex];
            if (!q) return <div className="wd-empty">出题中…</div>;
            return (
              <>
                <div className="wd-quiz-head">
                  <span className="wd-quiz-type">{TYPE_LABEL[q.type]}</span>
                  {quizTypes.length > 1 && (
                    <span className="wd-quiz-progress">第 {quizIndex + 1}/{quizTypes.length} 题</span>
                  )}
                </div>
                {q.type === "spell" ? (
                  <div className="wd-spell">
                    <p className="wd-quiz-q">"{q.prompt}" 怎么拼写？（写英文）</p>
                    <div className="wd-spell-row">
                      <button className="btn ghost sm"
                              onClick={() => speak(String(q.answer), "real")}>🔊 听发音</button>
                      <input className="wd-spell-input" value={spellInput}
                             onChange={(e) => setSpellInput(e.target.value)}
                             onKeyDown={(e) => e.key === "Enter" && submitSpell()}
                             placeholder="输入英文拼写" autoFocus />
                      <button className="btn primary sm" onClick={submitSpell}>提交</button>
                    </div>
                  </div>
                ) : (
                  <>
                    {q.type === "zh2en" ? (
                      <p className="wd-quiz-q">"{q.prompt}" 对应的英文是？</p>
                    ) : q.type === "listen" ? (
                      <div className="wd-listen">
                        <button className="btn ghost" onClick={() => speak(String(q.prompt), "real")}>
                          🔊 听发音
                        </button>
                        <p className="wd-quiz-q">你听到的词是什么意思？</p>
                      </div>
                    ) : (
                      <p className="wd-quiz-q">下面哪个是 "{q.prompt}" 的意思？</p>
                    )}
                    <div className="wd-quiz-opts">
                      {(q.options || []).map((opt, i) => (
                        <button key={i} className="wd-quiz-opt"
                                disabled={selected !== null}
                                onClick={() => answer(i)}>
                          <span className="wd-quiz-key">{String.fromCharCode(65 + i)}</span>
                          {opt}
                        </button>
                      ))}
                    </div>
                  </>
                )}
                {q.source === "local" && (
                  <div className="wd-dim wd-quiz-src">（离线出题）</div>
                )}
              </>
            );
          })()}
        </div>
      )}

      {/* 判分结果 */}
      {phase === "answered" && (
        <div className="wd-result">
          <div className={`wd-result-banner ${result}`}>
            {result === "correct" ? "✅ 答对了" : "❌ 答错了"}
          </div>
          <div className="wd-zh">{item.zh}</div>
          <div className="wd-ex">
            <span className="wd-ex-en">{item.example}</span>
            <span className="wd-ex-zh">{item.example_zh}</span>
          </div>
          {result === "wrong" && hook && (
            <div className="wd-line wd-hook"><b>记忆钩子</b> <span>{hook}</span></div>
          )}
          {result === "wrong" && item.breakdown && (
            <div className="wd-line"><b>拆解</b> {item.breakdown}</div>
          )}
          <button className="btn primary" onClick={onRated}>继续 →</button>
        </div>
      )}
    </div>
  );
}

export default function Words() {
  const [tab, setTab] = useState<"learn" | "roots" | "list" | "stats">("learn");
  const [queue, setQueue] = useState<WordItem[]>([]);
  const [reviewCount, setReviewCount] = useState(0);
  const [idx, setIdx] = useState(0);
  const [loading, setLoading] = useState(true);
  const [roots, setRoots] = useState<RootItem[]>([]);
  const [rootDetail, setRootDetail] = useState<RootDetail | null>(null);
  const [lecture, setLecture] = useState("");
  const [stats, setStats] = useState<Stats | null>(null);
  const [listStatus, setListStatus] = useState<"all" | "unlearned" | "reviewing" | "mastered">("all");
  const [wordList, setWordList] = useState<any[]>([]);
  const [searchText, setSearchText] = useState("");
  const [openLetters, setOpenLetters] = useState<Set<string>>(new Set());

  const loadPlan = useCallback(async () => {
    setLoading(true);
    try {
      const p = await api.wordsPlan();
      setReviewCount((p.review || []).length);
      setQueue([...(p.review || []), ...(p.new_words || [])]);
      setIdx(0);
    } catch (e) {
      toast(`加载计划失败：${e instanceof Error ? e.message : "网络错误"}`);
    } finally {
      setLoading(false);
    }
  }, []);

  const loadRoots = useCallback(async () => {
    try {
      const r = await api.wordsRoots();
      setRoots(r.roots || []);
    } catch { /* 静默 */ }
  }, []);

  const loadStats = useCallback(async () => {
    try {
      setStats(await api.wordsStats());
    } catch { /* 静默 */ }
  }, []);

  useEffect(() => { loadPlan(); }, [loadPlan]);
  useEffect(() => { if (tab === "roots") loadRoots(); }, [tab, loadRoots]);
  useEffect(() => { if (tab === "stats") loadStats(); }, [tab, loadStats]);
  useEffect(() => {
    if (tab === "list") {
      api.wordsList("all").then((r) => setWordList(r.items || [])).catch(() => {});
    }
  }, [tab]);

  const current = queue[idx];
  const isReview = idx < reviewCount;

  const advance = useCallback(() => {
    if (idx + 1 < queue.length) {
      setIdx(idx + 1);
    } else {
      loadPlan();
    }
  }, [idx, queue.length, loadPlan]);

  const openRoot = useCallback(async (r: string) => {
    setLecture("");
    setRootDetail(null);
    try {
      const d = await api.wordsRootDetail(r);
      setRootDetail(d);
      api.wordsRootLecture(r).then((res) => {
        if (res?.text) setLecture(res.text);
      }).catch(() => {});
    } catch (e) {
      toast(`加载词根失败：${e instanceof Error ? e.message : "网络错误"}`);
    }
  }, []);

  const toggleLetter = (l: string) => {
    setOpenLetters((prev) => {
      const next = new Set(prev);
      if (next.has(l)) next.delete(l);
      else next.add(l);
      return next;
    });
  };

  // 「列表」tab：客户端搜索 + 状态筛选 + 首字母分组
  const listQ = searchText.trim().toLowerCase();
  const listFiltered = wordList.filter((w) => {
    const okStatus = listStatus === "all" || w.state === listStatus;
    if (!okStatus) return false;
    if (!listQ) return true;
    return w.word.toLowerCase().includes(listQ)
      || (w.zh || "").includes(listQ)
      || (w.root || "").toLowerCase().includes(listQ);
  });
  const listGroups = (() => {
    if (listQ) return null; // 搜索态平铺，不分组
    const map = new Map<string, any[]>();
    for (const w of listFiltered) {
      const l = (w.word[0] || "#").toUpperCase();
      if (!map.has(l)) map.set(l, []);
      map.get(l)!.push(w);
    }
    return [...map.entries()].sort((a, b) => a[0].localeCompare(b[0]));
  })();
  const renderWordItem = (w: any) => (
    <div key={w.word} className="wd-word-item">
      <div className="wd-word-item-main">
        <b>{w.word}</b>
        {w.ipa && <span className="wd-ipa">{w.ipa}</span>}
        <span className="wd-zh">{w.zh}</span>
        {w.root && <span className="wd-root-tag">{w.root}</span>}
      </div>
      <span className={`wd-tag ${w.state === "mastered" ? "new" : w.state === "reviewing" ? "rev" : ""}`}>
        {w.state === "mastered" ? "已掌握" : w.state === "reviewing" ? `复习 · ${w.interval}天` : "未学"}
      </span>
    </div>
  );

  return (
    <div className="wd-wrap">
      <header className="wd-head">
        <h1>单词</h1>
        <span className="wd-sub">词根串记 · 遗忘曲线 · 客观测试</span>
      </header>

      <nav className="wd-tabs">
        {([["learn", "学习"], ["roots", "词根"], ["list", "列表"], ["stats", "统计"]] as const).map(([k, l]) => (
          <button key={k} className={`wd-tab ${tab === k ? "active" : ""}`}
                  onClick={() => setTab(k)}>{l}</button>
        ))}
      </nav>

      {tab === "learn" && (
        <div className="wd-learn">
          {loading ? (
            <div className="wd-empty">加载中…</div>
          ) : !current ? (
            <div className="wd-empty">
              <p className="wd-big">🎉 今日任务完成</p>
              <p className="wd-dim">没有到期的词，也没有新词配额了。明天再来，或者去「词根」逛一圈。</p>
              <button className="btn primary" onClick={loadPlan}>刷新</button>
            </div>
          ) : (
            <>
              <div className="wd-progress">
                <span>第 {idx + 1} / {queue.length} 张卡</span>
                <span className={`wd-tag ${isReview ? "rev" : "new"}`}>{isReview ? "复习" : "新词"}</span>
              </div>
              <WordCard key={`${current.word}-${idx}`} item={current}
                        tag={isReview ? "复习" : "新词"} onRated={advance} />
            </>
          )}
        </div>
      )}

      {tab === "roots" && (
        <div className="wd-roots">
          {rootDetail ? (
            <div className="wd-root-panel">
              <button className="btn link" onClick={() => { setRootDetail(null); setLecture(""); }}>
                ← 返回词根列表
              </button>
              <h2 className="wd-root-title">{rootDetail.root} <span>· {rootDetail.meaning}</span></h2>
              {lecture && (
                <div className="wd-lecture">
                  <b>AI 词根串讲</b>
                  <p>{lecture}</p>
                </div>
              )}
              <div className="wd-root-fam">
                {rootDetail.family.map((w) => (
                  <div key={w.word} className="wd-root-word">
                    <b>{w.word}</b> <span className="wd-ipa">{w.ipa}</span>
                    <span className="wd-zh">{w.zh}</span>
                    {w.breakdown && <span className="wd-dim">{w.breakdown}</span>}
                  </div>
                ))}
              </div>
            </div>
          ) : (
            <div className="wd-root-grid">
              {roots.map((r) => (
                <button key={r.root} className="wd-root-card" onClick={() => openRoot(r.root)}>
                  <b>{r.root}</b>
                  <span className="wd-root-mean">{r.meaning}</span>
                  <span className="wd-root-count">{r.count} 词</span>
                </button>
              ))}
            </div>
          )}
        </div>
      )}

      {tab === "stats" && (
        <div className="wd-stats">
          {stats ? (
            <>
              <div className="wd-stat-grid">
                <div className="wd-stat"><b>{stats.learned}</b><span>已学</span></div>
                <div className="wd-stat"><b>{stats.mastered}</b><span>已掌握</span></div>
                <div className="wd-stat"><b>{stats.reviewing}</b><span>复习中</span></div>
                <div className="wd-stat"><b>{stats.total}</b><span>词库总量</span></div>
              </div>
              <div className="wd-stat-line">
                今日新学 <b>{stats.today_new}</b> / {stats.daily_new_count} · 今日复习 <b>{stats.today_reviewed}</b>
              </div>
              <h3>词根家族进度</h3>
              <div className="wd-root-prog">
                {stats.roots_progress.slice(0, 30).map((r) => (
                  <div key={r.root} className="wd-prog-row">
                    <span className="wd-prog-lab">{r.root}<i>{r.meaning}</i></span>
                    <div className="wd-prog-track">
                      <i style={{ width: `${r.total ? Math.round((r.learned / r.total) * 100) : 0}%` }} />
                    </div>
                    <span className="wd-prog-num">{r.learned}/{r.total}</span>
                  </div>
                ))}
              </div>
            </>
          ) : (
            <div className="wd-empty">加载中…</div>
          )}
        </div>
      )}

      {tab === "list" && (
        <div className="wd-stats">
          <h3>词汇列表</h3>
          <input
            style={{ width: "100%", marginBottom: 10 }}
            placeholder="搜索单词 / 中文 / 词根…"
            value={searchText}
            onChange={(e) => setSearchText(e.target.value)}
          />
          <div className="wd-list-tabs">
            {([["all", "全部"], ["unlearned", "未学"], ["reviewing", "复习中"], ["mastered", "已掌握"]] as const).map(([k, l]) => (
              <button key={k} className={`wd-list-tab ${listStatus === k ? "active" : ""}`}
                      onClick={() => setListStatus(k)}>{l}</button>
            ))}
          </div>
          <div className="wd-word-list">
            {listGroups
              ? listGroups.map(([l, ws]) => (
                  <div key={l} className="wd-letter-group">
                    <button
                      className="wd-letter-head"
                      onClick={() => toggleLetter(l)}
                    >
                      <b>{l}</b>
                      <span className="wd-dim">{ws.length} 词 {openLetters.has(l) ? "▾" : "▸"}</span>
                    </button>
                    {openLetters.has(l) && ws.map(renderWordItem)}
                  </div>
                ))
              : listFiltered.map(renderWordItem)}
            {wordList.length === 0 && <div className="wd-dim">加载中…</div>}
            {wordList.length > 0 && listFiltered.length === 0 && <div className="wd-dim">暂无匹配词汇</div>}
          </div>
        </div>
      )}
    </div>
  );
}
