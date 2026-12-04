"""TTS 语音合成。

优先支持 DeepSeek 官方 TTS：POST /v1/tools/tts（JSON:
{text, voice_id: stella|tide, format: wav|pcm, filter_markdown}），返回音频流。
非 DeepSeek 时回退 OpenAI 兼容 /v1/audio/speech。
"""
from __future__ import annotations

from ..config import AudioConfig, EdgeTtsConfig

REDUCTION_NOTES = {
    "plain": "教科书念法：每个词念满、清晰。",
    "real": "真实口语：弱读 for/of/to，连读与吞音，像真人说话。",
}

# OpenAI 音色名 -> DeepSeek 音色（stella 女 / tide 男）
_DEEPSEEK_MALE_HINTS = ("onyx", "echo", "fable", "tide", "male")


def is_deepseek(base_url: str) -> bool:
    return "deepseek" in (base_url or "").lower()


def effective_voice(cfg: AudioConfig, voice: str | None = None) -> str:
    """缓存 key 用的"实际音色"：DeepSeek 归一为 stella/tide，其它供应商用配置音色。

    非 DeepSeek 供应商不认 stella/tide（payload 里用的是 cfg.tts_voice），
    所以 key 必须归一，否则两个前端音色会各存一份完全相同的音频。
    """
    if is_deepseek(cfg.base_url):
        return deepseek_voice(cfg, voice)
    return (cfg.tts_voice or "alloy").strip()


def deepseek_voice(cfg: AudioConfig, voice: str | None = None) -> str:
    """用户选定的音色优先（stella 女 / tide 男），否则按配置推断。"""
    if voice in ("stella", "tide"):
        return voice
    v = (cfg.tts_voice or "").lower()
    return "tide" if any(h in v for h in _DEEPSEEK_MALE_HINTS) else "stella"


def tts_endpoint(base_url: str) -> str:
    b = (base_url or "").rstrip("/")
    if not b:
        raise ValueError("base_url 为空")
    if b.endswith("/tools/tts"):
        return b
    if is_deepseek(b):
        if b.endswith("/v1") or "/v1/" in b:
            return b + "/tools/tts"
        return b + "/v1/tools/tts"
    if b.endswith("/audio/speech"):
        return b
    if b.endswith("/v1") or "/v1/" in b:
        return b + "/audio/speech"
    return b + "/v1/audio/speech"


def build_tts_payload(text: str, base_url: str, cfg: AudioConfig,
                      style: str = "real", voice: str | None = None) -> dict:
    """按供应商构造 TTS 请求体。

    不含 speed：语速统一由前端 audio.playbackRate 承担（preservesPitch 变速不变调）。
    DeepSeek 端点本来就没有 speed 字段；OpenAI 兼容端点若也传 speed，
    会和前端 playbackRate 双重缩放，档位语义会失真。
    """
    if is_deepseek(base_url):
        return {
            "text": text,
            "voice_id": deepseek_voice(cfg, voice),
            "format": "wav",
            "filter_markdown": True,
        }
    payload = {
        "model": cfg.tts_model or "tts-1",
        "voice": cfg.tts_voice or "alloy",
        "input": text,
        "response_format": "mp3",
    }
    if style in REDUCTION_NOTES:
        payload["instructions"] = REDUCTION_NOTES[style]
    return payload


async def synthesize(text: str, base_url: str, api_key: str,
                     cfg: AudioConfig, style: str = "real",
                     voice: str | None = None) -> tuple[bytes, str]:
    """调用 TTS，返回 (音频字节, content-type)。"""
    import httpx

    if not text or not text.strip():
        raise ValueError("待合成文本为空")
    url = tts_endpoint(base_url)
    payload = build_tts_payload(text, base_url, cfg, style=style, voice=voice)
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    async with httpx.AsyncClient(timeout=60) as client:
        resp = await client.post(url, headers=headers, json=payload)
        resp.raise_for_status()
        ctype = "audio/wav" if is_deepseek(base_url) else "audio/mpeg"
        return resp.content, ctype


async def synthesize_edge(text: str, edge: EdgeTtsConfig) -> tuple[bytes, str]:
    """用微软 Edge 在线 TTS 合成（免费、无需 Key），返回 (mp3 字节, content-type)。

    懒加载 edge_tts（连带 aiohttp），避免未用 Edge 时也引入重依赖。
    """
    import edge_tts

    if not text or not text.strip():
        raise ValueError("待合成文本为空")
    communicate = edge_tts.Communicate(
        text.strip(),
        voice=edge.voice,
        rate=edge.rate,
        volume=edge.volume,
        pitch=edge.pitch,
    )
    chunks: list[bytes] = []
    async for chunk in communicate.stream():
        if chunk["type"] == "audio":
            chunks.append(chunk["data"])
    audio = b"".join(chunks)
    if not audio:
        raise RuntimeError("Edge TTS 未返回音频")
    return audio, "audio/mpeg"
