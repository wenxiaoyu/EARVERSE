"""Edge TTS 英文音色静态清单。

来自 edge-tts 7.4.2 `--list-voices` 的英文部分（47 个）。
静态内联，避免设置页运行时强联网依赖微软语音服务。
label 由音色名 + 地区 + 性别派生，供前端下拉展示。
"""
from __future__ import annotations

from typing import Any

# (voice_name, gender)
VOICES: list[tuple[str, str]] = [
    # 美音 en-US
    ("en-US-AriaNeural", "Female"),
    ("en-US-GuyNeural", "Male"),
    ("en-US-AnaNeural", "Female"),
    ("en-US-AndrewNeural", "Male"),
    ("en-US-AvaNeural", "Female"),
    ("en-US-BrianNeural", "Male"),
    ("en-US-ChristopherNeural", "Male"),
    ("en-US-EmmaNeural", "Female"),
    ("en-US-EricNeural", "Male"),
    ("en-US-JennyNeural", "Female"),
    ("en-US-MichelleNeural", "Female"),
    ("en-US-RogerNeural", "Male"),
    ("en-US-SteffanNeural", "Male"),
    ("en-US-AndrewMultilingualNeural", "Male"),
    ("en-US-AvaMultilingualNeural", "Female"),
    ("en-US-BrianMultilingualNeural", "Male"),
    ("en-US-EmmaMultilingualNeural", "Female"),
    # 英音 en-GB
    ("en-GB-SoniaNeural", "Female"),
    ("en-GB-RyanNeural", "Male"),
    ("en-GB-LibbyNeural", "Female"),
    ("en-GB-MaisieNeural", "Female"),
    ("en-GB-ThomasNeural", "Male"),
    # 澳音 en-AU
    ("en-AU-NatashaNeural", "Female"),
    ("en-AU-WilliamMultilingualNeural", "Male"),
    # 加音 en-CA
    ("en-CA-ClaraNeural", "Female"),
    ("en-CA-LiamNeural", "Male"),
    # 新西兰 en-NZ
    ("en-NZ-MollyNeural", "Female"),
    ("en-NZ-MitchellNeural", "Male"),
    # 爱尔兰 en-IE
    ("en-IE-EmilyNeural", "Female"),
    ("en-IE-ConnorNeural", "Male"),
    # 印度 en-IN
    ("en-IN-NeerjaNeural", "Female"),
    ("en-IN-NeerjaExpressiveNeural", "Female"),
    ("en-IN-PrabhatNeural", "Male"),
    # 新加坡 en-SG
    ("en-SG-LunaNeural", "Female"),
    ("en-SG-WayneNeural", "Male"),
    # 香港 en-HK
    ("en-HK-YanNeural", "Female"),
    ("en-HK-SamNeural", "Male"),
    # 菲律宾 en-PH
    ("en-PH-RosaNeural", "Female"),
    ("en-PH-JamesNeural", "Male"),
    # 肯尼亚 en-KE
    ("en-KE-AsiliaNeural", "Female"),
    ("en-KE-ChilembaNeural", "Male"),
    # 尼日利亚 en-NG
    ("en-NG-EzinneNeural", "Female"),
    ("en-NG-AbeoNeural", "Male"),
    # 坦桑尼亚 en-TZ
    ("en-TZ-ImaniNeural", "Female"),
    ("en-TZ-ElimuNeural", "Male"),
    # 南非 en-ZA
    ("en-ZA-LeahNeural", "Female"),
    ("en-ZA-LukeNeural", "Male"),
]

_REGION: dict[str, str] = {
    "US": "美音", "GB": "英音", "AU": "澳音", "CA": "加音", "NZ": "新西兰",
    "IE": "爱尔兰", "IN": "印度", "SG": "新加坡", "HK": "香港", "PH": "菲律宾",
    "KE": "肯尼亚", "NG": "尼日利亚", "TZ": "坦桑尼亚", "ZA": "南非",
}


def _region(name: str) -> str:
    return _REGION.get(name.split("-")[1], name.split("-")[1])


def _short(name: str) -> str:
    """en-US-AriaNeural -> Aria；en-US-EmmaMultilingualNeural -> Emma（多语）"""
    last = name.split("-")[-1]
    if last.endswith("MultilingualNeural"):
        return last[: -len("MultilingualNeural")] + "（多语）"
    if last.endswith("Neural"):
        return last[: -len("Neural")]
    return last


def list_edge_voices() -> list[dict[str, Any]]:
    """返回音色清单，供 /api/speech/edge-voices。"""
    out: list[dict[str, Any]] = []
    for name, gender in VOICES:
        out.append({
            "name": name,
            "gender": gender,
            "region": _region(name),
            "label": f"{_short(name)} · {_region(name)}{'女声' if gender == 'Female' else '男声'}",
        })
    return out
