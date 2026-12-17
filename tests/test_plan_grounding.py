"""Tests for the batched stock-subject grounding call."""

from __future__ import annotations

import json

from vp.plan_grounding import GroundingAsk, grounding_prompt, parse_grounding


def _ask(scene_id: str = "s1") -> GroundingAsk:
    return GroundingAsk(
        scene_id=scene_id,
        sentence="A worker arranges items on a table beside a window.",
        shot_size="medium",
        tried=("empty field",),
        tags=("table", "window", "worker", "hands", "indoor"),
    )


def test_prompt_has_all_asks_and_no_topic_words() -> None:
    first = _ask("s1")
    second = GroundingAsk(
        scene_id="s2",
        sentence="Close view of a tool resting on a bench.",
        shot_size="close",
        tried=(),
        tags=("tool", "bench", "wood"),
    )
    prompt = grounding_prompt([first, second])
    for value in (
        "s1",
        "s2",
        first.sentence,
        second.sentence,
        "worker",
        "indoor",
        "tool",
        "wood",
    ):
        assert value in prompt
    assert "wide = setting" in prompt
    assert "medium = person or action" in prompt
    assert "close = detail" in prompt
    assert '"scenes"' in prompt and '"scene_id"' in prompt and '"subjects"' in prompt
    lowered = prompt.lower()
    for banned in ("coffee", "herbs", "basil", "oil tanker", "planting"):
        assert banned not in lowered


def test_prompt_marks_empty_tried_and_tags() -> None:
    prompt = grounding_prompt([GroundingAsk("s1", "A line.", "wide", (), ())])
    assert "(none)" in prompt
    assert "wide = setting" in prompt


def test_parse_keeps_only_grounded_subjects() -> None:
    asks = [_ask("s1"), _ask("s2")]
    text = json.dumps(
        {
            "scenes": [
                {
                    "scene_id": "s1",
                    "subjects": [
                        "Worker Table",
                        "empty field",
                        "purple elephant",
                        "one two three four",
                        "table",
                        "table",
                    ],
                },
                {"scene_id": "unknown", "subjects": ["window"]},
                {"scene_id": "s2", "subjects": ["window"]},
            ]
        }
    )
    parsed = parse_grounding(text, asks)
    assert parsed == {"s1": ("worker table", "table"), "s2": ("window",)}


def test_parse_strips_code_fences() -> None:
    ask = _ask()
    text = '```json\n{"scenes":[{"scene_id":"s1","subjects":["hands","window"]}]}\n```'
    assert parse_grounding(text, [ask]) == {"s1": ("hands", "window")}


def test_parse_rejects_tried_by_plural_or_case() -> None:
    ask = GroundingAsk(
        scene_id="s1",
        sentence="A line.",
        shot_size="wide",
        tried=("Tables",),
        tags=("table", "window"),
    )
    text = json.dumps({"scenes": [{"scene_id": "s1", "subjects": ["table", "window"]}]})
    assert parse_grounding(text, [ask]) == {"s1": ("window",)}


def test_parse_bad_json_returns_empty() -> None:
    ask = _ask()
    for text in ("not json", "", "[]", '{"scenes": "nope"}', "null"):
        assert parse_grounding(text, [ask]) == {}
