/* API 客户端 + 语音工具 */
const BASE = "";

// ---- 全局请求追踪：任何网络请求都会体现在"请求中"UI 上 ----
let inflight = 0;
const inflightListeners = new Set<(n: number) => void>();
function notifyInflight() { inflightListeners.forEach((f) => f(inflight)); }
export function onInflight(fn: (n: number) => void): () => void {
  inflightListeners.add(fn); fn(inflight);
  return () => { inflightListeners.delete(fn); };
}
export function getInflightCount(): number { return inflight; }
function track<T>(p: Promise<T>): Promise<T> {
  inflight += 1; notifyInflight();
  return p.finally(() => { inflight -= 1; notifyInflight(); });
}

function json<T>(path: string, init?: RequestInit): Promise<T> {
  return track((async () => {
    const res = await fetch(BASE + path, {
      headers: { "Content-Type": "application/json" },
      ...init,
    });
    if (!res.ok) throw new Error(`${res.status} ${await res.text()}`);
    return res.json() as Promise<T>;
  })());
}

export const api = {
  health: () => json<{ ok: boolean; llm_configured: boolean; model: string }>("/api/health"),
  getConfig: () => json<any>("/api/config"),
  setConfig: (body: any) => json<any>("/api/config", { method: "POST", body: JSON.stringify(body) }),
  profile: (domain: string) => json<any>(`/api/profile?domain=${domain}`),

  assessmentStart: (domain: string, count = 18) =>
    json<any>("/api/assessment/start", { method: "POST", body: JSON.stringify({ domain, count }) }),
  assessmentAnswer: (body: any) =>
    json<any>("/api/assessment/answer", { method: "POST", body: JSON.stringify(body) }),
  assessmentSeen: (session_id: string, seen_known: boolean) =>
    json<any>("/api/assessment/seen", { method: "POST", body: JSON.stringify({ session_id, seen_known }) }),
  assessmentFinish: (session_id: string) =>
    json<any>("/api/assessment/finish", { method: "POST", body: JSON.stringify({ session_id }) }),
  assessmentConfirm: (domain: string, corrections?: string) =>
    json<any>("/api/assessment/confirm", {
      method: "POST",
      body: JSON.stringify({ domain, corrections }),
    }),
  pronunciationTarget: (domain: string) => json<any>(`/api/pronunciation/target?domain=${domain}`),
  pronunciationItems: (domain: string, count = 5) =>
    json<any>(`/api/pronunciation/items?domain=${domain}&count=${count}`),
  pronunciationAssess: (audio: Blob, domain: string, target = "") =>
    track((async () => {
      const fd = new FormData();
      fd.append("file", audio, "speech.wav");
      fd.append("domain", domain);
      fd.append("target", target);
      const res = await fetch("/api/pronunciation", { method: "POST", body: fd });
      return res.json();
    })()),

  plan: (domain: string, state = "normal") => json<any>(`/api/plan?domain=${domain}&state=${state}`),
  trainingResult: (body: any) =>
    json<any>("/api/training/result", { method: "POST", body: JSON.stringify(body) }),
  trainingRecord: (body: any) =>
    json<any>("/api/training/record", { method: "POST", body: JSON.stringify(body) }),
  dailyMinimalPair: (domain: string, correct: boolean, focus = "", target = "") =>
    json<any>("/api/daily/minimal-pair", { method: "POST", body: JSON.stringify({ domain, correct, focus, target }) }),
  dailyRecap: (domain: string) =>
    json<any>("/api/daily/recap", { method: "POST", body: JSON.stringify({ domain }) }),
  dailyCalendar: (domain: string, month: string) =>
    json<any>(`/api/daily/calendar?domain=${domain}&month=${month}`),
  dailyRange: (domain: string, start: string, end: string) =>
    json<any>(`/api/daily/range?domain=${domain}&start=${start}&end=${end}`),
  dailyDetail: (domain: string, date: string) =>
    json<any>(`/api/daily/detail?domain=${domain}&date=${date}`),

  scenarios: (domain?: string) => json<any>(`/api/scenarios${domain ? `?domain=${domain}` : ""}`),
  scenarioStart: (scenario_id: string, domain?: string) =>
    json<any>("/api/scenario/start", { method: "POST", body: JSON.stringify({ scenario_id, domain }) }),
  scenarioSay: (session_id: string, text: string) =>
    json<any>("/api/scenario/say", { method: "POST", body: JSON.stringify({ session_id, text }) }),
  scenarioReview: (session_id: string) =>
    json<any>("/api/scenario/review", { method: "POST", body: JSON.stringify({ session_id }) }),

  generate: (domain: string, kind = "cards", count = 10) =>
    json<any>("/api/generate", { method: "POST", body: JSON.stringify({ domain, kind, count }) }),
  report: (domain: string, period = "week") => json<any>(`/api/report?domain=${domain}&period=${period}`),
  coachStart: (domain: string) =>
    json<any>("/api/coach/start", { method: "POST", body: JSON.stringify({ domain }) }),
  coachTurn: (domain: string, text: string, history: any[] = []) =>
    json<any>("/api/coach/turn", {
      method: "POST",
      body: JSON.stringify({ domain, text, history }),
    }),
  coachEnd: (domain: string, history: any[] = []) =>
    json<any>("/api/coach/end", {
      method: "POST",
      body: JSON.stringify({ domain, history }),
    }),
  challengeStart: (domain: string) =>
    json<any>("/api/challenge/start", { method: "POST", body: JSON.stringify({ domain }) }),
  challengeEnd: (domain: string, history: any[] = []) =>
    json<any>("/api/challenge/end", {
      method: "POST",
      body: JSON.stringify({ domain, history }),
    }),
  edgeVoices: () => json<{ voices: any[] }>("/api/speech/edge-voices"),
  speechTts: (text: string) =>    track((async () => {
      const res = await fetch("/api/speech/tts", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text, style: "plain", voice: currentVoice() }),
      });
      if (!res.ok) throw new Error(`${res.status} ${await res.text()}`);
      return res.blob();
    })()),
  shareNote: (domain: string, channel = "default") =>
    json<any>("/api/share/note", {
      method: "POST",
      body: JSON.stringify({ domain, channel }),
    }),
  translate: (text: string) =>
    json<{ text: string; zh: string }>("/api/translate", {
      method: "POST",
      body: JSON.stringify({ text }),
    }),
  recitationToday: (domain: string) =>
    json<any>(`/api/recitation/today?domain=${encodeURIComponent(domain)}`),
  recitationGenerate: (domain: string) =>
    json<any>("/api/recitation/generate", { method: "POST", body: JSON.stringify({ domain }) }),
  recitationHistory: (domain: string, limit = 30) =>
    json<any>(`/api/recitation/history?domain=${encodeURIComponent(domain)}&limit=${limit}`),
  recitationScore: (audio: Blob, recitation_id: string, domain: string,
                    hint_level: number, duration_ms: number) =>
    track((async () => {
      const fd = new FormData();
      fd.append("file", audio, "recitation.wav");
      fd.append("recitation_id", recitation_id);
      fd.append("domain", domain);
      fd.append("hint_level", String(hint_level));
      fd.append("duration_ms", String(Math.max(0, Math.round(duration_ms))));
      const res = await fetch("/api/recitation/score", { method: "POST", body: fd });
      return res.json();
    })()),

  wordsPlan: () => json<any>("/api/words/plan"),
  wordsReview: (word: string, rating: string) =>
    json<any>("/api/words/review", { method: "POST", body: JSON.stringify({ word, rating }) }),
  wordsRoots: () => json<any>("/api/words/roots"),
  wordsRootDetail: (root: string) => json<any>(`/api/words/roots/${encodeURIComponent(root)}`),
  wordsStats: () => json<any>("/api/words/stats"),
  wordsList: (status = "all") => json<{ items: any[] }>(`/api/words/list?status=${status}`),
  wordDetail: (word: string) => json<any>(`/api/words/${encodeURIComponent(word)}`),
  wordsContext: (word: string) => json<{ text: string }>(`/api/words/${encodeURIComponent(word)}/context`),
  wordsManbo: (word: string) => json<{ text: string; spoken?: string }>(`/api/words/${encodeURIComponent(word)}/manbo`),
  wordsPhonics: (word: string) => json<{ syllables: string; stress: string; parts: { part: string; sound: string; hint: string }[] } | null>(`/api/words/${encodeURIComponent(word)}/phonics`),
  phonicsText: (text: string) => json<{ syllables: string; stress: string; tip?: string; parts: { part: string; sound: string; hint: string }[] } | null>(`/api/phonics?text=${encodeURIComponent(text)}`),
  wordsLecture: (word: string) => json<{ lines: { en: string; zh: string }[]; spoken: string }>(`/api/words/${encodeURIComponent(word)}/lecture`),
  wordsHook: (word: string, lapses = 2) => json<{ text: string }>(`/api/words/${encodeURIComponent(word)}/hook?lapses=${lapses}`),
  wordsRootLecture: (root: string) => json<{ text: string }>(`/api/words/roots/${encodeURIComponent(root)}/lecture`),
  wordsQuiz: (word: string, type = "en2zh") => json<any>(`/api/words/${encodeURIComponent(word)}/quiz?type=${type}`),
  wordsChatStart: (word: string) =>
    json<any>(`/api/words/${encodeURIComponent(word)}/chat/start`, { method: "POST" }),
  wordsChatTurn: (word: string, text: string, history: any[] = []) =>
    json<any>(`/api/words/${encodeURIComponent(word)}/chat/turn`, {
      method: "POST", body: JSON.stringify({ text, history }),
    }),

  assocEntries: () => json<any>("/api/assoc/entries"),
  assocDetail: (word: string) => json<any>(`/api/assoc/entries/${encodeURIComponent(word)}`),
  assocGenerate: (word: string) =>
    json<any>(`/api/assoc/entries/${encodeURIComponent(word)}/generate`, { method: "POST" }),
  assocDelete: (word: string) =>
    json<any>(`/api/assoc/entries/${encodeURIComponent(word)}`, { method: "DELETE" }),
  assocReview: (word: string, rating: number) =>
    json<any>("/api/assoc/review", { method: "POST", body: JSON.stringify({ word, rating }) }),
  manboStart: () => json<any>("/api/manbo/start", { method: "POST" }),

  seed: (name: string) => json<any>(`/api/seed/${name}`),
  minimalPairs: (domain: string, count = 8) => json<any>(`/api/minimal-pairs?domain=${domain}&count=${count}`),
  speechAsr: (audio: Blob) =>
    track((async () => {
      const fd = new FormData();
      fd.append("file", audio, "speech.wav");
      const res = await fetch("/api/speech/asr", { method: "POST", body: fd });
      return res.json();
    })()),
};

import { speak as miraSpeak } from "./voice";
import { currentVoice } from "./voicePrefs";

/** 播放发音：遵循设置页的音色与语速（语速只作用于前端回放）。 */
export function speak(text: string, style: "real" | "plain" = "real", speed?: number) {
  miraSpeak(text, style, speed);
}

/** 录音工具（MediaRecorder）。 */
export function createRecorder() {
  let recorder: MediaRecorder | null = null;
  let chunks: Blob[] = [];
  return {
    async start() {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      chunks = [];
      recorder = new MediaRecorder(stream);
      recorder.ondataavailable = (e) => chunks.push(e.data);
      recorder.start();
    },
    async stop(): Promise<Blob> {
      return new Promise((resolve) => {
        if (!recorder) return resolve(new Blob());
        recorder.onstop = () => {
          const blob = new Blob(chunks, { type: "audio/webm" });
          recorder?.stream.getTracks().forEach((t) => t.stop());
          resolve(blob);
        };
        recorder.stop();
      });
    },
  };
}
