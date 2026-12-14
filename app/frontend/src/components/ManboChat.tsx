import { FormEvent, useEffect, useRef, useState } from "react";
import { api } from "../api";
import { playMira, stopMira } from "../voice";
import MascotAvatar from "./MascotAvatar";
import ZhHint from "./ZhHint";
import StructureList from "./StructureList";
import { useVadRecorder } from "./useVadRecorder";
import type { MiraGesture, MiraMood } from "./TeacherAvatar";

export type Line = { en: string; zh: string };
export type Opening = { text: string; spoken?: string; lines?: Line[]; mood?: MiraMood; gesture?: MiraGesture };
export type Turn = { reply: string; spoken?: string; correction?: string; mood?: MiraMood; gesture?: MiraGesture };
export type Summary = { summary?: string; wins?: string[]; gaps?: string[]; next_focus?: string[]; saved?: boolean; advice?: string; structure?: { fn: string; used: boolean; quote?: string; note?: string }[] };
export type HistMsg = { role: "user" | "assistant"; text: string };

const STRUCTURE_LABELS: Record<string, string> = {
  opening: "开场", asking: "询问", clarifying: "澄清", opinion: "观点", agreeing: "赞同",
  disagreeing: "异议", requesting: "请求", handling_objections: "处理异议",
  summarizing: "总结", closing: "收尾",
};

export type ManboSession = {
  start: (signal: AbortSignal) => Promise<Opening | null>;
  streamTurn: (text: string, history: HistMsg[], signal: AbortSignal, onDelta: (acc: string) => void) => Promise<Turn>;
  end?: (history: HistMsg[]) => Promise<Summary | null>;
  hint?: string;
  context?: string;
};

type Msg = { role: "user" | "assistant"; text: string; spoken?: string; lines?: Line[]; correction?: string };

/** 共享的流式 SSE 请求：逐段 delta 回调，结束时返回 done 事件（含 reply/spoken/mood/gesture）。 */
export async function fetchSseTurn(
  url: string, body: any, signal: AbortSignal, onDelta: (acc: string) => void,
): Promise<Turn> {
  const res = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    signal,
  });
  if (!res.ok) throw new Error(`${res.status} ${await res.text()}`);
  const reader = res.body!.getReader();
  const dec = new TextDecoder();
  let buf = "";
  let acc = "";
  let final: any = null;
  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buf += dec.decode(value, { stream: true });
    let idx: number;
    while ((idx = buf.indexOf("\n\n")) >= 0) {
      const raw = buf.slice(0, idx).trim();
      buf = buf.slice(idx + 2);
      if (!raw.startsWith("data:")) continue;
      const ev = JSON.parse(raw.slice(5).trim());
      if (ev.type === "delta") { acc += ev.text; onDelta(acc); }
      else if (ev.type === "done") { final = ev; }
    }
  }
  return (final || { reply: acc, spoken: acc, mood: "warm", gesture: "open_palm" }) as Turn;
}

/** 从累积文本里切出完整句子（以 .?!… 结尾），返回句子数组 + 未完成的余尾。 */
function extractSentences(text: string): { sentences: string[]; remainder: string } {
  const sentences: string[] = [];
  let rest = text;
  while (rest.length) {
    const m = rest.match(/^([^.!?…]+[.!?…]+)\s*/);
    if (!m) break;
    sentences.push(m[1].trim());
    rest = rest.slice(m[0].length);
  }
  return { sentences, remainder: rest.trim() };
}

/**
 * 通用 Manbo 会话（照抄 Coach 的「和 Manbo 聊聊」体验）：
 * 大头像 stage + 右侧对话面板 + 麦克风 + 输入框 + 流式 + 全双工插话 + 可选复盘。
 * 各入口（单词卡 / 全局问 Manbo / 陪练）只注入不同的 session（prompt）。
 */
