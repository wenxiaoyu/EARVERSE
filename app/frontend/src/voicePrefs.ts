/* 音色与语速偏好 —— 全站唯一入口。
   只影响服务端 Manbo 音色（stella/tide）与前端回放速率（变速不变调）。
   与 tts.ts 的浏览器回退设置（voiceURI/rate/pitch/reduce）刻意分开：
   那边是"设备音色"，这边是"服务端音色 + 播放速率"，语义不同不能混存。 */

export type VoiceId = "stella" | "tide";
export type RateId = "slow" | "normal" | "fast";

export type VoicePrefs = {
  voice: VoiceId;
  rate: RateId;
};

export const VOICE_PRESETS: Array<{ id: VoiceId; label: string; en: string; desc: string }> = [
  { id: "stella", label: "Stella · 女声", en: "stella", desc: "默认 · 清亮，适合跟读" },
  { id: "tide", label: "Tide · 男声", en: "tide", desc: "低沉 · 换个耳朵不疲劳" },
];

export const RATE_PRESETS: Array<{ id: RateId; label: string; rate: number; desc: string }> = [
  { id: "slow", label: "慢速", rate: 0.8, desc: "0.8× · 连读、弱读处听得清" },
  { id: "normal", label: "标准", rate: 0.96, desc: "0.96× · 日常语速" },
  { id: "fast", label: "快速", rate: 1.15, desc: "1.15× · 接近自然母语" },
];

const STORE_KEY = "aicoach.voice.prefs";

const DEFAULT_PREFS: VoicePrefs = { voice: "stella", rate: "normal" };

const listeners = new Set<() => void>();

function isVoiceId(v: unknown): v is VoiceId {
  return VOICE_PRESETS.some((p) => p.id === v);
}

function isRateId(v: unknown): v is RateId {
  return RATE_PRESETS.some((p) => p.id === v);
}

function load(): VoicePrefs {
  try {
    const raw = localStorage.getItem(STORE_KEY);
    if (!raw) return { ...DEFAULT_PREFS };
    const parsed = JSON.parse(raw);
    return {
      voice: isVoiceId(parsed?.voice) ? parsed.voice : DEFAULT_PREFS.voice,
      rate: isRateId(parsed?.rate) ? parsed.rate : DEFAULT_PREFS.rate,
    };
  } catch {
    /* 脏数据/隐私模式：静默回落默认 */
  }
  return { ...DEFAULT_PREFS };
}

let prefs: VoicePrefs = load();

export function getVoicePrefs(): VoicePrefs {
  return { ...prefs };
}

export function setVoicePrefs(patch: Partial<VoicePrefs>): VoicePrefs {
  prefs = { ...prefs, ...patch };
  if (!isVoiceId(prefs.voice)) prefs.voice = DEFAULT_PREFS.voice;
  if (!isRateId(prefs.rate)) prefs.rate = DEFAULT_PREFS.rate;
  try {
    localStorage.setItem(STORE_KEY, JSON.stringify(prefs));
  } catch {
    /* ignore */
  }
  listeners.forEach((fn) => fn());
  return { ...prefs };
}

export function subscribeVoicePrefs(fn: () => void): () => void {
  listeners.add(fn);
  return () => listeners.delete(fn);
}

/** 档位 → 播放速率；未知档位回落标准。 */
export function rateOf(id: RateId | undefined): number {
  const hit = RATE_PRESETS.find((p) => p.id === id);
  return hit ? hit.rate : RATE_PRESETS[1].rate;
}

/** 当前偏好对应的播放速率。 */
export function currentRate(): number {
  return rateOf(prefs.rate);
}

/** 当前偏好音色（服务端 voice_id）。 */
export function currentVoice(): VoiceId {
  return prefs.voice;
}
