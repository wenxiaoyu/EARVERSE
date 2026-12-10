import { FormEvent, useEffect, useRef, useState } from "react";
import { api } from "../api";
import { playMira, stopMira } from "../voice";
import MascotAvatar from "./MascotAvatar";
import ZhHint from "./ZhHint";
import { useVadRecorder } from "./useVadRecorder";
import type { MiraGesture, MiraMood } from "./TeacherAvatar";

type Msg = { role: "user" | "assistant"; text: string; spoken?: string };

/** 单词卡内的 Manbo 对话机器人：拟人化讲解单词 + 人机问答（中英混合）。 */
export default function WordManboChat({ word }: { word: string }) {
  const [messages, setMessages] = useState<Msg[]>([]);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [listening, setListening] = useState(false);
  const [live, setLive] = useState(false);
  const [speaking, setSpeaking] = useState(false);
  const [amplitude, setAmplitude] = useState(0);
  const [mood, setMood] = useState<MiraMood>("warm");
  const [gesture, setGesture] = useState<MiraGesture>("open_palm");
  const [ready, setReady] = useState(false);

  const busyRef = useRef(false);
  const speakingRef = useRef(false);
  const listeningRef = useRef(false);
  const liveRef = useRef(false);
  const messagesRef = useRef<Msg[]>([]);
  const recorder = useVadRecorder();
  const scroller = useRef<HTMLDivElement>(null);
  const abortRef = useRef<AbortController | null>(null);
  const streamAccRef = useRef<string | null>(null);
  const streamRafRef = useRef(0);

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
        onend: () => { setSpeaking(false); speakingRef.current = false; setAmplitude(0); setGesture("none"); },
      });
    } catch {
      setSpeaking(false); speakingRef.current = false; setAmplitude(0); setGesture("none");
    }
  };

  // 挂载即开场：Manbo 主动讲解单词
  useEffect(() => {
    let alive = true;
    api.wordsChatStart(word).then((r) => {
      if (!alive || !r?.reply) return;
      setReady(true);
      setMessages([{ role: "assistant", text: r.reply, spoken: r.spoken || "" }]);
      setMood(r.mood || "warm");
      setGesture(r.gesture || "open_palm");
      void playLine(r.spoken || r.reply);
    }).catch(() => {
      // 未配置 AI / 网络失败：隐藏对话面板
    });
    return () => { alive = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [word]);

  // 卸载时清理语音 + 麦克风
  useEffect(() => () => {
    stopMira();
    recorder.stop();
    if (streamRafRef.current) cancelAnimationFrame(streamRafRef.current);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const streamTurn = async (t: string, hist: any[], signal: AbortSignal, onDelta: (acc: string) => void) => {
    const res = await fetch(`/api/words/${encodeURIComponent(word)}/chat/turn/stream`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text: t, history: hist }),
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
    return final || { reply: acc, spoken: acc, mood: "warm", gesture: "open_palm" };
  };

  const send = async (raw: string) => {
    const t = raw.trim();
    if (!t || busyRef.current) return;
    if (listeningRef.current) { recorder.stop(); setListening(false); }
    setText("");
    setMessages((m) => [...m, { role: "user", text: t }, { role: "assistant", text: "" }]);
    setBusy(true); busyRef.current = true;
    setMood("thinking"); setGesture("chin_tap");
    const controller = new AbortController();
    abortRef.current = controller;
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
    };
    const hist = messagesRef.current.filter((m) => m.text).slice(-12).map((m) => ({ role: m.role, text: m.text }));
    try {
      const out = await streamTurn(t, hist, controller.signal, onDelta);
      if (streamRafRef.current) { cancelAnimationFrame(streamRafRef.current); streamRafRef.current = 0; }
      const reply = out.reply || "";
      setMessages((m) => {
        const copy = [...m];
        copy[copy.length - 1] = { role: "assistant", text: reply, spoken: out.spoken || reply };
        return copy;
      });
      setMood(out.mood || "warm"); setGesture(out.gesture || "nod");
      setBusy(false); busyRef.current = false;
      await playLine(out.spoken || reply);
    } catch (e) {
      const aborted = controller.signal.aborted || (e as any)?.name === "AbortError";
      setBusy(false); busyRef.current = false;
      if (!aborted) {
        setMessages((m) => {
          const copy = [...m];
          copy[copy.length - 1] = { role: "assistant", text: "抱歉，我走神了，再问一次？" };
          return copy;
        });
      }
    } finally {
      if (abortRef.current === controller) abortRef.current = null;
    }
  };

  const beginListening = async () => {
    if (busyRef.current || listeningRef.current) return;
    setListening(true); listeningRef.current = true; setMood("curious"); setGesture("lean_in");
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
      });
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

  if (!ready) return null;

  return (
    <div className="wmc">
      <div className="wmc-head">
        <span className="wmc-avatar-sm">
          <MascotAvatar mood={mood} gesture={gesture} speaking={speaking} amplitude={amplitude} listening={listening} />
        </span>
        <div className="wmc-head-text">
          <b>Manbo 单词导师</b>
          <span className="wmc-status">
            {busy ? "思考中…" : speaking ? "讲解中…" : listening ? "收音中…" : "用中文或英文提问，随时问"}
          </span>
        </div>
      </div>

      {ready && (
        <div className="wmc-messages" ref={scroller}>
          {messages.map((m, i) => (
            <div key={i} className={`wmc-msg ${m.role}`}>
              <div className="wmc-bubble">
                {m.text || (busy && i === messages.length - 1 ? "…" : "")}
                {m.role === "assistant" && m.spoken && m.spoken !== m.text && (
                  <button className="wmc-replay" onClick={() => playLine(m.spoken || m.text)} title="听英文发音">
                    🔊
                  </button>
                )}
                {m.role === "assistant" && m.spoken && (
                  <ZhHint text={m.spoken} />
                )}
              </div>
            </div>
          ))}
          {busy && <div className="wmc-typing"><i /><i /><i /></div>}
        </div>
      )}

      <div className="wmc-controls">
        <button className={`wmc-mic ${live ? "live" : ""} ${listening ? "listening" : ""}`}
                onClick={toggleMic} title={live ? "关闭麦克风" : "语音提问"}>
          🎤
        </button>
        <form className="wmc-input" onSubmit={submit}>
          <input
            value={text} onChange={(e) => setText(e.target.value)}
            placeholder="问 Manbo：这个词和 X 有什么区别？" aria-label="向 Manbo 提问"
          />
          <button className="btn sm primary" type="submit" disabled={busy || !text.trim()}>发送</button>
        </form>
      </div>
    </div>
  );
}
