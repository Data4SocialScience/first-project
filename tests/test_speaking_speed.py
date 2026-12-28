"""The speaking speed stands in one place, and a planned script fits real recordings."""

from __future__ import annotations

import ast
import json
import re
from collections import Counter
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import httpx
import pytest
import yaml
from tests.m1_helpers import make_ctx

import vp.profiles.targets as targets_module
from vp.contracts.capabilities import ScriptWritingRequest
from vp.ledger.estimate import VOICE_CHARS_PER_SECOND
from vp.profiles.targets import ResolvedTargets, load_targets_document, resolve_targets
from vp.providers.ollama import (
    OllamaCloudScript,
    chars_per_second_for,
    script_length_tolerance,
    spoken_char_budget,
)

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "src" / "vp"

# Characters a second of real narrations (docs/TARGETS.md).
MEASURED = [("ur", 15.5), ("ur", 15.9), ("ur", 16.1), ("en", 17.0)]


URDU_SENTENCE = "یہ خبر سب کے لیے اہم ہے۔ "  # noqa: RUF001


def _configured() -> ResolvedTargets:
    return resolve_targets(load_targets_document(ROOT / "config" / "targets.yaml"), fmt="long_form")


# --- the length of a planned script --------------------------------------------


@pytest.mark.parametrize("target_s", [30.0, 90.0, 150.0, 480.0])
@pytest.mark.parametrize(("language", "measured"), MEASURED)
def test_a_planned_script_lasts_as_long_as_ordered(
    language: str, measured: float, target_s: float
) -> None:
    targets = _configured()
    allowed = targets.spoken_duration_tolerance_pct
    planned, _, _ = spoken_char_budget(target_s, chars_per_second_for(targets, language), allowed)
    assert abs(planned / measured - target_s) <= target_s * allowed


@pytest.mark.parametrize("measured", [speed for language, speed in MEASURED if language == "ur"])
def test_every_accepted_urdu_script_passes_the_narration_check(measured: float) -> None:
    """Also the shortest and the longest script that is accepted before the voice is paid."""
    targets = _configured()
    allowed = targets.spoken_duration_tolerance_pct
    _, shortest, longest = spoken_char_budget(
        150.0, chars_per_second_for(targets, "ur"), script_length_tolerance(allowed)
    )
    assert 150.0 * (1 - allowed) <= shortest / measured
    assert longest / measured <= 150.0 * (1 + allowed)


# --- the script writer uses the configured speed -------------------------------


@pytest.mark.parametrize(
    ("language", "speed", "texts"),
    [
        # 273 characters: right for 20 s at 14 a second, too short at 16.
        ("ur", 14.0, [URDU_SENTENCE * 6, URDU_SENTENCE * 5]),
        # 360 characters: right for 20 s at 18 a second, too long at 16.
        (
            "en",
            18.0,
            [
                "Clear spoken words for the viewer. " * 5,
                "Clear spoken words for the viewer. " * 5 + "Look again.",
            ],
        ),
    ],
)
def test_without_a_given_speed_the_writer_asks_and_checks_with_the_configured_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, language: str, speed: float, texts: list[str]
) -> None:
    load = targets_module.load_targets_document

    def changed(path: Path) -> targets_module.TargetsDocument:
        doc = load(path)
        speeds = {"urdu_chars_per_second": 14.0, "english_chars_per_second": 18.0}
        return doc.model_copy(update={"defaults": {**doc.defaults, **speeds}})

    monkeypatch.setattr(targets_module, "load_targets_document", changed)
    asked: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        messages = json.loads(request.content.decode("utf-8"))["messages"]
        asked.append(messages[1]["content"])
        reply: dict[str, Any]
        if messages[0]["content"].startswith("Build "):
            points = [{"point": str(i), "source_ids": ["src_a"]} for i in range(3)]
            reply = {"hook": "h", "key_points": points}
        else:
            reply = {
                "segments": [
                    {
                        "segment_id": f"seg_{i}",
                        "text": text.strip(),
                        "target_duration_s": 10.0,
                        "kind": kind,
                        "source_ids": ["src_a"],
                        "is_opinion": False,
                    }
                    for i, (text, kind) in enumerate(
                        zip(texts, ("hook", "narration"), strict=True), start=1
                    )
                ]
            }
        return httpx.Response(200, json={"message": {"content": json.dumps(reply)}})

    ctx = make_ctx(tmp_path, "run_speed", httpx.MockTransport(handler), monkeypatch)
    excerpt = ctx.write_artifact(b"A verified fact for the script.", media_type="text/plain")
    source = {
        "identifier": "src_a",
        "title": "Fact source",
        "url": "https://news.example.com/a",
        "publication_date": "2026-12-01",
        "excerpt_ref": excerpt.model_dump(mode="json"),
    }
    brief = {"topic": "Tides", "language": language, "target_duration_s": 20}
    OllamaCloudScript(ctx).execute(
        ScriptWritingRequest(
            tenant_id="tenant_default",
            job_id="job_speed",
            brief_ref=ctx.write_artifact(json.dumps(brief).encode()),
            research_ref=ctx.write_artifact(json.dumps({"sources": [source]}).encode()),
            params={"spoken_duration_tolerance_pct": 0.15},
        )
    )
    # Outline and script only: a script measured with another speed would be asked for again.
    assert len(asked) == 2
    assert f"at {speed:.1f} characters/second" in asked[1]


