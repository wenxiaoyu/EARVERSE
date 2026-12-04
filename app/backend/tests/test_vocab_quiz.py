"""客观测试出题：本地降级、JSON 提取、AI 干扰项解析。"""
import sys
import pathlib

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from app import seeddata
from app.vocab import ai


def test_local_quiz_has_4_options_and_correct_answer():
    words = seeddata.words()
    if not words:
        pytest.skip("词库未生成")
    entry = words[0]
    quiz = ai._local_quiz(entry, words)
    assert len(quiz["options"]) == 4
    assert quiz["options"][quiz["answer"]] == entry["zh"]
    assert quiz["source"] == "local"
    # 干扰项不与正确项相同
    distractors = [o for i, o in enumerate(quiz["options"]) if i != quiz["answer"]]
    assert entry["zh"] not in distractors


def test_extract_json_strips_fence_and_noise():
    assert ai._extract_json('```json\n{"a": 1}\n```') == '{"a": 1}'
    assert ai._extract_json('前言 {"correct": "x", "distractors": ["a","b","c"]} 后语') \
        == '{"correct": "x", "distractors": ["a","b","c"]}'
    assert ai._extract_json("无 JSON") == ""