export default function ManboChat({ session, onExit, fullscreen, autoLive }: { session: ManboSession; onExit?: () => void; fullscreen?: boolean; autoLive?: boolean }) {
  const roomClass = fullscreen ? "coach-room" : "wd-manbo-room";
  const [messages, setMessages] = useState<Msg[]>([]);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [listening, setListening] = useState(false);
  const [live, setLive] = useState(Boolean(autoLive));
  const [chatOpen, setChatOpen] = useState(false);
  const [speaking, setSpeaking] = useState(false);
  const [amplitude, setAmplitude] = useState(0);
  const [mood, setMood] = useState<MiraMood>("warm");
  const [gesture, setGesture] = useState<MiraGesture>("open_palm");
  const [ready, setReady] = useState(false);
  const [showTranscript, setShowTranscript] = useState(false);
  const [summary, setSummary] = useState<Summary | null>(null);
  const [ending, setEnding] = useState(false);

  const busyRef = useRef(false);
  const speakingRef = useRef(false);
  const listeningRef = useRef(false);
  const liveRef = useRef(false);
  const messagesRef = useRef<Msg[]>([]);
  const sessionRef = useRef(session);
  sessionRef.current = session;
  const recorder = useVadRecorder();
  const scroller = useRef<HTMLDivElement>(null);
  const abortRef = useRef<AbortController | null>(null);
  const streamAccRef = useRef<string | null>(null);
  const streamRafRef = useRef(0);
  const ttsQueueRef = useRef<string[]>([]);
  const ttsPlayingRef = useRef(false);
  const ttsBufferRef = useRef("");
  const ttsSpokenLenRef = useRef(0);

  useEffect(() => { busyRef.current = busy; }, [busy]);
  useEffect(() => { speakingRef.current = speaking; }, [speaking]);
  useEffect(() => { listeningRef.current = listening; }, [listening]);
  useEffect(() => { liveRef.current = live; }, [live]);
  useEffect(() => { messagesRef.current = messages; }, [messages]);
  useEffect(() => {
    scroller.current?.scrollTo({ top: scroller.current.scrollHeight, behavior: "auto" });
  }, [messages, busy]);

  const playLine = async (line: string) => {
    if (!line) return;
    setSpeaking(true); speakingRef.current = true;
    setAmplitude(0.2);
    try {
      await playMira(line, {
        style: "real",
        onAmplitude: setAmplitude,
        onend: () => {
          setSpeaking(false); speakingRef.current = false; setAmplitude(0); setGesture("none");
          if (liveRef.current && !busyRef.current) {
            recorder.stop();
            setListening(false); listeningRef.current = false;
            setTimeout(() => beginListening(), 220);
          }
        },
      });
    } catch {
      setSpeaking(false); speakingRef.current = false; setAmplitude(0); setGesture("none");
    }
  };

  // 流式 TTS：句子入队，逐句顺序播报；播完且流结束时恢复收音
  const enqueueSpeak = (line: string) => {
    const clean = line.replace(/[*_`#]+/g, "").replace(/\s+/g, " ").trim();
    if (!clean) return;
    ttsQueueRef.current.push(clean);
    drainTtsQueue();
  };
  const drainTtsQueue = () => {
    if (ttsPlayingRef.current) return;
    const line = ttsQueueRef.current.shift();
    if (!line) {
      if (!busyRef.current && liveRef.current && !listeningRef.current) {
        recorder.stop();
        setListening(false); listeningRef.current = false;
        setTimeout(() => beginListening(), 220);
      }
      return;
    }
    ttsPlayingRef.current = true;
    setSpeaking(true); speakingRef.current = true;
    setAmplitude(0.2);
    playMira(line, {
      style: "real",
      onAmplitude: setAmplitude,
      onend: () => {
        ttsPlayingRef.current = false;
        setSpeaking(false); speakingRef.current = false; setAmplitude(0); setGesture("none");
        drainTtsQueue();
      },
    }).catch(() => {
      ttsPlayingRef.current = false;
      setSpeaking(false); speakingRef.current = false; setAmplitude(0); setGesture("none");
      drainTtsQueue();
    });
  };

  const bargeIn = () => {
    abortRef.current?.abort();
    if (speakingRef.current) stopMira();
    ttsQueueRef.current = [];
    ttsPlayingRef.current = false;
    ttsBufferRef.current = "";
    setSpeaking(false); speakingRef.current = false; setAmplitude(0);
    setMood("curious"); setGesture("lean_in");
  };

  // 开场（prompt 由 session 决定）
  useEffect(() => {
    let alive = true;
    const ctrl = new AbortController();
    sessionRef.current.start(ctrl.signal).then((op) => {
      if (!alive || !op) return;
      setMessages([{ role: "assistant", text: op.text, spoken: op.spoken || op.text, lines: op.lines }]);
      setMood(op.mood || "warm");
      setGesture(op.gesture || "wave");
      setReady(true);
      void playLine(op.spoken || op.text);
    }).catch(() => { if (alive) setReady(true); });
    return () => { alive = false; ctrl.abort(); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // 卸载清理
  useEffect(() => () => {
    stopMira();
    recorder.stop();
    if (streamRafRef.current) cancelAnimationFrame(streamRafRef.current);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const send = async (raw: string) => {
    const t = raw.trim();
    if (!t || busyRef.current) return;
    if (listeningRef.current) { recorder.stop(); setListening(false); }
    setText("");
    setMessages((m) => [...m, { role: "user", text: t }, { role: "assistant", text: "" }]);
    setBusy(true); busyRef.current = true;
    setMood("thinking"); setGesture("chin_tap"); setListening(false);
    ttsQueueRef.current = [];
    ttsPlayingRef.current = false;
    ttsBufferRef.current = "";
    ttsSpokenLenRef.current = 0;
    const controller = new AbortController();
    abortRef.current = controller;
    if (liveRef.current) await beginListening(true, true);
    const flushDelta = () => {
      streamRafRef.current = 0;
      const a = streamAccRef.current;
      if (a == null) return;
      streamAccRef.current = null;
      setMessages((m) => {
        const copy = [...m];
        copy[copy.length - 1] = { ...copy[copy.length - 1], text: a };
        return copy;
      });
    };
    const onDelta = (acc: string) => {
      streamAccRef.current = acc;
      if (!streamRafRef.current) streamRafRef.current = requestAnimationFrame(flushDelta);
      // 流式 TTS：把新出现的完整句子送去播报（与展示并行）
      const newText = acc.slice(ttsSpokenLenRef.current);
      ttsSpokenLenRef.current = acc.length;
      ttsBufferRef.current += newText;
      const { sentences, remainder } = extractSentences(ttsBufferRef.current);
      ttsBufferRef.current = remainder;
      for (const s of sentences) enqueueSpeak(s);
    };
    const hist = messagesRef.current.filter((m) => m.text).slice(-12).map((m) => ({ role: m.role, text: m.text }));
    try {
      const out = await sessionRef.current.streamTurn(t, hist, controller.signal, onDelta);
      if (streamRafRef.current) { cancelAnimationFrame(streamRafRef.current); streamRafRef.current = 0; }
      const reply = out.reply || "";
      setMessages((m) => {
        const copy = [...m];
        copy[copy.length - 1] = { role: "assistant", text: reply, spoken: out.spoken || reply, correction: out.correction || "" };
        return copy;
      });
      setMood(out.mood || "warm"); setGesture(out.gesture || "nod");
      setBusy(false); busyRef.current = false;
      // 冲刷未断句的尾巴；若队列已空则触发收音恢复
      const rest = ttsBufferRef.current.trim();
      ttsBufferRef.current = "";
      if (rest) enqueueSpeak(rest);
      else drainTtsQueue();
    } catch (e) {
      const aborted = controller.signal.aborted || (e as any)?.name === "AbortError";
      setBusy(false); busyRef.current = false;
      if (!aborted) {
        setMessages((m) => {
          const copy = [...m];
          copy[copy.length - 1] = { role: "assistant", text: "Sorry, I lost that one. Could you try again?" };
          return copy;
        });
        setMood("confused"); setGesture("shrug");
      }
    } finally {
      if (abortRef.current === controller) abortRef.current = null;
    }
  };

  const beginListening = async (high = false, allowBusy = false) => {
    if ((busyRef.current && !allowBusy) || listeningRef.current) return;
    setListening(true); listeningRef.current = true; setMood("curious"); setGesture("lean_in");
    const threshold = high || speakingRef.current ? 0.08 : 0.018;
    try {
      await recorder.start(async (blob) => {
        setListening(false); listeningRef.current = false;
        try {
          const r = await api.speechAsr(blob);
          const said = String(r.text || "").trim();
          if (said) await send(said);
          else if (liveRef.current) setTimeout(() => beginListening(), 300);
        } catch {
          if (liveRef.current) setTimeout(() => beginListening(), 300);
        }
      }, bargeIn, threshold);
    } catch {
      setListening(false); listeningRef.current = false; setLive(false); liveRef.current = false;
    }
  };

  const toggleMic = async () => {
    if (live) {
      setLive(false); liveRef.current = false; recorder.stop(); setListening(false); listeningRef.current = false;
      return;
    }
    setLive(true); liveRef.current = true;
    await beginListening();
  };

  const submit = (e: FormEvent) => {
    e.preventDefault();
    send(text);
  };

  const end = async () => {
    if (ending || !sessionRef.current.end) return;
    setEnding(true);
    setLive(false); liveRef.current = false; recorder.stop(); setListening(false); listeningRef.current = false;
    stopMira();
    try {
      const hist = messagesRef.current.filter((m) => m.text).slice(-20).map((m) => ({ role: m.role, text: m.text }));
      const r = await sessionRef.current.end(hist);
      setSummary(r || {});
    } catch {
      setSummary({ summary: "Thanks for talking with me. Keep practicing.", saved: false });
    } finally {
      setEnding(false);
    }
  };

  const statusText = speaking ? "Manbo 说话中…" : busy ? "Manbo 思考中…" : listening ? "收音中…" : live ? "收音待命" : "已静音";

  if (!ready) {
    return (
      <div className={`${roomClass} wd-manbo-loading`}>
        <MascotAvatar mood="thinking" gesture="chin_tap" />
        <span>Manbo 备课中…</span>
      </div>
    );
  }

  return (
    <div className={`${roomClass} ${chatOpen ? "talk-open" : ""}`}>
      <section className="coach-stage">
        <div className="coach-status">
          <span className={`live-dot ${listening || speaking ? "on" : ""}`} />
          {statusText}
        </div>
        <div className="coach-mascot">
          <MascotAvatar mood={mood} gesture={gesture} speaking={speaking} amplitude={amplitude} listening={listening} />
        </div>
        <div className="coach-context">
          {session.context && <span>{session.context}</span>}
        </div>
      </section>

      {chatOpen ? (
        <section className="coach-talk">
          <div className="coach-talk-head">
            <span>对话</span>
            <div className="coach-talk-head-right">
              {session.end && (
                <button className="mini" onClick={end} disabled={ending}>{ending ? "总结中…" : "结束对话"}</button>
              )}
              <button className="mini" onClick={() => setChatOpen(false)}>隐藏</button>
            </div>
          </div>
          <div className="coach-messages" ref={scroller}>
            {messages.map((m, i) => (
              <div key={i} className={`coach-msg ${m.role}`}>
                <div className="coach-bubble">
                  {m.text}

                  {m.role === "assistant" && m.lines && (
                    <div className="coach-lecture-actions">
                      <button className="mini" onClick={() => playLine(m.spoken || m.text)}>🔊 重听</button>
                      <button className="mini" onClick={() => setShowTranscript((s) => !s)}>
                        中英文对照 {showTranscript ? "▴" : "▾"}
                      </button>
                    </div>
                  )}

                  {m.role === "assistant" && m.lines && showTranscript && (
                    <div className="coach-transcript">
                      {m.lines.map((l, j) => (
                        <div key={j} className="coach-transcript-line">
                          <span className="coach-t-en">{l.en}</span>
                          <span className="coach-t-zh">{l.zh}</span>
                        </div>
                      ))}
                    </div>
                  )}

                  {m.correction && <div className="coach-better">Better: {m.correction}</div>}
                  {m.role === "assistant" && !m.lines && m.spoken && m.spoken !== m.text && (
                    <button className="mini" onClick={() => playLine(m.spoken || m.text)}>🔊</button>
                  )}
                  {m.role === "assistant" && !m.lines && m.text && !(busy && i === messages.length - 1) && (
                    <ZhHint text={m.spoken || m.text} />
                  )}
                </div>
              </div>
            ))}
            {busy && <div className="coach-typing"><i /><i /><i /></div>}
          </div>
          <div className="coach-controls">
            <button
              className={`coach-mic ${live ? "live" : ""} ${listening ? "listening" : ""}`}
              onClick={toggleMic}
              title={live ? "点击静音" : "点击恢复收音"}
            >
              <span className="mic-ico" />
              {live ? (listening ? "收音中…" : "收音待命") : "已静音"}
            </button>
            <form className="coach-input" onSubmit={submit}>
              <input
                value={text} onChange={(e) => setText(e.target.value)}
                placeholder={session.hint ? "" : "Or type in English…"}
                aria-label="向 Manbo 提问"
              />
              <button className="btn sm primary" type="submit" disabled={busy || speaking || !text.trim()}>发送</button>
            </form>
          </div>
          <p className="coach-hint">{session.hint || "Manbo only speaks English."}</p>
        </section>
      ) : (
        <div className="coach-livebar">
          <button
            className={`coach-mic ${live ? "live" : ""} ${listening ? "listening" : ""}`}
            onClick={toggleMic}
            title={live ? "点击静音" : "点击恢复收音"}
          >
            <span className="mic-ico" />
            {live ? (listening ? "收音中…" : "收音待命") : "已静音"}
          </button>
          <button className="mini" onClick={() => setChatOpen(true)}>对话</button>
        </div>
      )}

      {summary && (
        <div className="coach-summary-backdrop">
          <div className="coach-summary">
            <div className="eyebrow">{summary.structure?.length ? "沟通结构复盘 · SCENE CHALLENGE" : `SESSION DEBRIEF · ${summary.saved ? "已回流学习档案" : "本地总结"}`}</div>
            <p className="cs-summary">{summary.summary || "Good session. Keep talking in English."}</p>
            {(summary.wins || []).length > 0 && (
              <div className="cs-block"><b>Wins</b>{summary.wins!.map((w, i) => <span key={i}>· {w}</span>)}</div>
            )}
            {(summary.gaps || []).length > 0 && (
              <div className="cs-block"><b>Gaps</b>{summary.gaps!.map((g, i) => <span key={i}>· {g}</span>)}</div>
            )}
            {(summary.next_focus || []).length > 0 && (
              <div className="cs-block"><b>Next focus</b>{summary.next_focus!.map((n, i) => <span key={i}>· {n}</span>)}</div>
            )}
            {(summary.structure || []).length > 0 && (
              <div className="cs-block">
                <b>沟通结构</b>
                <StructureList structure={summary.structure!} />
              </div>
            )}
            {summary.advice && <div className="cs-block"><b>建议</b><span>{summary.advice}</span></div>}
            <div className="cs-actions">
              <button className="btn sm ghost" onClick={() => setSummary(null)}>继续聊聊</button>
              {onExit && <button className="btn sm primary" onClick={onExit}>完成</button>}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
