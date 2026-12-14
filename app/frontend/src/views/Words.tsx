import { useCallback, useEffect, useRef, useState, type KeyboardEvent } from "react";
import { api, speak } from "../api";
import { toast } from "../toast";
import WordManboChat from "../components/WordManboChat";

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
  en2zh: "看英选中", zh2en: "看中选英", listen: "听音辨义", spell: "听音拼写",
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

type Phase = "revealed" | "quiz" | "answered";
type LearnMode = "memorize" | "test";

const RATING_LABEL: Record<string, string> = {
  again: "忘了", hard: "勉强", good: "会", easy: "很熟",
};
const RATING_ORDER = ["again", "hard", "good", "easy"] as const;

function WordCard({ item, tag, mode, isLast, onMemorized, onRated }: {
  item: WordItem;
  tag: string;
  mode: LearnMode;
  isLast: boolean;
  onMemorized: () => void;
  onRated: (rating: string) => void;
}) {
  const [phase, setPhase] = useState<Phase>(mode === "test" ? "quiz" : "revealed");
  const [quizTypes] = useState<QuizType[]>(() => pickQuizTypes());
  const [quizzes, setQuizzes] = useState<Quiz[]>([]);
  const [quizIndex, setQuizIndex] = useState(0);
  const [quizResults, setQuizResults] = useState<boolean[]>([]);
  const [selected, setSelected] = useState<number | null>(null);
  const [result, setResult] = useState<"correct" | "wrong" | null>(null);
  const [quizStart, setQuizStart] = useState(0);
  const [spellLetters, setSpellLetters] = useState<string[]>([]);
  const spellRefs = useRef<(HTMLInputElement | null)[]>([]);

  const [hook, setHook] = useState("");
  const [rating, setRating] = useState("good");
  const [suggested, setSuggested] = useState("good");

  // 测试阶段：加载当前题目
  useEffect(() => {
    if (mode !== "test" || phase !== "quiz") return;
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
  }, [mode, phase, quizIndex, quizTypes, quizzes, item.word]);

  // 客观判分：逐题记录，全部答完后给出建议档位（不立即更新 SRS，等用户自评）
  const submitQuiz = useCallback((ok: boolean) => {
    const results = [...quizResults, ok];
    setQuizResults(results);
    if (quizIndex + 1 < quizTypes.length) {
      setQuizIndex(quizIndex + 1);
      setSelected(null);
      setSpellLetters([]);
    } else {
      const allCorrect = results.every(Boolean);
      setResult(allCorrect ? "correct" : "wrong");
      const elapsed = performance.now() - quizStart;
      const sug = allCorrect
        ? (elapsed < REACTION_FAST_MS * quizTypes.length ? "easy" : "good")
        : "again";
      setSuggested(sug);
      setRating(sug);
      setPhase("answered");
      if (!allCorrect && !hook) {
        api.wordsHook(item.word, 2).then((r) => { if (r?.text) setHook(r.text); }).catch(() => {});
      }
    }
  }, [quizIndex, quizTypes.length, quizResults, quizStart, item.word, hook]);

  const answer = useCallback((idx: number) => {
    const q = quizzes[quizIndex];
    if (selected !== null || !q) return;
    setSelected(idx);
    submitQuiz(idx === q.answer);
  }, [selected, quizzes, quizIndex, submitQuiz]);

  const spellAnswer = useCallback(() => {
    const q = quizzes[quizIndex];
    return q ? String(q.answer).toLowerCase() : "";
  }, [quizzes, quizIndex]);

  // 逐字母下划线框：填到最后一个框自动判分，错误记「忘了」
  const handleSpellLetter = useCallback((i: number, val: string) => {
    const answer = spellAnswer();
    if (!answer) return;
    const ch = val.replace(/[^a-zA-Z]/g, "").slice(-1).toLowerCase();
    const next = [...spellLetters];
    next[i] = ch;
    setSpellLetters(next);
    if (!ch) return;
    if (i < answer.length - 1) {
      spellRefs.current[i + 1]?.focus();
    } else {
      submitQuiz(next.slice(0, answer.length).join("") === answer);
    }
  }, [spellLetters, spellAnswer, submitQuiz]);

  const handleSpellKey = useCallback((i: number, e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "Backspace" && !spellLetters[i] && i > 0) {
      e.preventDefault();
      const next = [...spellLetters];
      next[i - 1] = "";
      setSpellLetters(next);
      spellRefs.current[i - 1]?.focus();
    }
  }, [spellLetters]);

  // 四档自评确认：提交 SRS 并进入下一个词
  const confirmRating = useCallback(() => {
    api.wordsReview(item.word, rating).catch(() => {});
    onRated(rating);
  }, [item.word, rating, onRated]);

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

      {/* 背诵阶段：Manbo 统一会话（开场讲讲义，用户随时提问） */}
      {mode === "memorize" && phase === "revealed" && (
        <div className="wd-manbo-session">
          <WordManboChat word={item.word} />
          <div className="wd-quiz-start">
            <button className="btn primary" onClick={onMemorized}>
              {isLast ? "开始测试 →" : "下一个词 →"}
            </button>
          </div>
        </div>
      )}

      {/* 测试阶段：出题 */}
      {mode === "test" && phase === "quiz" && (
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
                    <p className="wd-quiz-q">听发音，拼出完整单词（每格一个字母）</p>
                    <div className="wd-spell-row">
                      <button className="btn ghost sm"
                              onClick={() => speak(String(q.answer), "real")}>🔊 听发音</button>
                      <button className="btn ghost sm"
                              onClick={() => speak(String(q.answer), "plain")}>🐢 慢速</button>
                    </div>
                    <div className="wd-spell-boxes">
                      {Array.from({ length: String(q.answer).length }).map((_, i) => (
                        <input
                          key={i}
                          ref={(el) => { spellRefs.current[i] = el; }}
                          className="wd-spell-box"
                          value={spellLetters[i] || ""}
                          onChange={(e) => handleSpellLetter(i, e.target.value)}
                          onKeyDown={(e) => handleSpellKey(i, e)}
                          maxLength={1}
                          autoFocus={i === 0}
                          autoComplete="off"
                          autoCapitalize="off"
                          spellCheck={false}
                          aria-label={`第 ${i + 1} 个字母`}
                        />
                      ))}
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

      {/* 测试阶段：判分 + 四档自评 */}
      {mode === "test" && phase === "answered" && (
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
          <div className="wd-rate">
            <p className="wd-rate-hint">这个单词你掌握得怎么样？（已按答题结果预选）</p>
            <div className="wd-rate-btns">
              {RATING_ORDER.map((r) => (
                <button key={r}
                        className={`wd-rate-btn ${rating === r ? "active" : ""} ${suggested === r ? "sug" : ""}`}
                        onClick={() => setRating(r)}>
                  {RATING_LABEL[r]}
                </button>
              ))}
            </div>
          </div>
          <button className="btn primary" onClick={confirmRating}>继续 →</button>
        </div>
      )}
    </div>
  );
}

export default function Words() {
  const [tab, setTab] = useState<"learn" | "roots" | "list" | "stats">("learn");
  const [mode, setMode] = useState<LearnMode>("memorize");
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
      setMode("memorize");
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

  // 背诵阶段：下一个词，末词进入测试阶段
  const handleMemorized = useCallback(() => {
    if (idx + 1 < queue.length) {
      setIdx(idx + 1);
    } else {
      setMode("test");
      setIdx(0);
    }
  }, [idx, queue.length]);

  // 测试阶段：SRS 已在 WordCard 内提交，这里推进；末词完成 → 刷新
  const handleRated = useCallback((_rating: string) => {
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
        <span className="wd-sub">先背后测 · 四档自评 · 发音拆解</span>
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
                <span>第 {idx + 1} / {queue.length} 张卡 · {mode === "memorize" ? "背诵" : "测试"}</span>
                <span className={`wd-tag ${isReview ? "rev" : "new"}`}>{isReview ? "复习" : "新词"}</span>
              </div>
              <WordCard key={`${mode}-${current.word}-${idx}`} item={current}
                        tag={isReview ? "复习" : "新词"} mode={mode}
                        isLast={idx === queue.length - 1}
                        onMemorized={handleMemorized} onRated={handleRated} />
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
