/* 全站统一语音：所有英文朗读优先使用 Manbo（服务端 stella/tide 神经音色），
   失败才回退浏览器英文音色。音色与语速来自 voicePrefs，同一句文本做内存缓存。 */
import { speak as browserSpeak } from "./tts";
import { currentRate, currentVoice, type VoiceId } from "./voicePrefs";

type PlayOpts = {
  style?: "plain" | "real";
  speed?: number;
  voice?: VoiceId;
  onstart?: () => void;
  onend?: () => void;
  onAmplitude?: (v: number) => void;
  signal?: AbortSignal;
};

type Current = {
  audio: HTMLAudioElement;
  ctx?: AudioContext;
  url?: string;
  raf?: number;
  stop: () => void;
};

const cache = new Map<string, Blob>();
const inflight = new Map<string, Promise<Blob>>();
const MAX_CACHE = 80;
let current: Current | null = null;
let seq = 0;
// TTS 引擎配置（音色/参数）变化时 +1，让客户端 Blob 缓存失效，避免串音色
let epoch = 0;

/** 给短句补终止标点：DeepSeek 对无标点短句会在词中间插入长停顿。 */
export function normalizeSpeakText(text: string): string {
  let t = String(text || "").replace(/\s+/g, " ").trim();
  if (!t) return t;
  if (!/[.!?…:;]$/.test(t)) t += ".";
  return t;
}

/* 语速不进 key：服务端不按语速合成（见 design.md），同一句三档共用一份音频。 */
function keyOf(text: string, style: string, voice: string) {
  return `${epoch}|${voice}|${style}|${text}`;
}

function remember(key: string, blob: Blob) {
  if (cache.size >= MAX_CACHE) {
    const first = cache.keys().next().value;
    if (first) cache.delete(first);
  }
  cache.set(key, blob);
}

/** 引擎配置（音色/语速/音量/音高）变化后调用：失效客户端音频缓存，避免旧音色 Blob 命中。 */
export function invalidateSpeechCache(): void {
  epoch += 1;
  cache.clear();
}

async function fetchSpeech(text: string, style: string, voice: VoiceId, signal?: AbortSignal) {
  const key = keyOf(text, style, voice);
  const hit = cache.get(key);
  if (hit) return hit;
  const running = inflight.get(key);
  if (running) return running;
  const task = (async () => {
    const res = await fetch("/api/speech/tts", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text, style, voice }),
      signal,
    });
    if (!res.ok) throw new Error(`${res.status} ${await res.text()}`);
    const blob = await res.blob();
    remember(key, blob);
    return blob;
  })();
  inflight.set(key, task);
  try {
    return await task;
  } finally {
    inflight.delete(key);
  }
}

/** 停止当前全站语音；用于切页/打断/新朗读。 */
export function stopMira() {
  seq += 1;
  const c = current;
  current = null;
  if (c) c.stop();
  try {
    window.speechSynthesis?.cancel();
  } catch { /* ignore */ }
}

/**
 * 播放一句 Manbo。
 * - 服务端可用时：同一音色、同一语速、同一缓存
 * - 失败：回退浏览器英文音色，保证功能不中断
 */
export async function playMira(text: string, opts: PlayOpts = {}): Promise<void> {
  const line = normalizeSpeakText(text);
  if (!line) return;
  stopMira();
  const my = ++seq;
  const style = opts.style || "plain";
  const speed = opts.speed ?? currentRate();
  const voice = opts.voice ?? currentVoice();
  opts.onstart?.();

  try {
    const blob = await fetchSpeech(line, style, voice, opts.signal);
    if (my !== seq) return;
    const url = URL.createObjectURL(blob);
    const audio = new Audio(url);
    audio.preload = "auto";
    audio.preservesPitch = true;
    audio.playbackRate = speed;

    // 声波振幅可视化（best-effort）：不阻塞播放。自动播放策略下 ctx 可能 suspended
    // 且 resume 挂起（场景挑战开场等 LLM 超过手势窗口时会出现），超时则跳过可视化，
    // 直接走 audio 元素播放，保证有声音。
    let ctx: AudioContext | undefined;
    let an: AnalyserNode | undefined;
    let buf: Float32Array<ArrayBuffer> | undefined;
    let raf = 0;
    try {
      ctx = new AudioContext();
      if (ctx.state === "suspended") {
        await Promise.race([
          ctx.resume(),
          new Promise((resolve) => setTimeout(resolve, 400)),
        ]);
      }
      if (ctx.state === "running") {
        const src = ctx.createMediaElementSource(audio);
        an = ctx.createAnalyser();
        an.fftSize = 512;
        src.connect(an);
        an.connect(ctx.destination);
        buf = new Float32Array(an.fftSize);
      } else {
        ctx.close().catch(() => {});
        ctx = undefined;
      }
    } catch {
      ctx?.close().catch(() => {});
      ctx = undefined;
      an = undefined;
      buf = undefined;
    }

    const tick = () => {
      if (!an || !buf) return;
      an.getFloatTimeDomainData(buf);
      let sum = 0;
      for (let i = 0; i < buf.length; i++) sum += buf[i] * buf[i];
      opts.onAmplitude?.(Math.min(1, Math.sqrt(sum / buf.length) * 6));
      raf = requestAnimationFrame(tick);
    };
    const cleanup = () => {
      if (raf) cancelAnimationFrame(raf);
      raf = 0;
      URL.revokeObjectURL(url);
      ctx?.close().catch(() => {});
      opts.onAmplitude?.(0);
    };
    const c: Current = { audio, ctx, url, raf: 0, stop: () => { audio.pause(); cleanup(); } };
    current = c;
    audio.onended = () => {
      if (current === c) current = null;
      cleanup();
      if (my === seq) opts.onend?.();
    };
    audio.onerror = () => {
      if (current === c) current = null;
      cleanup();
      if (my === seq) {
        browserSpeak(line, { reduce: style === "plain" ? 0 : 1, rate: speed, onend: opts.onend });
      }
    };
    await audio.play();
    if (an && buf) tick();
  } catch (e) {
    if (my !== seq) return;
    // 被新语音/主动停止打断时不回退；真的失败才回退浏览器
    if ((e as any)?.name === "AbortError") return;
    opts.onAmplitude?.(0);
    browserSpeak(line, {
      reduce: style === "plain" ? 0 : 1,
      rate: speed,
      onend: opts.onend,
    });
  }
}

/** 预取：页面加载/悬停时先把句子合成好，点击时直接播缓存。 */
export function prefetchSpeech(text: string, style: "real" | "plain" = "real", voice?: VoiceId): void {
  const line = normalizeSpeakText(text);
  if (!line) return;
  void fetchSpeech(line, style, voice ?? currentVoice()).catch(() => {});
}

/** 兼容旧调用：`speak(text, "real")`。不阻塞 UI，统一走 Manbo。 */
export function speak(text: string, style: "real" | "plain" = "real", speed?: number): void {
  void playMira(text, { style, speed });
}