# --- no second copy ------------------------------------------------------------

SPEED_NAME = re.compile(
    r"(chars|characters)_per_s|(?<![a-z])cps(?![a-z])|(speech|speaking|script)_(rate|speed)", re.I
)
PLAIN_NAMES = {"rate", "speed", "rate_hint"}

# Copies in files that were not open for this change. Remove a line here with its copy;
# never add one. The defaults of ResolvedTargets must equal config/targets.yaml (below).
KNOWN_COPIES = {"cli.py": 1, "ledger/estimate.py": 1, "profiles/targets.py": 2}


def _own_nodes(statement: ast.stmt) -> Iterator[ast.AST]:
    """The nodes of a statement without the statements inside it."""
    todo: list[ast.AST] = [statement]
    while todo:
        node = todo.pop()
        yield node
        todo += [child for child in ast.iter_child_nodes(node) if not isinstance(child, ast.stmt)]


def _is_speed(node: ast.AST) -> bool:
    return (
        isinstance(node, ast.Constant)
        and type(node.value) in (int, float)
        and 8 <= node.value <= 30
    )


def _written_speeds(source: str) -> list[int]:
    """Lines that write a speaking speed as a number."""
    lines = []
    for statement in ast.walk(ast.parse(source)):
        if not isinstance(statement, ast.stmt):
            continue
        nodes = list(_own_nodes(statement))
        if not any(_is_speed(node) for node in nodes):
            continue
        words = [
            word
            for node in nodes
            for field in ("id", "attr", "arg", "name", "value")
            if isinstance(word := getattr(node, field, None), str)
        ]
        named = any(SPEED_NAME.search(word) for word in words if len(word) < 60)
        # `rate = 12.0` and `rate = given or 12.0` are speeds; `frame = rate // 25` is not.
        plain = (
            isinstance(statement, ast.Assign)
            and any(isinstance(t, ast.Name) and t.id in PLAIN_NAMES for t in statement.targets)
            and any(
                _is_speed(part)
                for part in (
                    statement.value.values
                    if isinstance(statement.value, ast.BoolOp)
                    else [statement.value]
                )
            )
        )
        if named or plain:
            lines.append(statement.lineno)
    return lines


@pytest.mark.parametrize(
    "copy",
    [
        'x = float(getattr(targets, "urdu_chars_per_second", 12.0) or 12.0)',
        'rate_hint = float(params.get("urdu_chars_per_second") or 12.0)',
        "if rate is None:\n    rate = 12.0",
        "rate = given or 16",
        "VOICE_CHARS_PER_SECOND = 16.0",
        "def plan(text, chars_per_second=16.0):\n    return text",
        "if measured_cps > 16.0:\n    pass",
        'call(params={"urdu_chars_per_second": 16.0})',
    ],
)
def test_the_search_finds_a_copy(copy: str) -> None:
    assert _written_speeds(copy)


@pytest.mark.parametrize(
    "other",
    ["frame = rate // 25", "fps = 25", "rate = chars_per_second_for(targets, language)"],
)
def test_the_search_leaves_other_numbers_alone(other: str) -> None:
    assert not _written_speeds(other)


def test_no_second_copy_of_the_speaking_speed_in_the_code() -> None:
    found: Counter[str] = Counter()
    where = []
    for path in sorted(SOURCE.rglob("*.py")):
        name = path.relative_to(SOURCE).as_posix()
        for line in _written_speeds(path.read_text(encoding="utf-8")):
            found[name] += 1
            where.append(f"{name}:{line}")
    assert dict(found) == KNOWN_COPIES, (
        f"speaking speeds written as a number: {where}. "
        "Use chars_per_second_for(targets, language); the numbers stand in config/targets.yaml."
    )


def test_only_the_targets_file_sets_the_speed_in_the_configuration() -> None:
    holders = []
    for path in sorted((ROOT / "config").rglob("*.yaml")):
        if SPEED_NAME.search(yaml.safe_dump(yaml.safe_load(path.read_text(encoding="utf-8")))):
            holders.append(path.relative_to(ROOT).as_posix())
    assert holders == ["config/targets.yaml"]


def test_the_copies_that_remain_agree_with_the_configuration() -> None:
    configured = _configured()
    built_in = ResolvedTargets()
    assert built_in.urdu_chars_per_second == configured.urdu_chars_per_second
    assert built_in.english_chars_per_second == configured.english_chars_per_second
    assert configured.urdu_chars_per_second == VOICE_CHARS_PER_SECOND
    assert configured.english_chars_per_second == VOICE_CHARS_PER_SECOND
